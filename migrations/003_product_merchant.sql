-- 003 货品关联商家：新增 merchant_id，可空（未指定商家）。

ALTER TABLE products ADD COLUMN merchant_id INTEGER REFERENCES merchants(id);

CREATE INDEX IF NOT EXISTS ix_products_merchant ON products (merchant_id);
