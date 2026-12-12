"""金额解析与展示。

内部只用整数“分/公斤”。解析走 Decimal，拒绝浮点、负值、空白和超过两位小数。

兼容手机数字键盘的小数分隔符：`1,8`、`1，8`、`１．８` 都按 1.80 处理；
同时兼容千分位（`1,000` → 1000.00）与欧式写法（`1.234,56` → 1234.56）。
"""

from __future__ import annotations

import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

PRICE_MAX = Decimal("1000000")
PRICE_ERROR_EMPTY = "请填写进货价（元/公斤）"
PRICE_ERROR_NUMBER = "进货价必须是数字"
PRICE_ERROR_NEGATIVE = "进货价不能为负数"
PRICE_ERROR_PRECISION = "进货价最多两位小数"
PRICE_ERROR_RANGE = "进货价超出允许范围"

_SPACES = re.compile(r"[\s\u00a0\u202f\u3000]+")


def normalize_number_text(text: str) -> str:
    """把各种小数/千分位写法收敛成 Decimal 能直接解析的字符串。"""
    cleaned = _SPACES.sub("", unicodedata.normalize("NFKC", text))
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            # 欧式：1.234,56 → 1234.56
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            # 英式：1,234.56 → 1234.56
            cleaned = cleaned.replace(",", "")
        return cleaned
    if "," not in cleaned:
        return cleaned
    if cleaned.count(",") > 1:
        # 多个逗号只可能是千分位：1,234,567
        return cleaned.replace(",", "")
    head, _, tail = cleaned.partition(",")
    if 1 <= len(tail) <= 2:
        # 手机键盘的小数点：1,8 → 1.8
        return f"{head}.{tail}"
    if len(tail) == 3 and head.lstrip("-").isdigit():
        # 千分位：1,000 → 1000
        return f"{head}{tail}"
    return f"{head}.{tail}"


def parse_price_fen(raw: object) -> int:
    if raw is None:
        raise ValueError(PRICE_ERROR_EMPTY)
    if isinstance(raw, bool):
        raise ValueError(PRICE_ERROR_NUMBER)
    text = str(raw).strip()
    if not text:
        raise ValueError(PRICE_ERROR_EMPTY)
    normalized = normalize_number_text(text)
    try:
        value = Decimal(normalized)
    except (InvalidOperation, ValueError):
        raise ValueError(PRICE_ERROR_NUMBER)
    if not value.is_finite():
        raise ValueError(PRICE_ERROR_NUMBER)
    if value < 0:
        raise ValueError(PRICE_ERROR_NEGATIVE)
    if -value.as_tuple().exponent > 2:
        raise ValueError(PRICE_ERROR_PRECISION)
    if value > PRICE_MAX:
        raise ValueError(PRICE_ERROR_RANGE)
    return int((value * 100).to_integral_value(rounding=ROUND_HALF_UP))


def price_text(fen: int) -> str:
    """整数分转成固定的两位小数字符串，供接口与前端口径一致。"""
    return f"{fen // 100}.{fen % 100:02d}"
