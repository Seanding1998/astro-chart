#!/usr/bin/env python3
"""
一次性环境安装：在 skill 目录下建 venv 并装依赖。

运行: python scripts/setup.py          # 自动选源
      python scripts/setup.py --mirror # 强制走清华镜像（国内网络推荐）

装好后所有脚本都用 <skill>/venv 里的解释器跑，见 SKILL.md。
可重复运行：已装好的依赖会跳过，失败中断的会接着装。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import venv
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = SKILL_ROOT / "venv"
REQ_FILE = SKILL_ROOT / "requirements.txt"
PY = VENV_DIR / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")

# 可选依赖：装不上不影响核心功能
OPTIONAL = {"pyswisseph": "交叉校验星历用",
            "pillow": "把 SVG 星盘图转成 PNG 预览用"}

MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"

SMOKE = (
    "from kerykeion import AstrologicalSubjectFactory;"
    "s=AstrologicalSubjectFactory.from_birth_data('T',1998,1,29,12,7,"
    "lng=113.6254,lat=34.7466,tz_str='Asia/Shanghai',online=False);"
    "assert s.sun.sign=='Aqu', s.sun.sign;"
    "print('  冒烟通过 — 太阳', s.sun.sign, round(s.sun.position,2))"
)


def run(cmd: list[str]) -> bool:
    print("  $", " ".join(cmd))
    return subprocess.run(cmd).returncode == 0


def installed(pkg: str) -> bool:
    if not PY.exists():
        return False
    mod = pkg.replace("-", "_")
    return subprocess.run(
        [str(PY), "-c", f"import {mod}"],
        capture_output=True,
    ).returncode == 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mirror", action="store_true",
                    help="强制使用清华 PyPI 镜像")
    args = ap.parse_args()

    # 已经装好就直接结束，不用重建
    if installed("kerykeion"):
        print(f"依赖已就绪: {PY}")
        subprocess.run([str(PY), "-c", SMOKE])
        return

    if sys.version_info < (3, 12):
        sys.exit(f"需要 Python 3.12+（Kerykeion 要求），当前 {sys.version.split()[0]}")

    if not PY.exists():
        print(f"1/3 创建 venv → {VENV_DIR}")
        venv.create(VENV_DIR, with_pip=True)

    pip_base = [str(PY), "-m", "pip", "install", "--quiet"]
    MIRROR_ARGS = ["-i", MIRROR, "--trusted-host", "pypi.tuna.tsinghua.edu.cn"]

    def pip_install(pkgs: list[str], use_mirror: bool) -> bool:
        return run(pip_base + pkgs + (MIRROR_ARGS if use_mirror else []))

    print("2/3 安装 Kerykeion")
    subprocess.run([str(PY), "-m", "pip", "install", "--quiet",
                    "--upgrade", "pip"])
    if not pip_install(["-r", str(REQ_FILE)], args.mirror):
        if args.mirror:
            sys.exit("安装失败。手工排查见 references/troubleshooting.md")
        print("\n直连失败，改用清华镜像重试...")
        if not pip_install(["-r", str(REQ_FILE)], True):
            sys.exit("安装失败。手工排查见 references/troubleshooting.md")

    print("3/3 安装可选依赖（失败不影响核心功能）")
    for pkg, why in OPTIONAL.items():
        if installed(pkg):
            print(f"  {pkg} 已装")
            continue
        if pip_install([pkg], args.mirror):
            print(f"  {pkg} 装好（{why}）")
        else:
            print(f"  ! {pkg} 装不上，跳过（只是少了{why}）")

    print("\n验证安装:")
    if not run([str(PY), "-c", SMOKE]):
        sys.exit("冒烟测试失败——装是装上了但算不出正确结果，见 troubleshooting.md")

    print(f"\n装好了。解释器: {PY}")
    print("注意: Kerykeion 是 AGPL-3.0，本 skill 同样以 AGPL-3.0 发布（见 LICENSE）。")


if __name__ == "__main__":
    main()
