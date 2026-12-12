-- 002 商家卡片：每张卡片代表一个商家，名称可改。
-- 首次应用时预置三张卡片，方便直接改名使用。

CREATE TABLE IF NOT EXISTS merchants (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT    NOT NULL,
    name_key   TEXT    NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    version    INTEGER NOT NULL DEFAULT 1,
    created_at TEXT    NOT NULL,
    updated_at TEXT    NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_merchants_name_key ON merchants (name_key);
CREATE INDEX IF NOT EXISTS ix_merchants_order ON merchants (sort_order, id);

INSERT INTO merchants (name, name_key, sort_order, version, created_at, updated_at)
VALUES
    ('商家 1', '商家1', 1, 1, strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'), strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now')),
    ('商家 2', '商家2', 2, 1, strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'), strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now')),
    ('商家 3', '商家3', 3, 1, strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'), strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'));
