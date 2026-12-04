"""检索归一化、拼音索引与相关度评分。

规则来自规格：
- 归一化只作用于检索，展示始终使用原表品名；
- 兼容全半角、大小写、型号中的空格与常见连字符；
- 中文支持局部匹配，同时支持全拼与拼音首字母；
- 相关度顺序：完整品名 > 品名前缀 > 普通包含 > 拼音/型号命中。
"""

from __future__ import annotations

import re
import unicodedata

from pypinyin import Style, lazy_pinyin

_DASHES = "-\u2010\u2011\u2012\u2013\u2014\u2015\u2212\uff0d_\u00ad"
_WHITESPACE = re.compile(r"[\s\u3000]+")
_DASH_RE = re.compile(f"[{re.escape(_DASHES)}]")

TIER_EXACT = 100
TIER_PREFIX = 80
TIER_NAME = 60
TIER_SEARCH = 45
TIER_TOKENS = 20

NAME_MAX_LENGTH = 120


def nfkc(text: str | None) -> str:
    """全角转半角、兼容字符归一。"""
    return unicodedata.normalize("NFKC", text or "")


def display_name(name: str | None) -> str:
    """展示与入库用的品名：只压缩首尾与连续空白，保留原大小写、全角括号和连字符。"""
    return _WHITESPACE.sub(" ", name or "").strip()


def name_key(name: str | None) -> str:
    """唯一约束用的规范化品名：忽略大小写、空白与连字符。"""
    compact = _WHITESPACE.sub("", nfkc(name).casefold())
    return _DASH_RE.sub("", compact)


def _pinyin_forms(name: str) -> tuple[str, str]:
    base = nfkc(name).casefold()
    full = "".join(lazy_pinyin(base, style=Style.NORMAL))
    initials = "".join(lazy_pinyin(base, style=Style.FIRST_LETTER))
    return full, initials


def search_text(name: str) -> str:
    """写入 search_text 列的全部检索形态，空格分隔后按子串匹配。"""
    base = nfkc(name).casefold()
    full, initials = _pinyin_forms(name)
    forms = {
        base,
        _WHITESPACE.sub("", base),
        _DASH_RE.sub("", _WHITESPACE.sub("", base)),
        full,
        initials,
        _DASH_RE.sub("", _WHITESPACE.sub("", full)),
    }
    return " ".join(sorted(form for form in forms if form))


def query_tokens(query: str | None) -> list[str]:
    """空格分词，各词均须命中；词的顺序不影响结果。"""
    return [token for token in _WHITESPACE.split(nfkc(query).casefold()) if token]


def relevance(query: str | None, name: str, text: str) -> int:
    key = name_key(query)
    if not key:
        return 0
    target = name_key(name)
    if target == key:
        return TIER_EXACT
    if target.startswith(key):
        return TIER_PREFIX
    if key in target:
        return TIER_NAME
    if key in text:
        return TIER_SEARCH
    return TIER_TOKENS
