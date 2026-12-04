"""初始化数据包导入。

用法：
    python -m app.seed --source seeds/seed.example.json --expect-count 105
    python -m app.seed --source /opt/suliao/seed.json --expect-count 105

规则（见 README 第 1 节）：
- 只在 meta.seed_version 缺失时写入；已初始化则跳过，避免覆盖人工数据；
- 全部插入与初始化标记在同一事务内完成，任何一条失败整体回滚；
- 品名与价格逐条校验，报错带源行号，便于回查原表。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .db import (
    apply_migrations,
    connect,
    count_products,
    get_meta,
    set_meta,
    utc_now,
)
from .money import parse_price_fen
from .search import display_name, name_key, search_text


def load_pack(source: str | Path) -> tuple[list[dict], str, str]:
    data = json.loads(Path(source).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        items = data.get("products") or []
        version = str(data.get("seed_version") or "1")
        label = str(data.get("source") or source)
    elif isinstance(data, list):
        items, version, label = data, "1", str(source)
    else:
        raise ValueError("数据包必须是 JSON 对象或数组")
    return items, version, label


def seed_file(
    conn,
    source: str | Path,
    expect_count: int | None = None,
    force: bool = False,
) -> dict:
    items, version, label = load_pack(source)
    if expect_count is not None and len(items) != expect_count:
        raise ValueError(f"初始化数据包应为 {expect_count} 条，实际 {len(items)} 条")

    current = get_meta(conn, "seed_version")
    if current is not None and not force:
        return {
            "status": "skipped",
            "reason": f"数据库已初始化（seed_version={current}）",
            "count": count_products(conn),
        }

    rows: list[tuple[str, str, int, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"第 {index} 条不是对象")
        row_hint = item.get("source_row", index)
        name = display_name(item.get("name"))
        if not name:
            raise ValueError(f"源行 {row_hint}：品名为空")
        key = name_key(name)
        if key in seen:
            raise ValueError(f"源行 {row_hint}：品名重复（{name}）")
        seen.add(key)
        try:
            price_fen = parse_price_fen(item.get("price"))
        except ValueError as exc:
            raise ValueError(f"源行 {row_hint}（{name}）：{exc}") from exc
        rows.append((name, key, price_fen, search_text(name)))

    conn.execute("BEGIN IMMEDIATE")
    try:
        if force:
            conn.execute("DELETE FROM products")
        now = utc_now()
        for name, key, price_fen, text in rows:
            conn.execute(
                "INSERT INTO products (name, name_key, price_fen_per_kg, search_text, version, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, 1, ?, ?)",
                (name, key, price_fen, text, now, now),
            )
        set_meta(conn, "seed_version", version)
        set_meta(conn, "seed_source", label)
        set_meta(conn, "seed_count", str(len(rows)))
        set_meta(conn, "seeded_at", now)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise

    return {"status": "seeded", "count": len(rows), "version": version}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="导入首版货品数据包")
    parser.add_argument("--source", required=True, help="数据包 JSON 路径")
    parser.add_argument("--db", default=None, help="覆盖 SULIAO_DB 的数据库路径")
    parser.add_argument(
        "--expect-count",
        type=int,
        default=None,
        help="校验条目数，例如正式数据包固定 105",
    )
    parser.add_argument("--force", action="store_true", help="清空现有货品后重新导入")
    args = parser.parse_args(argv)

    db_path = args.db or os.environ.get("SULIAO_DB") or "var/suliao.sqlite3"
    conn = connect(db_path)
    try:
        apply_migrations(conn)
        result = seed_file(conn, args.source, args.expect_count, args.force)
    finally:
        conn.close()

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
