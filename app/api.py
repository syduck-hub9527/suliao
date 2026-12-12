"""货品接口：列表检索、新增、按版本更新与删除。"""

from __future__ import annotations

import math
import sqlite3

from flask import Blueprint, jsonify, request

from .db import count_products, get_db, utc_now
from .money import parse_price_fen, price_text
from .search import NAME_MAX_LENGTH, display_name, name_key, query_tokens, relevance, search_text

bp = Blueprint("api", __name__, url_prefix="/api")

SORTS = ("relevance", "price_asc", "price_desc", "updated")
ORDER_BY = {
    "price_asc": "price_fen_per_kg ASC, id ASC",
    "price_desc": "price_fen_per_kg DESC, id ASC",
    "updated": "updated_at DESC, id DESC",
}
DEFAULT_PER_PAGE = 50
MAX_PER_PAGE = 200
SELECT_FIELDS = (
    "id, name, price_fen_per_kg, search_text, version, created_at, updated_at, merchant_id"
)
UNIT = "元/公斤"


def _error(status: int, code: str, *, fields: dict | None = None, message: str | None = None):
    payload: dict = {"error": code}
    if message:
        payload["message"] = message
    if fields:
        payload["fields"] = fields
    return jsonify(payload), status


def _parse_int(raw: str | None, default: int, *, minimum: int = 1, maximum: int | None = None) -> int:
    if raw is None or str(raw).strip() == "":
        return default
    try:
        value = int(str(raw).strip())
    except ValueError:
        raise ValueError("必须是整数")
    if value < minimum:
        raise ValueError(f"不能小于 {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"不能大于 {maximum}")
    return value


def _like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _serialize(row: sqlite3.Row, merchant_names: dict[int, str] | None = None) -> dict:
    merchant_id = row["merchant_id"]
    names = merchant_names or {}
    return {
        "id": row["id"],
        "name": row["name"],
        "price": price_text(row["price_fen_per_kg"]),
        "price_fen_per_kg": row["price_fen_per_kg"],
        "unit": UNIT,
        "version": row["version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "merchant_id": merchant_id,
        "merchant_name": names.get(merchant_id) if merchant_id is not None else None,
    }


def _merchant_names(conn: sqlite3.Connection) -> dict[int, str]:
    return {row["id"]: row["name"] for row in conn.execute("SELECT id, name FROM merchants")}


def _validate_merchant(
    conn: sqlite3.Connection, raw: object, *, required: bool = False
) -> tuple[int | None, str | None]:
    """商家可空；新增时必填，给了就必须是已存在的卡片。"""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            return None, "请选择商家"
        return None, None
    try:
        merchant_id = int(str(raw).strip())
    except (TypeError, ValueError):
        return None, "商家选择无效"
    if conn.execute("SELECT 1 FROM merchants WHERE id = ?", (merchant_id,)).fetchone() is None:
        return None, "所选商家不存在"
    return merchant_id, None


def _validate_name(raw: object) -> tuple[str | None, str | None]:
    if raw is None:
        return None, "请填写品名"
    if not isinstance(raw, str):
        return None, "品名必须是文本"
    name = display_name(raw)
    if not name:
        return None, "品名不能为空"
    if len(name) > NAME_MAX_LENGTH:
        return None, f"品名不能超过 {NAME_MAX_LENGTH} 个字符"
    return name, None


def _validate_price(raw: object) -> tuple[int | None, str | None]:
    try:
        return parse_price_fen(raw), None
    except ValueError as exc:
        return None, str(exc)


@bp.get("/products")
def list_products():
    query = request.args.get("q", "")
    sort = (request.args.get("sort") or "updated").strip()

    fields: dict[str, str] = {}
    if sort not in SORTS:
        fields["sort"] = "不支持的排序方式"

    try:
        page = _parse_int(request.args.get("page"), 1)
    except ValueError as exc:
        fields["page"] = str(exc)
        page = 1
    try:
        per_page = _parse_int(request.args.get("per_page"), DEFAULT_PER_PAGE, maximum=MAX_PER_PAGE)
    except ValueError as exc:
        fields["per_page"] = str(exc)
        per_page = DEFAULT_PER_PAGE

    if fields:
        return _error(400, "validation_failed", fields=fields)

    conn = get_db()
    clauses: list[str] = []
    params: list[object] = []
    for token in query_tokens(query):
        clauses.append("search_text LIKE ? ESCAPE '\\'")
        params.append(f"%{_like(token)}%")
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""

    total = int(
        conn.execute(f"SELECT COUNT(*) AS c FROM products{where}", params).fetchone()["c"]
    )
    pages = max(1, math.ceil(total / per_page)) if total else 0
    offset = (page - 1) * per_page

    if sort == "relevance":
        rows = conn.execute(f"SELECT {SELECT_FIELDS} FROM products{where}", params).fetchall()
        ranked = sorted(rows, key=lambda row: (-relevance(query, row["name"], row["search_text"]), row["id"]))
        page_rows = ranked[offset : offset + per_page]
    else:
        page_rows = conn.execute(
            f"SELECT {SELECT_FIELDS} FROM products{where} ORDER BY {ORDER_BY[sort]} LIMIT ? OFFSET ?",
            [*params, per_page, offset],
        ).fetchall()

    return jsonify(
        items=[_serialize(row, _merchant_names(conn)) for row in page_rows],
        total=total,
        page=page,
        per_page=per_page,
        pages=pages,
        sort=sort,
        query={"q": query},
    )


@bp.post("/products")
def create_product():
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    name, name_error = _validate_name(payload.get("name"))
    price_fen, price_error = _validate_price(payload.get("price"))
    merchant_id, merchant_error = _validate_merchant(
        conn, payload.get("merchant_id"), required=True
    )
    fields = {}
    if name_error:
        fields["name"] = name_error
    if price_error:
        fields["price"] = price_error
    if merchant_error:
        fields["merchant_id"] = merchant_error
    if fields:
        return _error(400, "validation_failed", fields=fields)

    now = utc_now()
    try:
        cursor = conn.execute(
            "INSERT INTO products (name, name_key, price_fen_per_kg, search_text, version, "
            "created_at, updated_at, merchant_id) VALUES (?, ?, ?, ?, 1, ?, ?, ?)",
            (name, name_key(name), price_fen, search_text(name), now, now, merchant_id),
        )
    except sqlite3.IntegrityError:
        existing = conn.execute(
            "SELECT name FROM products WHERE name_key = ? AND merchant_id IS ?",
            (name_key(name), merchant_id),
        ).fetchone()
        message = (
            f"该商家下已存在同名货品：{existing['name']}" if existing else "该商家下已存在同名货品"
        )
        return _error(409, "duplicate_name", message=message)

    row = conn.execute(
        f"SELECT {SELECT_FIELDS} FROM products WHERE id = ?", (cursor.lastrowid,)
    ).fetchone()
    return jsonify(_serialize(row, _merchant_names(conn))), 201


@bp.put("/products/<int:product_id>")
def update_product(product_id: int):
    conn = get_db()
    row = conn.execute(
        f"SELECT {SELECT_FIELDS} FROM products WHERE id = ?", (product_id,)
    ).fetchone()
    if row is None:
        return _error(404, "not_found", message="货品不存在")

    payload = request.get_json(silent=True) or {}
    raw_version = payload.get("version", request.args.get("version"))
    try:
        version = int(str(raw_version).strip())
    except (TypeError, ValueError):
        return _error(400, "validation_failed", fields={"version": "缺少有效的记录版本"})
    if version != row["version"]:
        return _error(409, "version_conflict", message="记录已被他人修改，请重新加载后再提交")

    fields: dict[str, str] = {}
    name = row["name"]
    price_fen = row["price_fen_per_kg"]
    merchant_id = row["merchant_id"]
    if "name" in payload:
        name, error = _validate_name(payload.get("name"))
        if error:
            fields["name"] = error
    if "price" in payload:
        price_fen, error = _validate_price(payload.get("price"))
        if error:
            fields["price"] = error
    if "merchant_id" in payload:
        merchant_id, error = _validate_merchant(conn, payload.get("merchant_id"), required=True)
        if error:
            fields["merchant_id"] = error
    if not ({"name", "price", "merchant_id"} & set(payload)):
        fields["name"] = "请至少提交品名、进货价或商家"
    if fields:
        return _error(400, "validation_failed", fields=fields)

    try:
        cursor = conn.execute(
            "UPDATE products SET name = ?, name_key = ?, price_fen_per_kg = ?, search_text = ?, "
            "merchant_id = ?, version = version + 1, updated_at = ? WHERE id = ? AND version = ?",
            (
                name,
                name_key(name),
                price_fen,
                search_text(name),
                merchant_id,
                utc_now(),
                product_id,
                version,
            ),
        )
    except sqlite3.IntegrityError:
        return _error(409, "duplicate_name", message=f"该商家下已存在同名货品：{name}")
    if cursor.rowcount == 0:
        return _error(409, "version_conflict", message="记录已被他人修改，请重新加载后再提交")

    updated = conn.execute(
        f"SELECT {SELECT_FIELDS} FROM products WHERE id = ?", (product_id,)
    ).fetchone()
    return jsonify(_serialize(updated, _merchant_names(conn)))


@bp.delete("/products/<int:product_id>")
def delete_product(product_id: int):
    conn = get_db()
    row = conn.execute("SELECT id, name, version FROM products WHERE id = ?", (product_id,)).fetchone()
    if row is None:
        return _error(404, "not_found", message="货品不存在")

    payload = request.get_json(silent=True) or {}
    raw_version = request.args.get("version", payload.get("version"))
    try:
        version = int(str(raw_version).strip())
    except (TypeError, ValueError):
        return _error(400, "validation_failed", fields={"version": "缺少有效的记录版本"})
    if version != row["version"]:
        return _error(409, "version_conflict", message="记录已被他人修改，请重新加载后再删除")

    cursor = conn.execute(
        "DELETE FROM products WHERE id = ? AND version = ?", (product_id, version)
    )
    if cursor.rowcount == 0:
        return _error(409, "version_conflict", message="记录已被他人修改，请重新加载后再删除")
    return jsonify(deleted=product_id, name=row["name"], total=count_products(conn))


def health_check():
    conn = get_db()
    try:
        products = count_products(conn)
    except sqlite3.Error:
        return jsonify(status="error", db="error"), 503
    return jsonify(status="ok", db="ok", products=products)


@bp.get("/health")
def health():
    return health_check()
