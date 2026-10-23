"""v1.7.0：报告首页的星盘图（内嵌 SVG）。

判据五路：
  1. **位置**：`<svg` 在 `id="sec-natal"` 之前，导航首条是 `#sec-chart`；
  2. **同源**：`报告数据.json#/natal/chart.svg` 与 HTML 里那份一致；
  3. **自包含**：没有会发起请求的外部引用（`xmlns` 命名空间不算外链）；
  4. **失败模式分级**：「没图」= 警告（文字报告照样交付），「图坏了」= 错误（阻断）；
  5. **重发布语义**：`.svg` 文件被挪走后 `--republish-layers` 仍保留已内嵌的图（不重算、不丢图）。
"""
from __future__ import annotations

import json
import re

import pytest

from conftest import CHART_CMDS, cached_run, run


@pytest.fixture(scope="module")
def chart_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("v17chart")
    r = cached_run("chart", ["scripts/chart.py"] + CHART_CMDS["本人"] + ["--outdir", str(out)],
                   out, key_payload={"name": "本人", "kind": "chart", "v": "chartfig"})
    assert r.returncode == 0, r.stderr[-2000:]
    return out


def _html(d):
    return (d / "report.html").read_text(encoding="utf-8")


def _report(d):
    return json.loads((d / "报告数据.json").read_text(encoding="utf-8"))


def _rrd():
    from lib import report_render

    return report_render


def test_svg_is_inlined_in_the_front_section(chart_dir):
    h = _html(chart_dir)
    chart = _report(chart_dir)["natal"]["chart"]
    assert chart["file"].endswith(".svg"), chart
    assert chart["problems"] == [], chart["problems"]
    assert chart["bytes"] > 10_000, chart["bytes"]
    assert "<svg" in h, "报告首页没有星盘图"
    assert h.index("<svg") < h.index('id="sec-natal"'), "星盘图必须在「盘面（本命）」之前"
    assert h.index('href="#sec-chart"') < h.index('href="#sec-natal"'), "导航首条应是星盘图"
    # 内嵌的确实是同一份（不是另画一张）
    assert chart["svg"][:300] in h
    assert "chart-figure" in h and "chart-caption" in h


def test_report_html_stays_self_contained(chart_dir):
    """命名空间声明（xmlns=http://…）不是资源请求；真正的外链才不许出现。"""
    h = _html(chart_dir)
    ext = re.findall(r'(?:src|href|data)\s*=\s*["\']https?://[^"\']+', h)
    ext += re.findall(r'url\(\s*["\']?https?://', h)
    assert ext == [], ext[:3]
    assert "http://www.w3.org/2000/svg" in h, "内嵌的 SVG 应保留命名空间声明"


def test_svg_sanitizer_strips_dangerous_constructs(tmp_path):
    rrd = _rrd()
    (tmp_path / "x.svg").write_text(
        "<?xml version='1.0'?><!-- c -->\n"
        "<svg xmlns='http://www.w3.org/2000/svg' onload='steal()'><script>bad()</script>"
        "<circle r='1'/></svg>", encoding="utf-8")
    got = rrd.load_chart_svg(tmp_path)
    assert got["svg"].lstrip().startswith("<svg")
    assert "<script" not in got["svg"].lower()
    assert "onload" not in got["svg"]
    assert got["problems"] and "script" in got["problems"][0]
    assert "<?xml" not in got["svg"] and "<!--" not in got["svg"]


def test_not_svg_is_reported(tmp_path):
    rrd = _rrd()
    (tmp_path / "bad.svg").write_text("这不是图", encoding="utf-8")
    got = rrd.load_chart_svg(tmp_path)
    assert got["svg"]
    assert any("不是 <svg>" in p for p in got["problems"])


def test_missing_chart_is_a_warning_not_an_error(chart_dir):
    rrd = _rrd()
    rd = _report(chart_dir)
    rd["natal"]["chart"] = {"file": None, "bytes": 0, "svg": "", "problems": [], "note": ""}
    res = rrd.validate(rd, html=None, strict_look=False, stage="draft")
    assert res["errors"] == [], res["errors"]
    assert any("星盘图" in w for w in res["warnings"]), res["warnings"]


def test_broken_svg_is_an_error(chart_dir):
    rrd = _rrd()
    rd = _report(chart_dir)
    rd["natal"]["chart"]["svg"] = "not-an-svg"
    res = rrd.validate(rd, html=None, strict_look=False, stage="draft")
    assert any("不是 SVG" in e for e in res["errors"]), res["errors"]


def test_stale_html_without_the_chart_is_an_error(chart_dir):
    """JSON 里有图、HTML 里没有 = 陈旧副本（F-20 在图上的同类问题）。"""
    rrd = _rrd()
    rd = _report(chart_dir)
    res = rrd.validate(rd, html="<html><body>没有图</body></html>", strict_look=False, stage="draft")
    assert any("陈旧副本" in e for e in res["errors"]), res["errors"]


def test_republish_keeps_the_inlined_chart_without_the_svg_file(chart_dir, tmp_path):
    """`--republish-layers` 的语义是「只重渲染、不重算」——SVG 文件被挪走也不能把图弄丢。"""
    rrd = _rrd()
    old = _report(chart_dir)
    empty = tmp_path / "empty"
    empty.mkdir()
    got = rrd.load_chart_svg(empty, fallback_rd=old)
    assert got["svg"] == old["natal"]["chart"]["svg"]
    assert "沿用" in got["note"]
    # 端到端：真跑一次 republish（在副本上，别动缓存产物）
    import shutil

    d = tmp_path / "copy"
    shutil.copytree(chart_dir, d)
    (d / old["natal"]["chart"]["file"]).unlink()
    r = run(["scripts/generate_report.py", "--outdir", str(d), "--republish-layers"])
    assert r.returncode == 0, r.stdout[-2000:]
    assert "<svg" in _html(d), "重发布把星盘图弄丢了"
