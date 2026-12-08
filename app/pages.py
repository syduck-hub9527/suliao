"""页面路由：货品目录与健康检查。

系统为单用户自用，不设登录、不建会话；访问控制交由网络层（反代或安全组）决定。
"""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, redirect, render_template

from . import additives, api

bp = Blueprint("pages", __name__)

UNIT = "元/公斤"


@bp.get("/")
def index():
    return render_template(
        "index.html",
        unit=UNIT,
        per_page=current_app.config["PER_PAGE_DEFAULT"],
        asset_version=current_app.config["ASSET_VERSION"],
    )


@bp.get("/additives")
def additives_page():
    return render_template(
        "additives.html",
        asset_version=current_app.config["ASSET_VERSION"],
        total=additives.total(),
    )


@bp.get("/additives/data.json")
def additives_data():
    response = jsonify(additives.payload())
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/login")
def login_redirect():
    """登录已移除：旧的 /login 书签、缓存页或历史记录统一跳回首页。"""
    return redirect("/", code=302)


@bp.get("/health")
def health():
    """与 /api/health 等价，供反代与 systemd 探活使用。"""
    return api.health_check()
