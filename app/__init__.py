"""应用工厂：配置、蓝图注册与安全响应头。"""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from flask import Flask, jsonify, request

from . import api, auth, db, pages

DEFAULT_PER_PAGE = 50
MAX_UPLOAD_BYTES = 256 * 1024
BASE_DIR = Path(__file__).resolve().parent.parent
CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
    "form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
)


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_admin_hash() -> str | None:
    """只保存哈希；本机调试允许用明文环境变量，启动时立即转成哈希。"""
    encoded = os.environ.get("SULIAO_ADMIN_PASSWORD_HASH", "").strip()
    if encoded:
        return encoded
    plain = os.environ.get("SULIAO_ADMIN_PASSWORD", "")
    return auth.hash_password(plain) if plain else None


def _default_db_path() -> str:
    configured = os.environ.get("SULIAO_DB", "").strip()
    if configured:
        return configured
    data_dir = os.environ.get("SULIAO_DATA_DIR", "").strip() or "var"
    return str(Path(data_dir) / "suliao.sqlite3")


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )
    app.config.update(
        DB_PATH=_default_db_path(),
        SECRET_KEY=os.environ.get("SULIAO_SECRET") or "dev-insecure-secret",
        ADMIN_PASSWORD_HASH=_resolve_admin_hash(),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=_env_flag("SULIAO_SECURE_COOKIE"),
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        PER_PAGE_DEFAULT=DEFAULT_PER_PAGE,
        LOGIN_MAX_FAILURES=10,
        LOGIN_WINDOW_SECONDS=600,
        MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES,
        SEND_FILE_MAX_AGE_DEFAULT=0,
    )
    if overrides:
        app.config.update(overrides)

    app.json.ensure_ascii = False
    app.json.sort_keys = False

    db.init_app(app)
    app.register_blueprint(pages.bp)
    app.register_blueprint(api.bp)

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        return response

    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(405)
    def handle_client_error(error):
        if request.path.startswith("/api/"):
            code = {403: "forbidden", 404: "not_found", 405: "method_not_allowed"}.get(
                getattr(error, "code", 500), "error"
            )
            return jsonify(error=code, message=getattr(error, "description", "")), error.code
        return error.get_response()

    return app
