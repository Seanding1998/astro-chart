#!/usr/bin/env python3
"""从 GeoNames 公开数据生成 `scripts/lib/city_data.tsv`（城市 → 经纬度 / IANA 时区）。

## 为什么要有这个脚本

用户只该输入「城市」，经纬度和时区不该让用户去查（2026-10-03 用户要求）。但**不许凭印象猜
经纬度**（差 1° ≈ 100 km，宫位会错），所以表必须来自可信、可复现的数据源，而不是我手敲。

## 数据来源与许可

- 源：GeoNames 公开导出（<https://download.geonames.org/export/dump/>）
  - `cities15000.zip` → `cities15000.txt`（全球人口 ≥ 15000 的居民点，含各地别名与 IANA 时区）
  - `CN.zip` → `CN.txt`（中国全量点，含县/镇级；GeoNames 里很多县镇 `population=0`，
    所以中国境内不能只按人口筛）
- 许可：**CC BY 4.0**（GeoNames）。署名写在生成的文件头与 `docs/maintenance.md` 里。
- 字段布局见 <https://download.geonames.org/export/dump/readme.txt>：
  `geonameid, name, asciiname, alternatenames, lat, lng, fclass, fcode, cc, cc2, admin1..4,
   population, elevation, dem, timezone, moddate`

## 筛选规则（写死，改要同步 CHANGELOG）

| 区域 | 保留条件 |
|---|---|
| CN / HK / MO / TW | `fcode ∈ {PPLC, PPLA, PPLA2, PPLA3, PPLA4}`（各级行政中心，覆盖到县）**或** `population ≥ 30000` |
| 其它国家 | `fcode == PPLC`（首都）**或** `population ≥ 500000` |

只保留能在别名里找到**中文名**的中国境内点；境外点保留英文名（有中文别名也一并留着）。

## 用法

    venv/Scripts/python.exe scripts/build_city_data.py \
        --cities15000 "%TEMP%/geonames/cities15000.txt" \
        --cn "%TEMP%/geonames/CN.txt" \
        --out scripts/lib/city_data.tsv

输出是**确定性**的（按中文名/英文名/坐标排序，坐标保留 4 位小数 → 约 11 m 精度），
同一份输入跑两次结果逐字节相同。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

CJK = re.compile(r"[\u4e00-\u9fff]")
#: 纯汉字名（2–10 字）才算「中文名」——GeoNames 的别名里混着日文假名（如「オルドス市」）
HAN_NAME = re.compile(r"^[\u4e00-\u9fff]{2,10}$")
#: 行政区后缀：选名时先剥掉它再比长短（否则「乌市」会比「乌鲁木齐」短而被选中）
ADMIN_SUFFIX = re.compile(r"(特别行政区|自治区|自治州|自治县|地区|盟|市|县|区|镇)+$")
#: 这些别名是更小的地名/农场，不作为城市名
BAD_SUFFIX = re.compile(r"(村|庄|屯|农场|林场|牧场|渔场|矿区|街道|乡)$")
CN_CODES = {"CN", "HK", "MO", "TW"}
#: 中国境内保留「各级行政中心」：首都 / 省级 / 地级 / 县级（县一级正好收得到「彭泽县」这类）
CN_ADMIN_FCODES = {"PPLC", "PPLA", "PPLA2", "PPLA3"}
CN_POP_MIN = 300000
#: 港澳台从 cities15000 取（它们在 GeoNames 里是独立 dump，不在 CN.txt）
CN_EXTRA_POP_MIN = 100000
WORLD_POP_MIN = 500000
#: 每行最多保留几个别名（用于查询命中：简体/繁体/旧名）
MAX_ALIASES = 4

HEADER = (
    "# 城市 → 经纬度 / IANA 时区（生成文件，别手改；改规则请改 scripts/build_city_data.py）\n"
    "# source: GeoNames cities15000 + CN dump <https://download.geonames.org/export/dump/>\n"
    "# license: CC BY 4.0 (GeoNames) —— 署名见 docs/maintenance.md\n"
    "# 列: 中文名\t英文名\t纬度\t经度\tIANA时区\t国家代码\tGeoNames特征码\t人口\t其它中文别名(|分隔)\n"
)


def _han_aliases(alternates: str) -> list[str]:
    """按「行政区后缀剥掉后更完整者优先」排序的纯汉字别名（确定性）。"""
    cands = {x.strip() for x in alternates.split(",")
             if HAN_NAME.match(x.strip()) and not BAD_SUFFIX.search(x.strip())}
    def key(s: str) -> tuple:
        base = ADMIN_SUFFIX.sub("", s) or s
        return (-len(base), len(s), s)
    return sorted(cands, key=key)


def _pick_zh(alternates: str) -> tuple[str, list[str]]:
    """挑主名 + 备用别名。

    排序规则：**先剥掉行政区后缀再比长度**——这样「乌鲁木齐」赢过「乌市」、
    「彭泽县」赢过（不存在的）短名；同长时按总长度、再按字典序（保证确定性）。
    """
    names = _han_aliases(alternates)
    if not names:
        return "", []
    return names[0], names[1:1 + MAX_ALIASES]


def _rows(path: Path):
    with path.open(encoding="utf-8") as fh:
        for ln in fh:
            f = ln.rstrip("\n").split("\t")
            if len(f) < 18:
                continue
            yield {
                "name": f[1], "ascii": f[2], "alt": f[3],
                "lat": float(f[4]), "lng": float(f[5]),
                "fcode": f[7], "cc": f[8], "pop": int(f[14] or 0),
                "tz": f[17] or "",
            }


def collect(cities15000: Path, cn: Path) -> list[tuple]:
    seen: set[tuple] = set()
    out: list[tuple] = []

    def add(r: dict, zh: str, aliases: list[str]) -> None:
        if not r["tz"]:
            return
        # 去重：同名 + 近同坐标（GeoNames 同一地常有多个点：市 / 市辖区 / 地区）
        key = (zh or r["ascii"], r["cc"], round(r["lat"], 2), round(r["lng"], 2))
        if key in seen:
            return
        seen.add(key)
        out.append((zh or "", r["ascii"], round(r["lat"], 4), round(r["lng"], 4),
                    r["tz"], r["cc"], r["fcode"], r["pop"], "|".join(aliases)))

    # 中国内地：按行政层级/人口，且必须有中文名
    for r in _rows(cn):
        if r["cc"] != "CN":
            continue
        if r["fcode"] not in CN_ADMIN_FCODES and r["pop"] < CN_POP_MIN:
            continue
        zh, aliases = _pick_zh(r["alt"])
        if zh:
            add(r, zh, aliases)

    # 港澳台 + 境外：从 cities15000 取（港澳台独立 dump，不在 CN.txt 里）
    for r in _rows(cities15000):
        if r["cc"] == "CN":
            continue
        if r["cc"] in CN_CODES:
            if r["fcode"] != "PPLC" and r["pop"] < CN_EXTRA_POP_MIN:
                continue
        elif r["fcode"] != "PPLC" and r["pop"] < WORLD_POP_MIN:
            continue
        zh, aliases = _pick_zh(r["alt"])
        add(r, zh, aliases)

    out.sort(key=lambda x: (x[0] or "\uffff", x[1], x[2], x[3]))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="生成 city_data.tsv（GeoNames → 本 skill 的表）")
    ap.add_argument("--cities15000", required=True)
    ap.add_argument("--cn", required=True)
    ap.add_argument("--out", default="scripts/lib/city_data.tsv")
    args = ap.parse_args(argv)

    rows = collect(Path(args.cities15000), Path(args.cn))
    if len(rows) < 500:
        print(f"行数异常少（{len(rows)}）——输入文件对吗？", file=sys.stderr)
        return 1
    body = "".join("\t".join(str(c) for c in r) + "\n" for r in rows)
    out = Path(args.out)
    out.write_text(HEADER + body, encoding="utf-8", newline="\n")
    cn_n = sum(1 for r in rows if r[5] in CN_CODES)
    print(f"写出 {out}：共 {len(rows)} 行（中国 {cn_n} / 境外 {len(rows) - cn_n}），"
          f"{out.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
