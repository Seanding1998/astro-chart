"""v1.8.6：`fill_plain_layer.py` 的回归测试（改写工具）。

子代理实跑时为了改 06 自己写了临时脚本、还在交付目录留了 `.bak`；这个工具把这件事变成一条命令：
写槽位 → 备份到 `_scratch/` → 回显判据 → 自动重渲染。
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
if str(SKILL / "scripts") not in sys.path:
    sys.path.insert(0, str(SKILL / "scripts"))

import fill_plain_layer as fpl                                          # noqa: E402
from lib import exitcodes                                               # noqa: E402


def _make_06(d: Path, *, filled: bool = False) -> Path:
    body = ("# 06 · 断语与解读\n\n"
            "## 解读（人话层：每题一卡，由 LLM 读底稿后改写）\n\n"
            "> 改写要求与术语对照见第一节。\n\n"
            "### 求财\n\n"
            + ("**人话解读**：钱这条线靠攒，**无成事机制**，得自己搭桥；"
               "具体决定请找持牌的专业人士；出生时间误差超过 ±15 分钟则本条整体撤回。\n\n"
               if filled else
               "**人话解读**：⛔ 待 LLM 改写（脚本只给底稿与要求，见下）\n\n")
            + "> 改写要求见本文件第一节。\n\n"
            "#### 底稿（脚本生成：判据、强度算式与锚点，供改写与复核）\n\n"
            "- （已触发〔ruler_harm〕）体质偏弱或与环境的摩擦大\n")
    p = d / "06-断语与解读.md"
    p.write_text(body, encoding="utf-8")
    return p


def test_list_shows_pending_then_filled(tmp_path, capsys):
    _make_06(tmp_path)
    assert fpl.main(["--outdir", str(tmp_path), "--list"]) == 0
    assert "仍待改写" in capsys.readouterr().out
    _make_06(tmp_path, filled=True)
    assert fpl.main(["--outdir", str(tmp_path), "--list"]) == 0
    assert "已改写" in capsys.readouterr().out


def test_fill_writes_slot_backs_up_and_keeps_draft(tmp_path):
    p = _make_06(tmp_path)
    src = tmp_path / "改写.md"
    src.write_text("钱这条线靠攒，没有成事机制，得自己搭桥；"
                   "具体决定请找持牌的专业人士；出生时间误差超 ±15 分钟则本条撤回。\n",
                   encoding="utf-8")
    rc = fpl.main(["--outdir", str(tmp_path), "--topic", "求财", "--from", str(src),
                   "--no-republish"])
    assert rc == 0
    text = p.read_text(encoding="utf-8")
    assert "⛔ 待 LLM 改写" not in text           # 槽位被填掉
    assert "没有成事机制" in text                 # 改写文本进去了
    assert "#### 底稿（脚本生成" in text          # 底稿一字未动
    assert "（已触发〔ruler_harm〕）" in text
    baks = list((tmp_path / "_scratch").glob("*.bak"))
    assert len(baks) == 1, "备份必须落在 _scratch/，不能污染交付目录"
    assert not list(tmp_path.glob("*.bak"))


def test_refuses_without_force_when_already_filled(tmp_path):
    _make_06(tmp_path, filled=True)
    src = tmp_path / "改写.md"
    src.write_text("又一次改写。\n", encoding="utf-8")
    assert fpl.main(["--outdir", str(tmp_path), "--topic", "求财", "--from", str(src),
                     "--no-republish"]) == exitcodes.INPUT
    assert fpl.main(["--outdir", str(tmp_path), "--topic", "求财", "--from", str(src),
                     "--no-republish", "--force"]) == 0


def test_rejects_unknown_topic(tmp_path):
    _make_06(tmp_path)
    src = tmp_path / "x.md"
    src.write_text("随便写点。\n", encoding="utf-8")
    assert fpl.main(["--outdir", str(tmp_path), "--topic", "不存在主题", "--from", str(src),
                     "--no-republish"]) == exitcodes.INPUT
