"""把《塑料助剂品种用途与选型要点.md》解析成结构化 JSON。

用法：python tools/build_additives.py [源 md] [输出 json]

约定（见《塑料助剂查询页面开发说明》第 6 节）：
- 按二级标题识别大类，按表头名提取五列，不靠简单竖线拆分（支持转义 \\|）；
- 保留加粗、链接与上下标字符，链接地址原样输出；
- 表外说明（润滑与脱模的关系、UVA 与 HALS 的说明）与参考资料单独保留；
- 缺字段、表头不符、条目数量异常时直接报错，并指出大类与行号。
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

EXPECTED_COLUMNS = ("助剂类别", "常见品种或行业叫法", "主要用途", "选型要点", "实际举例")
EXPECTED_COUNTS = {"加工成型类": 4, "稳定与防老化类": 4, "力学性能与结构改性类": 5, "表面、外观与功能类": 8}

CATEGORY_META = {
    "加工成型类": ("processing", 1),
    "稳定与防老化类": ("stability", 2),
    "力学性能与结构改性类": ("mechanics", 3),
    "表面、外观与功能类": ("surface", 4),
}

ITEM_IDS = {
    "润滑剂": "lubricant",
    "脱模剂": "mold_release",
    "分散剂": "dispersant",
    "发泡剂": "foaming",
    "主抗氧剂": "primary_ao",
    "辅助抗氧剂": "secondary_ao",
    "紫外线吸收剂（UVA）": "uva",
    "受阻胺光稳定剂（HALS）": "hals",
    "相容剂（增容剂）": "compatibilizer",
    "偶联剂": "coupling",
    "成核剂": "nucleating",
    "增透剂（透明成核剂）": "clarifier",
    "扩链剂": "chain_extender",
    "爽滑剂": "slip",
    "开口剂（抗粘连剂）": "antiblock",
    "防雾剂（流滴剂）": "antifog",
    "抗静电剂": "antistatic",
    "阻燃剂（FR）": "flame_retardant",
    "着色剂": "colorant",
    "荧光增白剂": "oba",
    "耐磨剂": "wear",
}

LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
HEADING_RE = re.compile(r"^##\s+(?:[一二三四五六七八九十]+、)?(.+?)\s*$")


def inline_html(text: str) -> str:
    """先转义再套用有限的 Markdown 行内语法，保证内容不能注入标签。"""
    escaped = html.escape(text, quote=False)
    escaped = LINK_RE.sub(
        lambda m: '<a href="{url}" target="_blank" rel="noopener noreferrer">{text}</a>'.format(
            url=html.escape(m.group(2), quote=True), text=m.group(1)
        ),
        escaped,
    )
    return BOLD_RE.sub(r"<strong>\1</strong>", escaped)


def plain(text: str) -> str:
    return BOLD_RE.sub(r"\1", LINK_RE.sub(r"\1", text)).replace("**", "").strip()


def split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    cells, buf, escaped = [], [], False
    for char in line:
        if escaped:
            buf.append(char)
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == "|":
            cells.append("".join(buf).strip())
            buf = []
            continue
        buf.append(char)
    cells.append("".join(buf).strip())
    return cells


def parse(md_text: str) -> dict:
    lines = md_text.splitlines()
    categories: list[dict] = []
    items: list[dict] = []
    references: list[dict] = []
    current: dict | None = None
    index = 0
    in_references = False

    while index < len(lines):
        line = lines[index]
        heading = HEADING_RE.match(line)
        if heading:
            title = heading.group(1).strip()
            in_references = title == "参考资料"
            current = None
            if title in CATEGORY_META:
                category_id, order = CATEGORY_META[title]
                current = {
                    "id": category_id,
                    "name": title,
                    "order": order,
                    "notes": [],
                    "item_ids": [],
                }
                categories.append(current)
            index += 1
            continue

        if in_references:
            for match in re.finditer(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", line):
                references.append({"title": match.group(1), "url": match.group(2)})
            index += 1
            continue

        if current is not None and line.strip().startswith("|"):
            header = split_row(line)
            if header[0] != EXPECTED_COLUMNS[0]:
                index += 1
                continue
            if tuple(header[:5]) != EXPECTED_COLUMNS:
                raise SystemExit(f"{current['name']} 表头不符：{header}")
            separator = lines[index + 1] if index + 1 < len(lines) else ""
            if not re.match(r"^\|[\s:|-]+\|$", separator.strip()):
                raise SystemExit(f"{current['name']} 第 {index + 2} 行缺少表格分隔行")
            index += 2
            while index < len(lines) and lines[index].strip().startswith("|"):
                row_no = index + 1
                cells = split_row(lines[index])
                if len(cells) < 5:
                    raise SystemExit(f"{current['name']} 第 {row_no} 行只有 {len(cells)} 列")
                name = cells[0]
                if name not in ITEM_IDS:
                    raise SystemExit(f"{current['name']} 第 {row_no} 行出现未登记条目：{name}")
                item = {
                    "id": ITEM_IDS[name],
                    "name": name,
                    "category_id": current["id"],
                    "category_name": current["name"],
                    "order": len(items) + 1,
                    "varieties_html": inline_html(cells[1]),
                    "uses_html": inline_html(cells[2]),
                    "selection_html": inline_html(cells[3]),
                    "example_html": inline_html(cells[4]),
                    "varieties_text": plain(cells[1]),
                    "uses_text": plain(cells[2]),
                    "selection_text": plain(cells[3]),
                    "example_text": plain(cells[4]),
                }
                items.append(item)
                current["item_ids"].append(item["id"])
                index += 1
            continue

        if current is not None and line.strip() and not line.strip().startswith("#"):
            current["notes"].append(inline_html(line.strip()))

        index += 1

    for category in categories:
        expected = EXPECTED_COUNTS[category["name"]]
        if len(category["item_ids"]) != expected:
            raise SystemExit(
                f"{category['name']} 应为 {expected} 项，实际 {len(category['item_ids'])} 项"
            )
    if len(items) != sum(EXPECTED_COUNTS.values()):
        raise SystemExit(f"总条目应为 21 项，实际 {len(items)} 项")

    ids = [item["id"] for item in items]
    if len(set(ids)) != len(ids):
        raise SystemExit("条目 ID 重复")

    return {
        "source": "data/additives.md",
        "categories": categories,
        "items": items,
        "references": references,
    }


def main() -> int:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/additives.md")
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("data/additives.json")
    data = parse(source.read_text(encoding="utf-8"))
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = ", ".join(f"{c['name']}={len(c['item_ids'])}" for c in data["categories"])
    print(f"已生成 {target}：{len(data['items'])} 项（{counts}），参考资料 {len(data['references'])} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
