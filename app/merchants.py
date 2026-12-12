"""商家卡片接口：列表、新增、改名、删除。

每张卡片代表一个商家，只保存名称；名称规范化后唯一，名称可随时修改。
"""

from __future__ import annotations

import sqlite3

from flask import Blueprint, jsonify, request

from .db import get_db, utc_now
from .search import display_name, name_key

bp = Blueprint("merchants", __name__, url_prefix="/api")

SELECT_FIELDS = "id, name, sort_order, version, created_at, updated_at"
NAME_MAX_LENGTH = 40


def _error(status: int, code: str, *, fields: dict | None = None, message: str | None = None):
    payload: dict = {"error": code}
    if message:
        payload["message"] = message
    if fields:
        payload["fields"] = fields
    return jsonify(payload), status


def _validate_name(raw: object) -> tuple[str | None, str | None]:
    if raw is None:
        return None, "请填写商家名称"
    if not isinstance(raw, str):
        return None, "商家名称必须是文本"
    name = display_name(raw)
    if not name:
        return None, "商家名称不能为空"
    if len(name) > NAME_MAX_LENGTH:
        return None, f"商家名称不能超过 {NAME_MAX_LENGTH} 个字符"
    return name, None


def _serialize(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "sort_order": row["sort_order"],
        "version": row["version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


@bp.get("/merchants")
def list_merchants():
    rows = get_db().execute(
        f"SELECT {SELECT_FIELDS} FROM merchants ORDER BY sort_order ASC, id ASC"
    ).fetchall()
    return jsonify(items=[_serialize(row) for row in rows], total=len(rows))


@bp.post("/merchants")
def create_merchant():
    payload = request.get_json(silent=True) or {}
    name, error = _validate_name(payload.get("name"))
    if error:
        return _error(400, "validation_failed", fields={"name": error})

    conn = get_db()
    now = utc_now()
    next_order = int(
        conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM merchants").fetchone()["n"]
    )
    try:
        cursor = conn.execute(
            "INSERT INTO merchants (name, name_key, sort_order, version, created_at, updated_at) "
            "VALUES (?, ?, ?, 1, ?, ?)",
            (name, name_key(name), next_order, now, now),
        )
    except sqlite3.IntegrityError:
        return _error(409, "duplicate_name", message=f"已存在同名商家：{name}")

    row = conn.execute(
        f"SELECT {SELECT_FIELDS} FROM merchants WHERE id = ?", (cursor.lastrowid,)
    ).fetchone()
    return jsonify(_serialize(row)), 201


@bp.put("/merchants/<int:merchant_id>")
def rename_merchant(merchant_id: int):
    conn = get_db()
    row = conn.execute(
        f"SELECT {SELECT_FIELDS} FROM merchants WHERE id = ?", (merchant_id,)
    ).fetchone()
    if row is None:
        return _error(404, "not_found", message="商家不存在")

    payload = request.get_json(silent=True) or {}
    raw_version = payload.get("version", request.args.get("version"))
    try:
        version = int(str(raw_version).strip())
    except (TypeError, ValueError):
        return _error(400, "validation_failed", fields={"version": "缺少有效的记录版本"})
    if version != row["version"]:
        return _error(409, "version_conflict", message="卡片已被修改，请刷新后再试")

    name, error = _validate_name(payload.get("name"))
    if error:
        return _error(400, "validation_failed", fields={"name": error})

    try:
        cursor = conn.execute(
            "UPDATE merchants SET name = ?, name_key = ?, version = version + 1, updated_at = ? "
            "WHERE id = ? AND version = ?",
            (name, name_key(name), utc_now(), merchant_id, version),
        )
    except sqlite3.IntegrityError:
        return _error(409, "duplicate_name", message=f"已存在同名商家：{name}")
    if cursor.rowcount == 0:
        return _error(409, "version_conflict", message="卡片已被修改，请刷新后再试")

    updated = conn.execute(
        f"SELECT {SELECT_FIELDS} FROM merchants WHERE id = ?", (merchant_id,)
    ).fetchone()
    return jsonify(_serialize(updated))


@bp.delete("/merchants/<int:merchant_id>")
def delete_merchant(merchant_id: int):
    conn = get_db()
    row = conn.execute(
        "SELECT id, name, version FROM merchants WHERE id = ?", (merchant_id,)
    ).fetchone()
    if row is None:
        return _error(404, "not_found", message="商家不存在")

    payload = request.get_json(silent=True) or {}
    raw_version = request.args.get("version", payload.get("version"))
    try:
        version = int(str(raw_version).strip())
    except (TypeError, ValueError):
        return _error(400, "validation_failed", fields={"version": "缺少有效的记录版本"})
    if version != row["version"]:
        return _error(409, "version_conflict", message="卡片已被修改，请刷新后再试")

    in_use = conn.execute(
        "SELECT COUNT(*) AS c FROM products WHERE merchant_id = ?", (merchant_id,)
    ).fetchone()["c"]
    if in_use:
        return _error(
            409,
            "merchant_in_use",
            message=f"该商家下还有 {in_use} 条货品，先改到其他商家或删除后再删卡片",
        )

    cursor = conn.execute(
        "DELETE FROM merchants WHERE id = ? AND version = ?", (merchant_id, version)
    )
    if cursor.rowcount == 0:
        return _error(409, "version_conflict", message="卡片已被修改，请刷新后再试")
    return jsonify(deleted=merchant_id, name=row["name"])
