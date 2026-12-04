"""页面路由：目录页、登录与退出。"""

from __future__ import annotations

import hmac

from flask import (
    Blueprint,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from . import api
from .auth import (
    CSRF_KEY,
    clear_failures,
    issue_csrf,
    login_required,
    register_failure,
    too_many_failures,
    verify_password,
)

bp = Blueprint("pages", __name__)

UNIT = "元/公斤"


def _safe_next(target: str | None) -> str:
    fallback = url_for("pages.index")
    if not target or not target.startswith("/") or target.startswith("//"):
        return fallback
    return target


@bp.get("/")
@login_required
def index():
    return render_template(
        "index.html",
        csrf_token=issue_csrf(),
        unit=UNIT,
        per_page=current_app.config["PER_PAGE_DEFAULT"],
    )


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if session.get("user"):
            return redirect(url_for("pages.index"))
        return render_template(
            "login.html", csrf_token=issue_csrf(), error=None, next=_safe_next(request.args.get("next"))
        )

    wants_json = request.is_json
    payload = (request.get_json(silent=True) or {}) if wants_json else request.form
    target = _safe_next(payload.get("next") if hasattr(payload, "get") else None)

    def fail(status: int, message: str):
        if wants_json:
            return jsonify(error="invalid_credentials", message=message), status
        return (
            render_template(
                "login.html", csrf_token=issue_csrf(), error=message, next=target
            ),
            status,
        )

    expected = session.get(CSRF_KEY)
    supplied = request.headers.get("X-CSRF-Token") or (payload.get("csrf_token") if hasattr(payload, "get") else None)
    if not expected or not supplied or not hmac.compare_digest(str(expected), str(supplied)):
        return fail(403, "页面已过期，请刷新后重试")

    if too_many_failures():
        return fail(429, "登录尝试过于频繁，请稍后再试")

    password = payload.get("password") if hasattr(payload, "get") else None
    if not isinstance(password, str) or not verify_password(
        current_app.config["ADMIN_PASSWORD_HASH"], password
    ):
        register_failure()
        return fail(403, "密码不正确")

    clear_failures()
    session.clear()
    session["user"] = "admin"
    session.permanent = True
    token = issue_csrf()

    if wants_json:
        return jsonify(ok=True, csrf_token=token)
    return redirect(target, code=303)


@bp.post("/logout")
def logout():
    expected = session.get(CSRF_KEY)
    supplied = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
    if expected and supplied and hmac.compare_digest(str(expected), str(supplied)):
        session.clear()
    else:
        session.clear()
    if request.is_json:
        return jsonify(ok=True)
    return redirect(url_for("pages.login"), code=303)


@bp.get("/health")
def health():
    """与 /api/health 等价，供反代与 systemd 探活使用。"""
    return api.health_check()
