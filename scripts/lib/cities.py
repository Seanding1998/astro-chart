"""城市 → 经纬度 / IANA 时区（GeoNames 数据，见 `city_data.tsv` 头部与 `docs/maintenance.md`）。

## 为什么要有这一层

用户只该输入「城市」，经纬度和时区不该让用户去查（2026-10-03 用户要求）。但**不许凭印象猜
经纬度**（差 1° ≈ 100 km，宫位会错），所以数据来自 GeoNames 公开导出（CC BY 4.0），
由 `scripts/build_city_data.py` 生成——可复现、可核对、可署名。

## 三个职责

1. `lookup(name)`：按中文名 / 别名（简体繁体旧名）/ 英文名 / ascii 名查；查表前会把
   「北京市」「彭泽县」这类行政区后缀剥掉，所以 `彭泽` 与 `彭泽县` 都能命中。
2. `resolve(...)`：把「显式经纬度 / 城市 / 假定北京时间」合成一份可用的定位结果，并把
   **每一处假设都写成 note**（谁覆盖了谁、时差影响多大）。
3. `NeedInput`：查不到、又没给经纬度时抛出，携带**给用户看的反问文案**——
   脚本没法自己问，就把该问的话原样交给 agent/调用者。
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from pathlib import Path

DATA_FILE = Path(__file__).with_name("city_data.tsv")

#: 北京时间 = UTC+8；标准经线 120°E（用于算「地方时差」）
BEIJING_TZ = "Asia/Shanghai"
BEIJING_MERIDIAN = 120.0


def normalize(name: str) -> str:
    """查表用的归一化：去空白/间隔号、剥行政区后缀、英文转小写。"""
    s = str(name or "").strip().replace(" ", "").replace("·", "").replace("　", "")
    for suf in ("特别行政区", "自治区", "自治州", "自治县", "地区",
                "市", "县", "区", "镇", "省", "盟"):
        if s.endswith(suf) and len(s) > len(suf):
            s = s[: -len(suf)]
            break
    return s.lower()


@dataclass(frozen=True)
class City:
    zh: str
    en: str
    lat: float
    lng: float
    tz: str
    cc: str
    fcode: str
    pop: int
    aliases: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        return f"{self.zh or self.en}（{self.en}，{self.tz}）"


@dataclass
class Resolution:
    """定位结果：经纬度 + 时区 + **每一处假设的说明**。"""
    lat: float | None
    lng: float | None
    tz: str | None
    source: str                      # explicit / city_table / mixed / assumed_beijing
    city: City | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.lat is not None and self.lng is not None and bool(self.tz)


class NeedInput(Exception):
    """信息不足：把「该反问用户什么」原样带出来（调用者负责问）。"""


_CACHE: dict[str, City] | None = None
_CITIES: list[City] = []


def _load() -> dict[str, City]:
    global _CACHE, _CITIES
    if _CACHE is not None:
        return _CACHE
    index: dict[str, City] = {}
    cities: list[City] = []
    for ln in DATA_FILE.read_text(encoding="utf-8").splitlines():
        if not ln or ln.startswith("#"):
            continue
        f = ln.split("\t")
        if len(f) < 9:
            continue
        c = City(zh=f[0], en=f[1], lat=float(f[2]), lng=float(f[3]), tz=f[4],
                 cc=f[5], fcode=f[6], pop=int(f[7]),
                 aliases=tuple(x for x in f[8].split("|") if x))
        cities.append(c)
        for key in {c.zh, c.en, *c.aliases}:
            k = normalize(key)
            if k and k not in index:      # 先到先得：表已按中文名排序，稳定
                index[k] = c
    _CACHE, _CITIES = index, cities
    return index


def lookup(name: str) -> City | None:
    """按名字查城市（中文/别名/英文；自动剥行政区后缀）。查不到返回 None。"""
    if not name:
        return None
    return _load().get(normalize(name))


def suggest(name: str, n: int = 3) -> list[City]:
    """查不到时给相近候选（模糊匹配中文名与英文名）。"""
    index = _load()
    keys = difflib.get_close_matches(normalize(name), list(index), n=n, cutoff=0.5)
    out: list[City] = []
    for k in keys:
        c = index[k]
        if c not in out:
            out.append(c)
    return out


def _lmt_note(lng: float, tz: str, when: str | None = None) -> str:
    """算「地方时 vs 区时」的差——这就是用户要的「时差影响」提醒。

    v1.6.0（P1-9）：偏移必须取**出生时刻**的，不能用「今天」的。
    v1.5.0 用 `datetime.now(ZoneInfo(tz)).utcoffset()`，实测伦敦报「标准经线 15°、慢 61 分钟」
    （正确应约 0.5 分钟——夏令时把偏移推到了 +1），纽约报 −60°（用了 EDT）；
    这个数字会进 `chart-data.json` 与附论，用户可能照它去「校正」出生时刻，
    而且**同一张盘的产物会随季节变化**，破坏可复现性。
    """
    try:
        from zoneinfo import ZoneInfo
        from datetime import datetime
        base = datetime.fromisoformat(when) if when else None
        if base is not None and base.tzinfo is None:
            base = base.replace(tzinfo=ZoneInfo(tz))
        off = base.utcoffset() if base is not None else datetime.now(ZoneInfo(tz)).utcoffset()
        hours = off.total_seconds() / 3600 if off else 0.0
    except Exception:                     # noqa: BLE001 — 时区库异常不该挡住排盘
        hours = 8.0 if tz == BEIJING_TZ else 0.0
    meridian = 15.0 * hours
    diff_deg = lng - meridian
    diff_min = diff_deg * 4.0
    src = "按出生时刻的 UTC 偏移算" if when else "⚠ 未拿到出生时刻，按今天算（会随季节变）"
    return (f"出生地经度 {lng:.4f}° 与该时区标准经线 {meridian:.0f}° 相差 {diff_deg:+.2f}°，"
            f"地方时比区时{'快' if diff_min > 0 else '慢'}约 {abs(diff_min):.0f} 分钟"
            f"（{src}；不影响行星黄经，但四轴/宫位与「当地时辰」类判断要按此留心）")


def need_input_message(city: str | None, suggestions: list[City] | None = None) -> str:
    """查不到城市时**给用户看**的反问文案（脚本把该问的话原样交出去）。"""
    head = f"没能确定出生地「{city}」的经纬度/时区。" if city else "缺少出生地信息。"
    lines = [head, "",
             "请向用户确认其一：",
             "  ① **出生地的经纬度**（最准；精确到 0.01° 就够，县城可用所属地级市近似）；或",
             "  ② **是否按北京时间（UTC+8）处理**——若出生地不在东八区（或在中国但靠西，"
             "如新疆/西藏），四轴与宫位会整体偏移、月亮位置也会有偏差；",
             "     确认后加 `--assume-beijing-time`，报告与 `_provenance.json` 会留下"
             "「时区为假设」的痕迹并给出经度差。"]
    if suggestions:
        lines += ["", "表里相近的地名（可直接用）："]
        lines += [f"  - {c.label}  纬度 {c.lat} 经度 {c.lng}" for c in suggestions]
    lines += ["", "> 也可以用 `--lat/--lng/--tz` 直接给值（三者齐备时不再查表）。"]
    return "\n".join(lines)


def resolve(*, city: str | None = None, lat: float | None = None, lng: float | None = None,
            tz: str | None = None, assume_beijing: bool = False,
            when: str | None = None) -> Resolution:
    """合成定位结果。**显式参数优先于城市表**；每一处覆盖/假设都写进 notes。

    信息不足（没城市、也没经纬度与时区）→ 抛 `NeedInput`（带反问文案）。

    `when` = 出生当地时刻（ISO 字符串，如 `1990-01-20T12:07`）。只用于「地方时差」提示：
    v1.5.0 用**运行当天**的 UTC 偏移去讲出生当时的地方时，伦敦会错到 60 分钟级别，
    而且产物随季节变化（P1-9）。
    """
    notes: list[str] = []
    tz_explicit = tz is not None          # 只有**显式**给的 --tz 才能压过「假定北京时间」
    c = lookup(city) if city else None
    if city and c is None:
        raise NeedInput(need_input_message(city, suggest(city)))

    src = "explicit"
    if c is not None:
        if lat is None:
            lat = c.lat
        if lng is None:
            lng = c.lng
        if tz is None:
            tz = c.tz
        src = "city_table"
        if c.tz and tz and tz != c.tz:
            notes.append(f"⚠ 你给的时区 `{tz}` 与城市表里「{c.zh or c.en}」的 `{c.tz}` 不一致"
                         f"——已按**你给的** `{tz}` 计算；若出生地确实是 {c.zh or c.en}，"
                         f"很可能是时区写错了。")
        matched = next((x for x in (c.aliases + (c.zh,))
                        if normalize(x) == normalize(city)), c.zh)
        via = "" if matched == c.zh else f"（你输入「{city}」→ 表内命中「{matched}」）"
        notes.append(f"定位来自城市表：{c.zh or c.en} = {c.lat}°N, {c.lng}°E，{c.tz}{via}")

    if lat is not None and lng is not None:
        if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
            raise NeedInput(f"经纬度越界：lat={lat}, lng={lng}")

    if assume_beijing:
        if tz_explicit and tz != BEIJING_TZ:
            notes.append(f"你同时给了 `--tz {tz}` 与 `--assume-beijing-time`："
                         f"按**显式时区** `{tz}` 计算（假定北京时间被忽略）。")
        else:
            if c is not None and c.tz != BEIJING_TZ:
                notes.append(f"你确认按北京时间处理，但城市表里「{c.zh or c.en}」的时区是 "
                             f"`{c.tz}`——**已按你确认的北京时间（UTC+8）计算**；"
                             f"若出生地确实在当地，四轴与宫位会与按当地时区算出的结果不同。")
            tz = BEIJING_TZ
            src = "assumed_beijing"
            notes.append("⚠ **时区按北京时间（UTC+8，Asia/Shanghai）假定**："
                         "这是假设，不是出生地的实际时区。")

    if lat is None or lng is None or not tz:
        raise NeedInput(need_input_message(city))

    if lng is not None and tz:
        notes.append(_lmt_note(lng, tz, when))
    # v1.6.0（F-14）：**同名歧义要提示**。审计实测：输入「蕉城」→ 表内主名「蕉城」，
    # 坐标 24.6573N/116.1671E 却在广东蕉岭（福建宁德蕉城区约 26.66N/119.52E）——
    # 差 2° 纬度 ≈ 220 公里，宫位整体错。硬规则 3 说「按城市表近似要说明」，
    # 但主名与坐标分属两地时用户不会知道该复核。
    if c is not None and c.aliases:
        amb = [a for a in c.aliases
               if a and a != c.zh and not a.startswith(c.zh)]
        if amb:
            notes.append(f"⚠ **同名歧义提醒**：「{c.zh}」在 GeoNames 里还挂着这些别名/同名字段："
                         f"{'、'.join(amb)}。表内坐标取的是 {c.lat:.4f}N / {c.lng:.4f}E"
                         f"（{c.en}，{c.tz}）。若你说的其实是另一处同名地，"
                         f"请用 `--lat/--lng/--tz` 显式指定后再跑。")
    return Resolution(lat=lat, lng=lng, tz=tz, source=src, city=c, notes=notes)
