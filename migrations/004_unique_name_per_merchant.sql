-- 004 品名唯一性按商家隔离：同一商家内不允许重名，不同商家可以同名。

DROP INDEX IF EXISTS ux_products_name_key;

CREATE UNIQUE INDEX IF NOT EXISTS ux_products_merchant_name
    ON products (merchant_id, name_key);

CREATE INDEX IF NOT EXISTS ix_products_name_key ON products (name_key);
