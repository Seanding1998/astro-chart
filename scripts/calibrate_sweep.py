#!/usr/bin/env python3
"""跑盘校准（v1.6.0 · D4/M-4）：抽 N 张随机盘，逐盘跑完整链路，把**打破的不变量**记账。

    venv/Scripts/python.exe scripts/calibrate_sweep.py                 # 默认 10 张
    venv/Scripts/python.exe scripts/calibrate_sweep.py --n 3 --seed 7  # 可复现的小样本
    venv/Scripts/python.exe scripts/calibrate_sweep.py --emit-md        # 顺带更新易错点清单

为什么要它：这个项目已经吃过甜头但**只做过一次**——`lib/timing.py:75` 留着
「（终审实测：10 张随机盘 4 张不一致，且年主星跟着错）」。同类扫描在
**宫位标签 / 高纬 / 星历边界 / 破格输入**上一直没做，于是问题只能靠人工撞。

它做三件事：
  1. 随机日期/时刻/城市/宫位制，逐盘跑 `chart.py` + `forecast.py`；
  2. 对每份产物跑 `product_check.py` 与 `generate_report.py --validate`，
     并把「本该成立却破了」的不变量记成一条 finding（**每条都带盘参数 + 文件:行 + 复现命令**）；
  3. 汇总写 `_calibration/report.json`（+ `--emit-md` 时写 `references/易错点清单.md`）。

严重度分级照吠陀口径：S0 会误导客户 / S1 事实错误或编造 / S2 重大遗漏 /
S3 漏显与误导 / S4 无害瑕疵。

退出码：0 = 扫描完成（**不等于没发现易错点**）；1 = 扫描本身失败（环境/参数）。
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

from lib.version import skill_version          # noqa: E402

PY = sys.executable
CITY_TSV = SCRIPTS / "lib" / "city_data.tsv"
OUT_DIR = SKILL_ROOT / "_calibration"
HOUSE_IDS = ["P", "K", "W", "A", "R", "C", "O", "B", "T", "M", "V", "H"]


def _cities(limit: int = 400) -> list[str]:
    """从城市表里取一批**城市名**（列：中文名 / 英文名 / 纬度 / 经度 / 时区 / …）。

    **只取名字，不取时区**——时区一律让 `lib/cities.py` 查表决定，
    这样扫的才是真实调用路径（v1.6.0 第一版这里取错了列，10 张盘全被 INPUT(3) 挡掉，
    扫描「0 findings」但实际什么都没跑）。
    """
    rows: list[str] = []
    if not CITY_TSV.is_file():
        return ["北京", "London"]
    for ln in CITY_TSV.read_text(encoding="utf-8").splitlines():
        if not ln or ln.startswith("#"):
            continue
        parts = ln.split("\t")
        if len(parts) < 5 or not parts[0].strip():
            continue
        rows.append(parts[0].strip())
        if len(rows) >= limit:
            break
    return rows or ["北京"]


def _run(argv: list[str], timeout: int = 1200) -> tuple[int, str]:
    p = subprocess.run(argv, cwd=SKILL_ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _finding(sev: str, code: str, params: dict, where: str, detail: str,
             repro: str) -> dict:
    return {"severity": sev, "code": code, "chart": params, "where": where,
            "detail": detail, "repro": repro}


def _check_products(d: Path, params: dict, findings: list[dict]) -> None:
    """对一份产物目录跑机器判据——**破了才记账**。"""
    tgt = f"--outdir {d}"

    rc, out = _run([PY, str(SCRIPTS / "product_check.py"), str(d)])
    if rc != 0:
        findings.append(_finding(
            "S1", "product_check_fail", params, "product_check.py",
            out.strip().splitlines()[-1] if out.strip() else f"exit={rc}",
            f"{PY} scripts/product_check.py {d}"))

    rc, out = _run([PY, str(SCRIPTS / "generate_report.py"), "--outdir", str(d), "--validate"])
    for ln in out.splitlines():
        if ln.startswith("❌"):
            findings.append(_finding(
                "S1", "report_validate_fail", params, "报告数据.json / 分步 md",
                ln[1:].strip(),
                f"{PY} scripts/generate_report.py --outdir {d} --validate"))

    # 不变量：目录登记的行数 == 磁盘实际行数（F-24）
    data_p = d / "chart-data.json"
    if data_p.is_file():
        data = json.loads(data_p.read_text(encoding="utf-8"))
        for name, info in (data.get("files") or {}).items():
            p = d / name
            if not p.is_file():
                findings.append(_finding("S1", "listed_file_missing", params,
                                         f"chart-data.json files[{name}]",
                                         "登记了不存在的文件", tgt))
                continue
            n = len(p.read_text(encoding="utf-8").splitlines())
            if info.get("lines") != n:
                findings.append(_finding(
                    "S3", "toc_lines_stale", params, f"chart-data.json files[{name}].lines",
                    f"登记 {info.get('lines')} 行，实际 {n} 行",
                    f"{PY} scripts/generate_report.py {tgt} --republish-layers"))

    # 不变量：07 必须有独立审查结论小节（B2 的落盘槽位）
    for p in sorted(d.glob("*独立校验.md")):
        t = p.read_text(encoding="utf-8")
        if "## 独立审查结论" not in t:
            findings.append(_finding("S3", "review_slot_missing", params,
                                     p.name, "缺 `## 独立审查结论` 小节",
                                     f"grep -n '独立审查结论' {p}"))

    # 不变量：05/06 里的应期年份不要互相打架（F-09）——只在两处都出现年份区间时比
    f05 = d / "05-应期节点.md"
    f06 = d / "06-断语与解读.md"
    if f05.is_file() and f06.is_file():
        y05 = set(x[:4] for x in __import__("re").findall(r"\d{4}-\d{2}-\d{2}", f05.read_text(encoding="utf-8")))
        y06 = set(x[:4] for x in __import__("re").findall(r"\d{4}-\d{2}-\d{2}", f06.read_text(encoding="utf-8")))
        if y05 and y06 and not (y05 & y06):
            findings.append(_finding("S2", "year_labels_disjoint", params, "05 vs 06",
                                     f"05 的日期年份 {sorted(y05)} 与 06 的 {sorted(y06)} 无交集",
                                     tgt))


def _one_chart(rng: random.Random, cities: list[str], i: int,
               root: Path, start_year: int, end_year: int,
               findings: list[dict]) -> dict:
    city = cities[rng.randrange(len(cities))]
    d0 = date(1900, 1, 2) + timedelta(days=rng.randrange(0, 365 * 240))
    hh, mm = rng.randrange(0, 24), rng.randrange(0, 60)
    hs = HOUSE_IDS[rng.randrange(len(HOUSE_IDS))]
    name = f"校准{i:02d}"
    params = {"name": name, "date": d0.isoformat(), "time": f"{hh:02d}:{mm:02d}",
              "city": city, "house_system": hs}
    cdir = root / name / "本命盘"
    fdir = root / name / "流年"
    base = [PY, str(SCRIPTS / "chart.py"), "--name", name, "--date", params["date"],
            "--time", params["time"], "--city", city,
            "--house-system", hs, "--outdir"]

    rc_c, _out_c = _run(base + [str(cdir)])
    params["chart_exit"] = rc_c
    if rc_c == 0:
        _check_products(cdir, params, findings)
    elif rc_c not in (1, 3):
        findings.append(_finding("S1", "chart_crash", params, "scripts/chart.py",
                                 f"退出码 {rc_c}（既不是 0/1/3）",
                                 " ".join(base) + f" {cdir}"))

    fcmd = [PY, str(SCRIPTS / "forecast.py"), "--name", name, "--date", params["date"],
            "--time", params["time"], "--city", city,
            "--house-system", hs, "--start-year", str(start_year),
            "--end-year", str(end_year), "--outdir", str(fdir)]
    rc_f, _out_f = _run(fcmd)
    params["forecast_exit"] = rc_f
    if rc_f == 0:
        _check_products(fdir, params, findings)
    elif rc_f not in (1, 3):
        findings.append(_finding("S1", "forecast_crash", params, "scripts/forecast.py",
                                 f"退出码 {rc_f}", " ".join(fcmd)))
    return params


def _emit_md(report: dict, path: Path) -> None:
    L = ["# 易错点清单（由 `scripts/calibrate_sweep.py` 跑盘生成）", "",
         f"> 生成时间：{report['generated_at']}；样本：{report['n']} 张随机盘"
         f"（seed={report['seed']}）；耗时 {report['seconds']}s。",
         "> **每条 = 盘参数 + 文件:行 + 复现命令**。第 6 层审查的「重点核查项」六类"
         "（见 `SKILL.md` §第 6 层）与本清单一一对应。", "",
         "## 汇总", "",
         f"- 扫描盘数：{report['n']}",
         f"- 打破的不变量：{len(report['findings'])} 条",
         f"- 按严重度：{report['by_severity']}", ""]
    if not report["findings"]:
        L += ["**本次扫描没有打破任何不变量。**（这不等于没有易错点——只说明当前这批"
              "随机盘没触发；清单里的历史条目仍按「重点核查项」查。）", ""]
    L += ["## 历史高频易错点（审核依据，来自既往实测与审计）", "",
          "| 等级 | 类别 | 查法 | 对应审查项 |",
          "|---|---|---|---|",
          "| S1 | 口径串与产物实际不符（本命被当成 8°/6°） | 附论口径表 vs `01` 相位表 vs `chart-data.json#/aspects` | ① |",
          "| S2 | 同一量在不同文件不同值（主星限年份、太阳弧条数） | `05` vs `06` vs `chart-data.json#/timing` 逐字比 | ② |",
          "| S1 | 引用的星对写错（「无相位」指哪两颗星） | P2 的「上升宫主 vs 主象征星」与「本题内部主星相位」两行 | ③ |",
          "| S2 | 声称可机器核对但文件里没有（forecast 无 `_params.json`） | 列目录确认 | ④ |",
          "| S2 | 未重筛的宽 orb（次限 3° 当解读集） | 按 ≤1°–1.5° 重筛后比条数 | ⑤ |",
          "| S2 | 模板与年龄/场景不符（70 岁给「跳槽转岗」） | 事件候选按年龄段分层 | ⑥ |",
          "| S1 | 非默认宫位制假 FAIL / 高纬静默换制 | `--house-system` 13 个 id 全跑，看每一份的 07 | ① |",
          "| S1 | 星历边界静默丢行星 | 1850-01-01 / 2150-01-01 必须 exit 3 且 0 文件 | ④ |",
          "| S3 | 目录登记的行数/生成者与实际不符 | `--republish-layers` 后重比 | ② |",
          ""]
    if report["findings"]:
        L += ["## 本次扫描的原始 finding", ""]
        for f in report["findings"]:
            L += [f"### {f['severity']} · {f['code']}", "",
                  f"- 盘参数：`{json.dumps(f['chart'], ensure_ascii=False)}`",
                  f"- 位置：`{f['where']}`",
                  f"- 现象：{f['detail']}",
                  f"- 复现：`{f['repro']}`", ""]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    from lib import console
    console.utf8_console()
    ap = console.parser("跑盘校准：N 张随机盘找易错点（D4/M-4）")
    ap.add_argument("--n", type=int, default=10, help="随机盘数（默认 10）")
    ap.add_argument("--seed", type=int, default=None, help="随机种子（复现同一批盘）")
    ap.add_argument("--start-year", type=int, default=None, help="流年起始年（默认今年）")
    ap.add_argument("--end-year", type=int, default=None, help="流年结束年（默认起始年 +1）")
    ap.add_argument("--emit-md", action="store_true",
                    help="顺带更新 references/易错点清单.md")
    ap.add_argument("--outdir", default=str(OUT_DIR), help="扫描产物落点（默认 _calibration/）")
    ap.add_argument("--json", action="store_true", help="机读输出汇总")
    args = console.parse(ap, argv)

    y0 = args.start_year or date.today().year
    y1 = args.end_year or (y0 + 1)
    seed = args.seed if args.seed is not None else random.randrange(10 ** 6)
    rng = random.Random(seed)
    root = Path(args.outdir) / f"sweep-{seed}"
    root.mkdir(parents=True, exist_ok=True)
    cities = _cities()

    findings: list[dict] = []
    charts: list[dict] = []
    t0 = time.time()
    for i in range(1, args.n + 1):
        print(f"[{i}/{args.n}] 抽盘…", flush=True)
        charts.append(_one_chart(rng, cities, i, root, y0, y1, findings))
    dt = round(time.time() - t0, 1)

    by_sev: dict[str, int] = {}
    for f in findings:
        by_sev[f["severity"]] = by_sev.get(f["severity"], 0) + 1
    report = {"schema": "astro-chart/calibration/1", "skill_version": skill_version(),
              "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "n": args.n, "seed": seed, "seconds": dt,
              "years": {"start": y0, "end": y1}, "outdir": str(root),
              "charts": charts, "findings": findings, "by_severity": by_sev}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.emit_md:
        _emit_md(report, SKILL_ROOT / "references" / "易错点清单.md")

    if args.json:
        print(json.dumps({k: v for k, v in report.items() if k != "charts"},
                         ensure_ascii=False, indent=2))
    print(f"\n扫描完成：{args.n} 张盘 / {dt}s；打破的不变量 {len(findings)} 条 {by_sev}")
    print(f"报告 → {OUT_DIR / 'report.json'}")
    if dt > 600:
        print("⚠ 超过 10 分钟的验收线：把 --n 调小或缩短 --end-year 区间。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
