#!/bin/sh
# SQLite 在线备份：WAL 模式下不能直接 cp，必须走 .backup 生成一致快照。
# 用法：deploy/backup.sh            # 默认 /var/lib/suliao/suliao.sqlite3
# 环境变量：SULIAO_DB、SULIAO_BACKUP_DIR、SULIAO_BACKUP_DAYS
set -eu

DB="${SULIAO_DB:-/var/lib/suliao/suliao.sqlite3}"
DEST="${SULIAO_BACKUP_DIR:-/var/backups/suliao}"
RETAIN="${SULIAO_BACKUP_DAYS:-7}"
STAMP="$(date +%F)"

if [ ! -f "$DB" ]; then
    echo "备份失败：数据库不存在 $DB" >&2
    exit 1
fi

mkdir -p "$DEST"
sqlite3 "$DB" ".backup '$DEST/$STAMP.sqlite3'"
sqlite3 "$DEST/$STAMP.sqlite3" "PRAGMA integrity_check;" | grep -qx ok
find "$DEST" -name '*.sqlite3' -type f -mtime +"$RETAIN" -delete

echo "已备份 $DB -> $DEST/$STAMP.sqlite3（保留 ${RETAIN} 天）"
