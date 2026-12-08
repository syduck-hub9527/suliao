"""导出前端检索载荷，供 tools/check_search.js 做验收。

用法：python tools/export_payload.py [输出路径，默认 var/payload.json]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.additives import payload  # noqa: E402


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "var" / "payload.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload(), ensure_ascii=False), encoding="utf-8")
    print(f"已导出 {target}：{len(payload()['items'])} 项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
