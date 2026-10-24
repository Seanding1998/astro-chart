"""逐字节基线**接线**（v1.6.0 · D6）。

## 为什么单独一个文件

审计实测：`tests/baseline.json` 里的 `size`/`sha256` **没有任何断言消费**——它只被
`test_house_of.py` 用来取**键名**。也就是说「逐字节基线」这块招牌只挂在
`test_layers.py:22-24` 一个文件上；`06-断语与解读.md` / `07-独立校验.md` /
`chart-data.json` / `report.html` / `附论` / `SVG` **零内容断言**——
而正是这些文件在 HEAD `02c25a0` 那次改动里悄悄变了（−3 字节）却一路显示通过就发布了。

本文件把哈希表接上：
  1. **逐文件哈希**：每次真跑一遍 chart（3 盘），与 `baseline.json` 的 `sha256` 逐项比；
  2. **覆盖面**：新跑出来的每个产物**都必须**出现在基线表里——否则新产品可以永远逃过基线；
  3. **内容断言**：对以前零断言的产物补上结构性/语义判据（报告 schema、口径、审查槽位）。

改 `lib/layers.py` 一句话就该让第 1 或第 3 条变红——这是本文件存在的意义。
"""
from __future__ import annotations

import hashlib
import json

import pytest

from conftest import CHART_CMDS, SKILL_ROOT, cached_run

BASE = SKILL_ROOT / "tests" / "baseline"
#: 天生不可逐字节复现的产物：`_provenance.json` 带墙钟时间。
#: （v1.5.0 还有 07/chart-data/report.html 三件，根因是临时目录路径泄漏 = F-04，
#:  已在 v1.6.0 用 `forecast.py: paths=(tmp_params,)` 修掉，故不再豁免。）
NONDETERMINISTIC = ("_provenance.json",)


