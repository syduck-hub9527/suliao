"""会话、密码哈希、CSRF 与登录失败限流。

密码只以 scrypt 哈希形式存在：`scrypt$n$r$p$salt$hash`。
登录失败按来源 IP 计数，窗口内超过阈值直接 429，避免 2 核机器被撞库打满。
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from functools import wraps

from flask import abort, current_app, jsonify, redirect, request, session, url_for

SESSION_KEY = "user"
CSRF_KEY = "csrf"
CSRF_HEADER = "X-CSRF-Token"

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_MAXMEM = 64 * 1024 * 1024

_failures: dict[str, list[float]] = {}


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("密码不能为空")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=32,
        maxmem=_SCRYPT_MAXMEM,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(encoded: str | None, password: str | None) -> bool:
    if not encoded or password is None:
        return False
    parts = encoded.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    _, n, r, p, salt_hex, digest_hex = parts
    try:
        expected = bytes.fromhex(digest_hex)
        salt = bytes.fromhex(salt_hex)
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
            maxmem=_SCRYPT_MAXMEM,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, expected)


def is_logged_in() -> bool:
    return bool(session.get(SESSION_KEY))


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_logged_in():
            if request.path.startswith("/api/"):
                return jsonify(error="unauthorized", message="请先登录"), 401
            return redirect(url_for("pages.login", next=request.path))
        return view(*args, **kwargs)

    return wrapper


def issue_csrf() -> str:
    token = session.get(CSRF_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_KEY] = token
    return token


def check_csrf() -> None:
    expected = session.get(CSRF_KEY)
    supplied = request.headers.get(CSRF_HEADER) or request.form.get("csrf_token")
    if not expected or not supplied or not hmac.compare_digest(expected, supplied):
        abort(403, description="csrf_failed")


def _client_ip() -> str:
    forwarded = request.headers.get("X-Real-IP")
    return forwarded or request.remote_addr or "unknown"


def too_many_failures() -> bool:
    limit = current_app.config["LOGIN_MAX_FAILURES"]
    window = current_app.config["LOGIN_WINDOW_SECONDS"]
    now = time.monotonic()
    stamps = [stamp for stamp in _failures.get(_client_ip(), []) if now - stamp < window]
    _failures[_client_ip()] = stamps
    return len(stamps) >= limit


def register_failure() -> None:
    _failures.setdefault(_client_ip(), []).append(time.monotonic())


def clear_failures() -> None:
    _failures.pop(_client_ip(), None)


def reset_failures() -> None:
    """供测试使用。"""
    _failures.clear()
