"""事实层渲染的公共部件（中文字典、宽度对齐、导出）。

口径约定：报告只写**事实**（位置、角度、时刻），不掺占星解读。
两个入口脚本的段落格式本来就不同（chart.py 的本命段落与 forecast.py 的
并不一致），所以这里只抽「原子件」，不强行合并段落渲染函数 —— 合并会改
输出字节，而输出中立性是本项目的最高优先。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

SIGN_CN = {
    "Ari": "白羊", "Tau": "金牛", "Gem": "双子", "Can": "巨蟹",
    "Leo": "狮子", "Vir": "处女", "Lib": "天秤", "Sco": "天蝎",
    "Sag": "射手", "Cap": "摩羯", "Aqu": "水瓶", "Pis": "双鱼",
}

POINT_CN = {
    "Sun": "太阳", "Moon": "月亮", "Mercury": "水星", "Venus": "金星",
    "Mars": "火星", "Jupiter": "木星", "Saturn": "土星", "Uranus": "天王星",
    "Neptune": "海王星", "Pluto": "冥王星", "Chiron": "凯龙星",
    "True_North_Lunar_Node": "北交点", "Mean_North_Lunar_Node": "北交点",
    "True_South_Lunar_Node": "南交点", "Mean_Lilith": "莉莉丝",
    "True_Lilith": "莉莉丝", "Ascendant": "上升", "Medium_Coeli": "天顶",
    "Descendant": "下降", "Imum_Coeli": "天底", "Pars_Fortunae": "福点",
}

ASPECT_CN = {
    "conjunction": "合", "opposition": "冲", "square": "刑",
    "trine": "三合", "sextile": "六合", "quincunx": "梅花",
    "semi-sextile": "半六合", "semi-square": "半刑",
    "sesquiquadrate": "补八分", "quintile": "五分", "biquintile": "双五分",
}

HOUSE_CN = ["一", "二", "三", "四", "五", "六",
            "七", "八", "九", "十", "十一", "十二"]

HOUSE_LABEL_CN = {
    "First_House": "第一宫", "Second_House": "第二宫", "Third_House": "第三宫",
    "Fourth_House": "第四宫", "Fifth_House": "第五宫", "Sixth_House": "第六宫",
    "Seventh_House": "第七宫", "Eighth_House": "第八宫",
    "Ninth_House": "第九宫", "Tenth_House": "第十宫",
    "Eleventh_House": "第十一宫", "Twelfth_House": "第十二宫",
}

MOVEMENT_CN = {"Applying": "入相", "Separating": "出相"}

HOUSE_NAME_TO_NUM = {
    "First_House": 1, "Second_House": 2, "Third_House": 3, "Fourth_House": 4,
    "Fifth_House": 5, "Sixth_House": 6, "Seventh_House": 7,
    "Eighth_House": 8, "Ninth_House": 9, "Tenth_House": 10,
    "Eleventh_House": 11, "Twelfth_House": 12,
}


def w(s: str) -> int:
    """显示宽度：中日韩字符占 2 列，否则中文表格对不齐。"""
    return sum(2 if ord(c) > 0x2E80 else 1 for c in s)


def pad(s: str, width: int, align: str = "<") -> str:
    gap = max(0, width - w(s))
    if align == ">":
        return " " * gap + s
    if align == "^":
        left = gap // 2
        return " " * left + s + " " * (gap - left)
    return s + " " * gap


def cn_point(name: str) -> str:
    return POINT_CN.get(name, name)


def cn_aspect(name: str) -> str:
    return ASPECT_CN.get(name, name)


def write_events_csv(rows: list[dict], outdir: Path) -> None:
    """流年相位 CSV/JSON 的公共导出（口径与原 forecast.export_events 一致）。"""
    if not rows:
        return
    (outdir / "流年相位.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    for fname, subset in (
            ("流年相位.csv", rows),
            ("流年相位_日月水金细相位.csv",
             [r for r in rows if r["流年星"] in ("太阳", "金星", "水星")])):
        with open(outdir / fname, "w", encoding="utf-8-sig", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            wr.writeheader()
            wr.writerows(subset)


def write_csv(path: Path, rows: Iterable[dict], fieldnames: list[str]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=fieldnames)
        wr.writeheader()
        wr.writerows(rows)


def provenance(birth: dict, config: dict, degraded: dict | None = None,
               extra: dict | None = None) -> dict:
    """生成参数块（计划 §7.2）。

    **为什么不写进报告抬头**：D8 要求「修复不得改变既有报告字节」，
    抬头加字会让所有历史产物对不上。所以落成同目录的旁挂文件
    `_provenance.json` —— 既让每份产出自带可信度说明，又不动报告一个字节。
    """
    from importlib.metadata import PackageNotFoundError, version

    def ver(dist: str) -> str | None:
        try:
            return version(dist)
        except PackageNotFoundError:
            return None

    out = {
        "generated_at": None,          # 由调用方填，避免这里引入时间不确定性
        "birth": birth,
        "config": config,
        "engines": {
            "kerykeion": ver("kerykeion"),
            "libephemeris": ver("libephemeris"),
            "pyswisseph": ver("pyswisseph"),
            "python": None,
        },
        "chiron_source": "libephemeris-keplerian-fallback"
                         if degraded else "se1 (seas_18.se1)",
        "degraded": degraded,
        # 分发这些产物时要一并交代的许可证信息（Kerykeion 是 AGPL-3.0，
        # 本 skill 因此同样以 AGPL-3.0 发布）
        "license": {
            "skill": "AGPL-3.0",
            "license_file": "LICENSE",
            "note": ("Kerykeion / libephemeris 为 AGPL-3.0，本 skill 与由其生成的"
                     "产物同样按 AGPL-3.0 分发；转发给他人时请保留 LICENSE 与署名。"),
            "third_party": {"kerykeion": "AGPL-3.0",
                            "libephemeris": "AGPL-3.0",
                            "pyswisseph": "AGPL-3.0 / 商业双许可",
                            "sxtwl": "见其仓库许可"},
        },
    }
    import platform
    import sys
    out["engines"]["python"] = platform.python_version()
    out["engines"]["executable"] = sys.executable
    if extra:
        out.update(extra)
    return out