def _sha(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _fresh_chart(name: str, outdir) -> None:
    r = cached_run("chart", ["scripts/chart.py"] + CHART_CMDS[name] +
                   ["--outdir", str(outdir)],
                   outdir, key_payload={"name": name, "kind": "chart", "v": "hash"})
    assert r.returncode == 0, r.stderr[-2000:]


@pytest.mark.parametrize("name", ["本人", "叶", "张"])
def test_chart_products_match_baseline_hashes(name, tmp_path, baseline):
    """三个基线盘的**每一个**产物都必须与 baseline.json 的 sha256 一致。"""
    out = tmp_path / name
    _fresh_chart(name, out)
    want = baseline["charts"][name]["files"]
    missing = [f for f in want if not (out / f).is_file()]
    assert not missing, f"基线登记了但没产出: {missing}"
    bad = []
    for f, info in want.items():
        got = _sha(out / f)
        if got != info["sha256"]:
            bad.append(f"{f}: {info['sha256'][:12]}… → {got[:12]}…"
                       f"（{info['size']}B → {(out / f).stat().st_size}B）")
    assert not bad, "逐字节基线不符：\n  " + "\n  ".join(bad)


@pytest.mark.parametrize("name", ["本人", "叶", "张"])
def test_every_fresh_product_is_covered_by_the_baseline(name, tmp_path, baseline):
    """**覆盖面断言**：新产出的任何文件都必须在基线表里，防止「新产物永远不受基线保护」。"""
    out = tmp_path / name
    _fresh_chart(name, out)
    want = set(baseline["charts"][name]["files"])
    # 缓存标记（`.complete` / `_run.json`）是 `cached_run` 写进来的**装置**，不是产物
    got = {p.name for p in out.iterdir()
           if p.is_file() and not p.name.startswith(".") and p.name != "_run.json"}
    uncovered = sorted(got - want - set(NONDETERMINISTIC))
    assert not uncovered, (f"这些产物不在基线里（要么登记进 baseline.json，"
                           f"要么说明它天生不可复现）: {uncovered}")


# ─────────────────── 以前**零内容断言**的产物：补结构性判据 ───────────────────

@pytest.fixture(scope="module")
def chart_out(tmp_path_factory):
    out = tmp_path_factory.mktemp("baseline_chart")
    for name in ("本人",):
        _fresh_chart(name, out / name)
    return out / "本人"


def test_report_data_schema_and_caliber(chart_out):
    """`报告数据.json`：schema 五域齐全 + 口径串与产物一致（A2/A4 的运行时镜像）。"""
    from lib.report_render import REPORT_SCHEMA, load_report, validate

    # v1.8.5：`报告数据.json` 只存 `md_digest`（正文以磁盘 md 为源）→ 用 `load_report`
    # 读回（它会把分步 md 从磁盘补进 `md_full`，旧产物里本来就有 `md_full` 也兼容）。
    rd = load_report(chart_out)
    assert rd is not None, "报告数据.json 读不出来"
    assert rd["schema"] == REPORT_SCHEMA
    for dom in ("meta", "natal", "transit", "steps", "md_digest"):
        assert dom in rd, dom
    # 本命盘：附论不许把合盘 8°/6° 当**本命口径**（F-05）。
    # 判据与 `report_render._validate_caliber` 同源：`本命…8°` 的式子才算声明。
    import re
    note = rd["meta"]["declared"].get("orb_note") or ""
    assert "引擎默认" in note, note
    assert not re.search(r"本命[^|]{0,60}?8\s*°", note), note
    res = validate(rd, html=None, strict_look=False, stage="draft")
    assert res["errors"] == [], res["errors"]


def test_report_html_meets_look_criteria(chart_out):
    """`report.html`：观感判据（G5 机器侧）+ 目录锚点 + 自包含。"""
    from lib.report_render import MIN_CSS_BYTES, MIN_SELECTORS, selector_stats

    h = (chart_out / "report.html").read_text(encoding="utf-8")
    st = selector_stats(h)
    assert st["selectors"] >= MIN_SELECTORS, st
    assert st["css_bytes"] >= MIN_CSS_BYTES, st
    assert h.count('href="#') >= 8, "顶部目录锚点太少"
    # 自包含 = 没有**会发起请求**的外部引用。v1.7.0 起报告首页内嵌星盘图，SVG 的命名空间
    # 声明（`xmlns='http://www.w3.org/2000/svg'`、`xmlns:xlink=…`）必然出现——它不是资源请求，
    # 不能当外链。这里改成只查真正的外链写法。
    import re as _re
    ext = _re.findall(r'(?:src|href|data)\s*=\s*["\']https?://[^"\']+', h)
    ext += _re.findall(r'url\(\s*["\']?https?://', h)
    ext += _re.findall(r'@import\s+(?:url\()?["\']?https?://', h)
    assert ext == [], f"必须自包含（无外部依赖）: {ext[:3]}"
    assert "<svg" in h, "报告首页必须有星盘图（v1.7.0）"
    assert h.index("<svg") < h.index('id="sec-natal"'), "星盘图必须在「盘面（本命）」之前"


def test_step_06_and_07_content_invariants(chart_out):
    """`06` / `07` 的内容不变量：断语要素、审查落盘槽位、不出现已删协议。"""
    s06 = (chart_out / "06-断语与解读.md").read_text(encoding="utf-8")
    for mark in ("**断语**", "P1 取用神", "P2 盘面事实", "P5 依据与规则分支"):
        assert mark in s06, f"06 缺断语要素 {mark}"
    # 06 的自述只能有一种口径（F-22）——v1.8.1 起口径改成「底稿脚本生成、解读按流程补齐」
    assert "本节**底稿由脚本生成**" in s06
    assert "本节由 `agent` 生成" not in s06, "06 的自述口径又出现了第二种说法"
    assert "本节**正文由 `脚本` 生成**" not in s06, "06 还留着 v1.8.0 之前那句自述"
    # v1.27-N6：执行者内部指令不得进入交付正文
    for bad in ("## agent 复核项", "防假读门禁", "供人话层解读用", "两套技法同指"):
        assert bad not in s06, f"06 仍有执行者内部指令残留：{bad}"
    # F-21：无接触机制的措辞必须点名星对
    assert "两象征星之间无相位" not in s06
    assert "本题内部各主星之间的相位" in s06

    s07 = (chart_out / "07-独立校验.md").read_text(encoding="utf-8")
    assert "## 独立审查结论" in s07, "07 缺终审落盘槽位（B2）"
    assert "- verdict:" in s07
    assert "- reviewer:" in s07, "07 模板缺 reviewer 字段"
    assert "confirmation" in s07, "07 模板缺 prediction/confirmation 说明"


def test_appendix_caliber_is_kind_aware(chart_out):
    """附论口径表：本命标「引擎默认」，不许出现「本命…8°」（C7/F-05）。"""
    ap = (chart_out / "附论-精度与不确定性.md").read_text(encoding="utf-8")
    assert "引擎默认" in ap
    assert "本命" in ap and "合盘才用 8°/6°" in ap
    assert "不适用于本报告" in ap
    import re
    assert not re.search(r"本命[^\n]{0,60}?8\s*°", ap), "附论又把 8° 写成本命口径"


def test_default_products_have_modern_folder_only(chart_out):
    """v1.22.0：默认（modern）产物只带 `现代盘/`，不带 `古典盘/`，且已登记进 `00-目录.md`。

    为什么不走逐字节基线：子目录各含一张 SVG（160 KB 上下），进 fixture 会把
    fixture 撑大一个量级（`tests/_capture_baseline.py::prune_twin_dirs` 会在录完顶层哈希后
    清掉它们）。所以这里用**结构判据**看守：目录在、内容非空、目录登记里有这一行。
    """
    toc = (chart_out / "00-目录.md").read_text(encoding="utf-8")
    d = chart_out / "现代盘"
    assert d.is_dir(), "默认流派（modern）应给 现代盘/"
    files = [p for p in d.iterdir() if p.is_file()]
    assert files, "现代盘/ 是空的"
    assert (d / "现代盘-导读.md").is_file(), "现代盘/ 缺导读"
    assert "`现代盘/`" in toc, "00-目录.md 没有登记 现代盘/"
    assert not (chart_out / "古典盘").exists(), \
        "默认 modern 不该产出 古典盘/（要它请显式 --tradition dual/classical）"
    svg = list(d.glob("*.svg"))
    assert svg, "现代盘/ 里没有星盘图（画图失败时会这样）"


def test_dual_products_have_both_folders(tmp_path):
    """显式 `--tradition dual` 时两张盘的材料都要在，且古典盘带整宫相位表。"""
    from conftest import run
    out = tmp_path / "dual"
    r = run(["scripts/chart.py"] + CHART_CMDS["本人"]
            + ["--tradition", "dual", "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    toc = (out / "00-目录.md").read_text(encoding="utf-8")
    for name in ("现代盘", "古典盘"):
        d = out / name
        assert d.is_dir(), f"dual 下缺少 {name}/"
        assert (d / f"{name}-导读.md").is_file(), f"{name}/ 缺导读"
        assert f"`{name}/`" in toc, f"00-目录.md 没有登记 {name}/"
    assert (out / "古典盘" / "整宫相位表.md").is_file(), \
        "古典盘/ 缺整宫相位表（古典技法的相位口径就靠它核对）"


def test_toc_lines_match_disk(chart_out):
    """`00-目录.md` 登记的行数/生成者 == 实际（F-24，A8 的回写判据）。"""
    from lib.report_render import stale_steps

    toc = (chart_out / "00-目录.md").read_text(encoding="utf-8")
    data = json.loads((chart_out / "chart-data.json").read_text(encoding="utf-8"))
    for fname, info in data["files"].items():
        p = chart_out / fname
        assert p.is_file(), f"目录登记了不存在的文件: {fname}"
        assert info["lines"] == len(p.read_text(encoding="utf-8").splitlines()), fname
        assert f"| `{fname}` |" in toc
    rd = json.loads((chart_out / "报告数据.json").read_text(encoding="utf-8"))
    assert stale_steps(rd, chart_out) == [], "报告数据.json 与磁盘 md 不同步"
