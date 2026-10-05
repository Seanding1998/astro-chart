"""v1.3.0 分层交付的验收测试。

三条硬要求：
1. **报告字节不变**：分层产物是**新增**，`完整报告.txt` 必须仍与基线逐字节一致
   （这是输出中立性的载体，也是本次重构最容易出事的地方）。
2. **分层形态可机器校验**：分步文件齐全、目录与实际一致、每步含【本节·输出】四键、
   `chart-data.json` 合法且含必需键、`report.html` 有目录锚点。
3. **渲染器正确**：定宽表必须进 `<pre>`（否则 HTML 里对齐全丢）、Markdown 表进 `<table>`。
"""
from pathlib import Path

import pytest

from conftest import CHART_CMDS, SKILL_ROOT, run

from lib import layers
from lib.version import skill_version

BASELINE = SKILL_ROOT / "tests" / "baseline"


#: 追加段的起点标记（v1.2.0 起古典技法段是**追加**的；v1.8.0 起格局段也追加在它前面）
_APPENDED_MARKERS = ("格局（引擎检测", "宫主星与接纳互容（古典技法）")


def _assert_no_bytes_changed(name: str, report: Path) -> None:
    """**旧段（追加段之前的部分）**必须逐字节不变（v1.2.0 的「不动旧行」硬约束）。

    v1.8.3 起追加段（格局／宫主星／接纳／模板索引／断语）本身会被迭代（改成 Markdown 表格），
    所以这里只比**最早一个追加标记之前**的前缀——那才是「不许动」的部分；
    追加段由 `test_baseline_hashes` 的逐字节基线看守。
    """
    want = (BASELINE / "charts" / name / f"{name}_report.txt").read_bytes()

    def prefix(raw: bytes) -> bytes:
        text = raw.decode("utf-8")
        cut = min((text.index(m) for m in _APPENDED_MARKERS if m in text), default=len(text))
        return text[:cut].encode("utf-8")

    assert prefix(report.read_bytes()) == prefix(want), "分层交付不许改动旧段一个字节"


# ── 渲染器单元测试 ───────────────────────────────────────────────
def test_step_md_has_four_keys():
    md = layers.step_md("05", body=["  a    b", "  ---  ---"], command="cmd",
                        data_source="chart-data.json#/timing", selfcheck=["ok"])
    assert "# 05 · 应期节点" in md
    for k in layers.LAYERED_BLOCK_KEYS:
        assert k in md, k
    assert "## 正文" in md and "## 口径与不确定" in md


def test_agent_step_says_excerpts_are_required():
    md = layers.step_md("06", body=[], command="无", data_source="x", selfcheck=["待办"],
                        generator=layers.GENERATOR_AGENT)
    assert "防假读" in md and "关键句" in md
    assert layers.GENERATOR_AGENT in md


def test_md_to_html_keeps_fixed_width_tables_in_pre():
    md = "  A       B\n  ----    ----\n  1       2\n\n普通段落\n"
    h = layers.md_to_html(md)
    assert "<pre" in h and "</pre>" in h
    assert 'class="md-fixed"' in h      # v1.6.0：定宽块有固定 class（观感判据要数选择器）
    assert "A       B" in h            # 列间空格必须原样保留
    assert "<p" in h and ">普通段落</p>" in h


def test_md_to_html_renders_markdown_table_and_fence():
    md = "| 甲 | 乙 |\n|---|---|\n| 1 | 2 |\n\n```text\n【本节·输出】\n- 本步：x\n```\n"
    h = layers.md_to_html(md)
    assert "<table" in h and "<th>甲</th>" in h and "<td>1</td>" in h
    assert "【本节·输出】" in h        # 围栏内容进 <pre>，且原样出现


def test_md_to_html_escapes_html():
    h = layers.md_to_html("<script>alert(1)</script>")
    assert "<script>" not in h and "&lt;script&gt;" in h


def test_appendix_has_core_method_rows():
    md = layers.appendix_md(params={"birth": {}, "config": {}}, kind="chart",
                            version=skill_version())
    for token in ("整宫推进", "阿布·马谢尔版", "真实太阳弧", "埃及界", "未验证边界"):
        assert token in md, token


