"""塑料助剂速查页的数据层。

内容源是 `data/additives.md`，由 `tools/build_additives.py` 解析成
`data/additives.json`。本模块只负责把结构化内容与「检索别名、场景词、
自测题」合并成前端需要的载荷，不改动原文。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "additives.json"

# 每个条目可被检索的品种、牌号与行业叫法（原文里出现过的写法）
CODES: dict[str, list[str]] = {
    "lubricant": [
        "EBS", "硬脂酸", "硬脂酸钙", "硬脂酸锌", "PE蜡", "OPE蜡", "FT蜡", "石蜡",
        "GMS", "单硬脂酸甘油酯", "蒙旦酯蜡", "聚乙烯蜡", "氧化聚乙烯蜡", "费托蜡",
        "硅酮母粒", "硅酮粉", "聚硅氧烷",
    ],
    "mold_release": [
        "PETS", "季戊四醇四硬脂酸酯", "EBS", "硬脂酸锌", "蒙旦酯蜡", "硅油", "PDMS",
        "内脱模剂", "外脱模剂", "硅酮母粒", "硅酮粉",
    ],
    "dispersant": [
        "PE蜡", "PP蜡", "OPE蜡", "EBS", "蒙旦酯蜡", "色母分散蜡", "颜料润湿分散剂",
    ],
    "foaming": [
        "AC", "ADC", "OBSH", "偶氮二甲酰胺", "4,4′-氧代双苯磺酰肼", "碳酸氢钠",
        "柠檬酸", "CO2", "N2", "戊烷", "热膨胀微球",
    ],
    "primary_ao": ["1010", "1076", "1098", "245", "受阻酚", "AO", "抗氧剂"],
    "secondary_ao": ["168", "626", "DLTDP", "DSTDP", "亚磷酸酯", "硫代酯", "硫代二丙酸"],
    "uva": [
        "UV-531", "UV-P", "UV-326", "UV-234", "UV-1577", "UV-1164", "二苯甲酮",
        "苯并三唑", "三嗪", "UVA", "紫外线吸收剂",
    ],
    "hals": ["770", "622", "944", "2020", "HALS", "受阻胺", "受阻胺光稳定剂"],
    "compatibilizer": [
        "PP-g-MAH", "PE-g-MAH", "POE-g-MAH", "SEBS-g-MAH", "E-GMA", "马来酸酐接枝",
        "相溶剂", "增容剂", "相容剂",
    ],
    "coupling": [
        "KH-550", "KH-560", "KH-570", "DL-411", "DL411", "硅烷偶联剂", "铝酸酯",
        "钛酸酯", "APTES", "GPTMS",
    ],
    "nucleating": ["滑石粉", "苯甲酸钠", "NA-11", "NA-21", "α成核剂", "β成核剂", "成核剂"],
    "clarifier": [
        "DBS", "MDBS", "DMDBS", "Millad 3988", "Millad NX 8000", "山梨醇",
        "透明成核剂", "增透剂",
    ],
    "chain_extender": ["ADR 4468", "Joncryl ADR 4468", "双噁唑啉", "扩链剂", "IV"],
    "slip": ["芥酸酰胺", "油酸酰胺", "硬脂酰胺", "Slip", "硅酮爽滑", "爽滑母粒"],
    "antiblock": [
        "二氧化硅", "SiO2", "硅藻土", "滑石粉", "PMMA", "微球", "Antiblock",
        "抗粘连剂", "开口剂",
    ],
    "antifog": [
        "GMS", "GMO", "单油酸甘油酯", "聚甘油脂肪酸酯", "山梨醇酐脂肪酸酯", "Antifog", "流滴剂",
    ],
    "antistatic": ["乙氧基化脂肪胺", "GMS", "脂肪酸二乙醇酰胺", "季铵盐", "PEBA", "永久型抗静电剂"],
    "flame_retardant": [
        "ATH", "MDH", "AlPi", "APP", "MPP", "MCA", "DBDPE", "FR", "UL 94", "V-0",
        "红磷", "氢氧化铝", "氢氧化镁", "聚磷酸铵",
    ],
    "colorant": [
        "钛白粉", "PW6", "炭黑", "PBk7", "氧化铁红", "PR101", "PB15:3", "PG7",
        "酞菁蓝", "酞菁绿", "喹吖啶酮", "颜料索引号",
    ],
    "oba": ["OB", "OB-1", "KCB", "184", "393", "367", "OBA", "FBA", "荧光增白剂"],
    "wear": ["PTFE", "MoS2", "二硫化钼", "石墨", "硅酮母粒", "耐磨剂", "减摩耐磨剂", "自润滑"],
}

# 一个叫法可能指向多个条目（同物质多用途），顺序即展示顺序
ALIASES: list[dict] = [
    {"term": "EBS", "ids": ["lubricant", "mold_release", "dispersant"], "note": "乙撑双硬脂酰胺，可用于润滑、脱模和分散"},
    {"term": "乙撑双硬脂酰胺", "ids": ["lubricant", "mold_release", "dispersant"], "note": "EBS 的全名"},
    {"term": "抗氧剂", "ids": ["primary_ao", "secondary_ao"], "note": "分主抗氧剂与辅助抗氧剂"},
    {"term": "AO", "ids": ["primary_ao", "secondary_ao"], "note": "抗氧剂的英文缩写"},
    {"term": "光稳定剂", "ids": ["uva", "hals"], "note": "按机理分 UVA 与 HALS"},
    {"term": "相溶剂", "ids": ["compatibilizer"], "note": "规范名是相容剂（增容剂）"},
    {"term": "增容剂", "ids": ["compatibilizer"], "note": "规范名相容剂"},
    {"term": "流滴剂", "ids": ["antifog"], "note": "防雾剂在农膜行业的叫法"},
    {"term": "抗粘连剂", "ids": ["antiblock"], "note": "规范名开口剂"},
    {"term": "抗粘连", "ids": ["antiblock"], "note": "规范名开口剂"},
    {"term": "色母分散蜡", "ids": ["dispersant"], "note": "分散剂的行业叫法"},
    {"term": "硅油", "ids": ["mold_release"], "note": "外脱模剂的一种"},
    {"term": "滑石粉", "ids": ["nucleating", "antiblock"], "note": "可作成核剂，也可作无机开口剂"},
    {"term": "微球", "ids": ["foaming", "antiblock"], "note": "热膨胀微球用于发泡；PMMA 微球用于开口"},
    {"term": "GMS", "ids": ["lubricant", "antifog", "antistatic"], "note": "单硬脂酸甘油酯，多用途"},
    {"term": "硅酮母粒", "ids": ["lubricant", "mold_release"], "note": "可兼作润滑剂与内脱模剂，载体须与基材相容"},
    {"term": "硅酮粉", "ids": ["lubricant", "mold_release"], "note": "可兼作润滑剂与内脱模剂，无载体"},
]

# 现场问题 → 助剂。只用于召回与解释，答案依据仍来自原文案例
SCENES: list[dict] = [
    {"term": "袋口打不开", "ids": ["antiblock"], "note": "膜层粘连，先查开口剂"},
    {"term": "吸盘分不开", "ids": ["antiblock"], "note": "看膜层分离力与开袋成功率"},
    {"term": "开袋", "ids": ["antiblock"], "note": "看膜层分离力与开袋成功率"},
    {"term": "走膜发涩", "ids": ["slip"], "note": "看动摩擦系数 COF"},
    {"term": "走膜", "ids": ["slip"], "note": "看动摩擦系数 COF"},
    {"term": "摩擦系数", "ids": ["slip"], "note": "爽滑剂的主要指标"},
    {"term": "结水滴", "ids": ["antifog"], "note": "冷凝水成珠，看冷雾或热雾条件"},
    {"term": "起雾", "ids": ["antifog"], "note": "区分冷雾、热雾与长期流滴"},
    {"term": "黏口模", "ids": ["lubricant"], "note": "外润滑不足，看口模积料"},
    {"term": "口模积料", "ids": ["lubricant"], "note": "外润滑不足的典型现象"},
    {"term": "顶出白印", "ids": ["mold_release"], "note": "看顶出力、拉伤与模垢"},
    {"term": "拉伤", "ids": ["mold_release"], "note": "脱模阻力过大"},
    {"term": "黑点", "ids": ["dispersant"], "note": "看粗颗粒数与过滤压力值 FPV"},
    {"term": "色点", "ids": ["dispersant"], "note": "看颜料分散与团聚"},
    {"term": "泡孔", "ids": ["foaming"], "note": "看密度、泡孔大小与均匀性"},
    {"term": "减重", "ids": ["foaming"], "note": "发泡剂的核心目标"},
    {"term": "脆裂", "ids": ["primary_ao"], "note": "热氧老化，看伸长率保持率"},
    {"term": "热老化", "ids": ["primary_ao"], "note": "主抗氧剂的主要场景"},
    {"term": "多次挤出", "ids": ["secondary_ao"], "note": "看 MFR 与黄度变化"},
    {"term": "流动越来越快", "ids": ["secondary_ao"], "note": "回用降解，补加辅助抗氧剂"},
    {"term": "紫外", "ids": ["uva"], "note": "看吸收波段与制品厚度"},
    {"term": "透过率", "ids": ["uva"], "note": "按实际膜厚测紫外－可见光谱"},
    {"term": "扁丝", "ids": ["hals"], "note": "户外编织袋扁丝，看强度与伸长率"},
    {"term": "一拉就断", "ids": ["hals"], "note": "光氧老化后的脆断"},
    {"term": "界面开裂", "ids": ["compatibilizer"], "note": "共混回料，看分散相与冲击强度"},
    {"term": "共混", "ids": ["compatibilizer"], "note": "看两种树脂的界面结合"},
    {"term": "冷却时间", "ids": ["nucleating"], "note": "看成核温度与实际定型时间"},
    {"term": "翘曲", "ids": ["nucleating"], "note": "看收缩与平整度"},
    {"term": "发蒙", "ids": ["clarifier"], "note": "透明 PP 雾度偏高"},
    {"term": "雾度", "ids": ["clarifier"], "note": "看雾度与壁厚"},
    {"term": "下垂", "ids": ["chain_extender"], "note": "熔体强度不足，看 IV 与挤出压力"},
    {"term": "熔体强度", "ids": ["chain_extender"], "note": "再生 PET/PLA 的扩链场景"},
    {"term": "静电", "ids": ["antistatic"], "note": "看表面电阻与静电衰减"},
    {"term": "表面电阻", "ids": ["antistatic"], "note": "抗静电剂的主要指标"},
    {"term": "V-0", "ids": ["flame_retardant"], "note": "UL 94 等级，须写明厚度"},
    {"term": "UL94", "ids": ["flame_retardant"], "note": "UL 94 等级，须写明厚度"},
    {"term": "阻燃", "ids": ["flame_retardant"], "note": "看树脂、标准、等级与最小壁厚"},
    {"term": "色差", "ids": ["colorant"], "note": "看 ΔE 与同色异谱"},
    {"term": "打样", "ids": ["colorant"], "note": "用实际树脂、壁厚与纹理制样"},
    {"term": "白度", "ids": ["oba"], "note": "看紫外条件下的白度与色调"},
    {"term": "偏黄", "ids": ["oba"], "note": "荧光增白剂针对的是视觉黄感"},
    {"term": "磨损", "ids": ["wear"], "note": "看摩擦系数与磨损率"},
    {"term": "间隙变大", "ids": ["wear"], "note": "长期磨损，看尺寸变化"},
    {"term": "粘模", "ids": ["mold_release", "lubricant"], "note": "脱模剂或润滑剂都可能相关，先看是外润滑不足还是脱模阻力大"},
    {"term": "表面爽滑", "ids": ["lubricant"], "note": "硅酮类可提高制品表面爽滑性"},
]

# 自测：现象 → 助剂名 → 原文依据
QUIZZES: list[dict] = [
    {
        "id": "slip_vs_antiblock",
        "question": "PE 袋能打开，但在包装机上走膜发涩，该先查哪一项？如果吸盘分不开袋口呢？",
        "answer": "走膜发涩查爽滑剂，指标是动摩擦系数（COF）；袋口分层、吸盘分不开查开口剂，指标是膜层分离力与开袋成功率。",
        "item_id": "slip",
        "related": ["antiblock"],
    },
    {
        "id": "lubricant_vs_release",
        "question": "PVC 挤出时黏口模，与 PC 外壳顶出时留下白印，分别从哪一项读起？",
        "answer": "黏口模读润滑剂，看外润滑与口模积料；顶出白印读脱模剂，看顶出力、拉伤与模垢。",
        "item_id": "lubricant",
        "related": ["mold_release"],
    },
    {
        "id": "uva_vs_hals",
        "question": "要控制透明片材某一波段的紫外透过率，优先查谁？户外 PP 扁丝老化后变脆，又该读哪个案例？",
        "answer": "控制某一波段透过率查 UVA，看吸收光谱与膜厚；扁丝变脆查 HALS，看拉伸强度与断裂伸长率保持率。",
        "item_id": "uva",
        "related": ["hals"],
    },
    {
        "id": "ebs_multi",
        "question": "EBS 在配方里能同时做哪几件事？",
        "answer": "乙撑双硬脂酰胺（EBS）可作润滑剂、脱模剂，也用于颜料分散，三类条目各给一项用途。",
        "item_id": "lubricant",
        "related": ["mold_release", "dispersant"],
    },
]


@lru_cache(maxsize=1)
def _raw() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def payload() -> dict:
    raw = _raw()
    items = []
    for item in raw["items"]:
        entry = dict(item)
        entry["codes"] = CODES.get(item["id"], [])
        entry["aliases"] = [alias["term"] for alias in ALIASES if item["id"] in alias["ids"]]
        items.append(entry)

    categories = []
    for category in raw["categories"]:
        entry = dict(category)
        entry["count"] = len(category["item_ids"])
        categories.append(entry)

    return {
        "source": raw.get("source", "data/additives.md"),
        "total": len(items),
        "categories": categories,
        "items": items,
        "aliases": ALIASES,
        "scenes": SCENES,
        "quizzes": QUIZZES,
    }


def total() -> int:
    return payload()["total"]
