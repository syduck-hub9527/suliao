-- 001 初始表结构：货品、元数据与检索索引
-- 价格统一存整数“分/公斤”，避免浮点误差；界面展示时再转成两位小数字符串。

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    name_key         TEXT    NOT NULL,
    price_fen_per_kg INTEGER NOT NULL CHECK (price_fen_per_kg >= 0),
    search_text      TEXT    NOT NULL,
    version          INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT    NOT NULL,
    updated_at       TEXT    NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_products_name_key ON products (name_key);
CREATE INDEX IF NOT EXISTS ix_products_price ON products (price_fen_per_kg, id);
CREATE INDEX IF NOT EXISTS ix_products_updated ON products (updated_at DESC, id DESC);