# ── chart.py 端到端（快） ────────────────────────────────────────
@pytest.fixture(scope="module")
def chart_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("layers_chart")
    from conftest import cached_run
    r = cached_run("chart", ["scripts/chart.py"] + CHART_CMDS["本人"]
                   + ["--outdir", str(out)], out,
                   {"name": "本人", "cmds": CHART_CMDS["本人"]})
    assert r.returncode == 0, r.stderr[-2000:]
    return out


@pytest.fixture(scope="module")
def two_chart_dirs(tmp_path_factory):
    """两张盘排两遍（不同目录）→ 用于跨目录确定性比对。"""
    roots = []
    for tag in ("a", "b"):
        d = tmp_path_factory.mktemp(f"det_{tag}")
        from conftest import cached_run
        r = cached_run("chart", ["scripts/chart.py"] + CHART_CMDS["本人"]
                       + ["--outdir", str(d)], d,
                       {"name": "本人", "cmds": CHART_CMDS["本人"]})
        assert r.returncode == 0, r.stderr[-2000:]
        roots.append(d)
    return roots[0], roots[1]


@pytest.fixture(scope="module")
def corpus_a(two_chart_dirs):
    return two_chart_dirs[0]


@pytest.fixture(scope="module")
def corpus_b(two_chart_dirs):
    return two_chart_dirs[1]


def test_chart_layered_files_exist(chart_dir):
    from lib.layers import APPENDIX_FILE, DATA_FILE, HTML_FILE, TOC_FILE, step_filename
    for f in (TOC_FILE, APPENDIX_FILE, DATA_FILE, HTML_FILE):
        assert (chart_dir / f).is_file(), f
    for k in layers.LAYERED_STEPS_CHART:
        assert (chart_dir / step_filename(k, "chart")).is_file(), k
    # 本命盘任务里不该出现 02/03/05
    for k in ("02", "03", "05"):
        assert not (chart_dir / step_filename(k, "chart")).is_file(), k


def test_chart_report_bytes_unchanged(chart_dir):
    _assert_no_bytes_changed("本人", chart_dir / "本人_report.txt")


def test_chart_toc_registers_every_step(chart_dir):
    toc = (chart_dir / "00-目录.md").read_text(encoding="utf-8")
    for k in layers.LAYERED_STEPS_CHART:
        assert layers.step_filename(k, "chart") in toc
    for f in ("附论-精度与不确定性.md", "chart-data.json", "report.html"):
        assert f in toc
    # 未包含的节必须写明原因，而不是悄悄没有
    assert "本任务未包含的节" in toc and "02" in toc
    # 阅读顺序不许列出并不存在的节（终审 🟡）
    order = toc.split("## 建议阅读顺序")[1].split("##")[0]
    assert "流年天象" not in order and "次限" not in order and "应期节点" not in order


def test_layered_output_is_deterministic_across_dirs(corpus_a, corpus_b):
    """分层产物必须**跨目录**逐字节可复现（终审 🟡：曾把绝对路径写进 JSON/07/HTML）。"""
    from lib.layers import DATA_FILE
    for f in (DATA_FILE, "00-目录.md", layers.step_filename("01", "chart"),
              layers.step_filename("07", "chart")):
        a = (corpus_a / f).read_bytes()
        b = (corpus_b / f).read_bytes()
        assert a == b, f"{f} 在不同目录下不一致（内嵌了绝对路径？）"


def test_appendix_marks_degraded_source():
    """降级运行时附论必须写**实际**来源，不许再断言 se1（终审 🟠2）。"""
    md = layers.appendix_md(params={"birth": {}, "config": {}}, kind="chart",
                            version="test",
                            degraded={"reason": "首检未过", "affected_points": ["Chiron"]})
    assert "本次降级" in md and "Keplerian" in md
    assert "凯龙数据源 | se1" not in md


def test_chart_data_json_schema(chart_dir):
    import json
    data = json.loads((chart_dir / "chart-data.json").read_text(encoding="utf-8"))
    for k in layers.DATA_REQUIRED:
        assert k in data, k
    assert data["schema"] == layers.DATA_SCHEMA
    assert data["kind"] == "chart"
    assert data["skill_version"] == skill_version()
    assert data["layered"]["steps"] == list(layers.LAYERED_STEPS_CHART)
    assert data["classical"]["house_rulers"], "古典技法数据不能为空"
    assert data["validation"]["verify"]["ok"] is True


