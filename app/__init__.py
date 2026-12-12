"""应用工厂：配置、蓝图注册与安全响应头。

单用户自用，不含登录与会话；配置只需要数据库路径。
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from flask import Flask, jsonify, request

from . import api, db, merchants, pages

DEFAULT_PER_PAGE = 50
MAX_BODY_BYTES = 256 * 1024
BASE_DIR = Path(__file__).resolve().parent.parent
CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
    "form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
)


def _asset_version() -> str:
    """静态资源内容指纹：文件一变，引用 URL 就变，浏览器不会拿旧缓存跑新页面。"""
    digest = hashlib.sha256()
    static_dir = BASE_DIR / "static"
    for path in sorted(static_dir.glob("*")):
        if path.is_file():
            digest.update(path.name.encode())
            with path.open("rb") as handle:
                digest.update(handle.read())
    return digest.hexdigest()[:8]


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
        PER_PAGE_DEFAULT=DEFAULT_PER_PAGE,
        ASSET_VERSION=_asset_version(),
        MAX_CONTENT_LENGTH=MAX_BODY_BYTES,
        SEND_FILE_MAX_AGE_DEFAULT=0,
    )
    if overrides:
        app.config.update(overrides)

    app.json.ensure_ascii = False
    app.json.sort_keys = False

    db.init_app(app)
    app.register_blueprint(pages.bp)
    app.register_blueprint(api.bp)
    app.register_blueprint(merchants.bp)

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        if response.mimetype == "text/html":
            # 页面本身绝不缓存，避免浏览器把旧 HTML 和新脚本或反之搭配使用
            response.headers["Cache-Control"] = "no-store, must-revalidate"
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
