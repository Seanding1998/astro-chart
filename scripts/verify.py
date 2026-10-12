#!/usr/bin/env python3
"""五项自检：宫位一致性 / 四柱 / 时区夏令时 / 两引擎偏差 / 降级标记。

用法:
  python scripts/verify.py 叶_params.json [更多...]
  python scripts/verify.py --all "<产物目录>"
  python scripts/verify.py --all "<产物目录>" --json

现行 `tests/baseline/` 已重录为 se1 产物，验它应当 **PASS**（凯龙 0.001′）。
「凯龙换 se1 之前」的对照样本在 `tests/frozen/v1.1.0_*_params.keplerian.json`；
拿它去验会因凯龙偏差约 −0.81′ 判 FAIL——那是**预期行为**，用来证明 0.5′ 阈值有鉴别力。
（v1.6.0 更正：v1.5.0 这段写「baseline fixture 会因凯龙判 FAIL」，与实测相反。）

退出码（见 lib/exitcodes.py）：0 全过；1 有项目 FAIL（数据问题）；3 参数/文件问题（INPUT）。

为什么会有这个脚本（B5 的立项理由）：前序会话误判过 skill 的宫位列有 bug ——
把本人 8 宫头 16.96° 误读成 7.58°（那是冥王星自己的度数），于是以为冥王星
（247.582°）该在 8 宫而 skill 标 7 宫，还写了「修正」脚本。其实
(247.582 − 229.466) = 18.116 < 27.494 → 7 宫，skill 是对的。这类「我是不是
看错了」的判断，应该交给工具一次算清。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from lib import ephemeris as em            # noqa: E402
em.install_default_backend()               # v1.9.0：与排盘入口同一后端，交叉校验才一致
from lib import selfcheck                  # noqa: E402


def collect(args) -> list[Path]:
    out: list[Path] = []
    for p in args.paths:
        p = Path(p)
        if p.is_dir():
            found = sorted(p.glob("*_params.json")) or \
                sorted(p.rglob("*_params.json"))
            out.extend(found)
        else:
            out.append(p)
    return out


def main() -> int:
    from lib import console, exitcodes
    console.utf8_console()
    ap = console.parser("astro-chart 五项自检")
    ap.add_argument("paths", nargs="*", help="params.json 文件或目录")
    ap.add_argument("--all", metavar="DIR",
                    help="目录下的全部 *_params.json")
    ap.add_argument("--json", action="store_true", help="机读输出")
    args = console.parse(ap)

    if args.all:
        args.paths.append(args.all)
    if not args.paths:
        ap.print_usage(sys.stderr)
        print("给至少一个 params.json，或用 --all <目录>", file=sys.stderr)
        return exitcodes.INPUT

    em.quiet()

    files = collect(args)
    if not files:
        print("没有找到 *_params.json", file=sys.stderr)
        # v1.8.6（子代理实跑 A2/B2）：报错要指路——forecast 产物本来就不产 `_params.json`
        print("  若这是 forecast 产物目录：它不产 `_params.json`（自检在临时文件上做）。"
              "两条替代路径：① 看 `chart-data.json#/validation`；"
              "② 另跑一次 `chart.py --verify --outdir <子目录>` 取得 `_params.json` 再验。",
              file=sys.stderr)
        return exitcodes.INPUT
    missing = [str(f) for f in files if not f.exists()]
    if missing:
        print("文件不存在: " + ", ".join(missing), file=sys.stderr)
        # v1.8.6（回归子代理实测）：实际文件名带盘名前缀，照文档写裸 `_params.json` 会撞这里
        if any(Path(m).name == "_params.json" for m in missing):
            print("  提示：实际文件名是 `<盘名>_params.json`（如 `本人_params.json`）——"
                  "`chart.py --name X` 产出的是 `X_params.json`。", file=sys.stderr)
        return exitcodes.INPUT

    results = [selfcheck.verify_one(f) for f in files]

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for r in results:
            print(selfcheck.render(r))
        n_fail = sum(1 for r in results if not r["ok"])
        print(f"\n共 {len(results)} 张盘，{'全部 PASS' if not n_fail else f'{n_fail} 张 FAIL'}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