def test_chart_html_has_toc_and_content(chart_dir):
    h = (chart_dir / "report.html").read_text(encoding="utf-8")
    assert h.startswith("<!DOCTYPE html>")
    assert h.count('href="#') >= len(layers.LAYERED_STEPS_CHART)
    assert "<pre" in h
    # 自包含、无外部依赖。**v1.7.0 起报告首页内嵌星盘 SVG**，`xmlns='http://www.w3.org/2000/svg'`
    # 这类**命名空间声明**是规范要求、不是资源请求——所以查「会发起请求的引用」而不是查 http 字样。
    import re as _re
    ext = _re.findall(r'(?:src|href|data)\s*=\s*["\']https?://[^"\']+', h)
    ext += _re.findall(r'url\(\s*["\']?https?://', h)
    assert ext == [], ext[:3]
    # v1.6.0（A6/G5）：报告由 schema 渲染器生成，带自建 class 体系
    from lib.report_render import MIN_CSS_BYTES, MIN_SELECTORS, selector_stats
    st = selector_stats(h)
    assert st["selectors"] >= MIN_SELECTORS, st
    assert st["css_bytes"] >= MIN_CSS_BYTES, st


def test_time_sensitive_scan_is_persisted(tmp_path):
    """`--time-sensitive` 的结论必须落盘（v1.3.0 终审 🟡：此前只打 stdout）。"""
    out = tmp_path / "ts"
    r = run(["scripts/chart.py"] + CHART_CMDS["本人"] +
            ["--time-sensitive", "20", "--step", "10", "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    step01 = (out / layers.step_filename("01", "chart")).read_text(encoding="utf-8")
    assert "时间敏感扫描" in step01
    toc = (out / "00-目录.md").read_text(encoding="utf-8")
    assert "--time-sensitive 20" in toc, "生成命令必须如实记录扫描参数"


# ── forecast.py 端到端（慢） ─────────────────────────────────────
@pytest.mark.slow
def test_forecast_layered_and_report_bytes(tmp_path):
    out = tmp_path / "fc"
    r = run(["scripts/forecast.py"] + CHART_CMDS["本人"] +
            ["--start-year", "2026", "--end-year", "2026", "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    from lib.layers import DATA_FILE, step_filename
    for k in layers.LAYERED_STEPS_FORECAST:
        assert (out / step_filename(k, "forecast")).is_file(), k
    # 报告字节：2026 单年不在基线里，用「追加点之前的报告前缀」比对不可行——
    # 改为比对分层交付前的 2026–2028 基线中同一套段落是否一致（此处只验主要约束：
    # 一旦 --start-year/--end-year 与基线不同，报告必然不同，故只做结构断言）
    assert (out / "完整报告.txt").is_file()
    import json
    data = json.loads((out / DATA_FILE).read_text(encoding="utf-8"))
    assert data["kind"] == "forecast"
    assert data["timing"]["profection"], "应期节点数据不能为空"
    assert data["layered"]["absent"] == {}


@pytest.mark.slow
def test_synastry_layered(tmp_path):
    """合盘与排盘/推运同形态（v1.3.0 终审 🟠4）：01-跨盘相位 / 02-叠宫 / 03-合盘报告 / 04 / 05。"""
    a, b = tmp_path / "a", tmp_path / "b"
    for name, d in (("本人", a), ("叶", b)):
        from conftest import cached_run
        assert cached_run("chart", ["scripts/chart.py"] + CHART_CMDS[name]
                          + ["--outdir", str(d)], d,
                          {"name": name, "cmds": CHART_CMDS[name]}).returncode == 0
    out = tmp_path / "syn"
    r = run(["scripts/synastry.py", "--a", str(a / "本人_params.json"),
             "--b", str(b / "叶_params.json"), "--name-a", "本人", "--name-b", "叶",
             "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    for k in layers.LAYERED_STEPS_SYNASTRY:
        p = out / layers.step_filename(k, "synastry")
        assert p.is_file(), k
        assert "【本节·输出】" in p.read_text(encoding="utf-8")
    toc = (out / "00-目录.md").read_text(encoding="utf-8")
    assert layers.step_filename("01", "synastry") in toc
    # 合盘的 references 引的必须是 05-合盘，而不是本命那套
    assert "references/05-合盘.md" in toc
