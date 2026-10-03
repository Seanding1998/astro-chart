"""退出码语义（⑧ 从 liuyao 移植的改进之一）：**一个码一个意思，且每个码配 agent 动作**。

上一版的真实问题（G 摘要里挖出来的）：同一个 `2` 有两种语义——
`preflight.py` 用 2 表示「环境没就绪」，`verify.py` 用 2 表示「参数/文件有问题」。
agent 见到 2 该去修环境还是改参数？答不出来。

现在定死：

| 码 | 名称 | 含义 | agent 该做什么 |
|---|---|---|---|
| 0 | OK | 成功 | 继续下一层 |
| 1 | FAIL | 算出来了，但数据/自检/一致性没过 | 别交付；按输出修数据或代码 |
| 2 | ENV | 环境没就绪（首检不过） | 先跑 `scripts/setup.py`；**别排盘** |
| 3 | INPUT | 调用参数或文件路径有问题 | 改参数重跑；**不要清理任务目录** |

注意 2 与 3 的分工：**环境**问题（缺依赖/缺星历）是 2，**自己调用错**（路径不存在、
日期格式错、缺必填参数）是 3。argparse 默认的用法错误码也是 2，所以入口脚本统一用
`console.parser()` 把用法错误收敛到 3。

`AGENT_ACTION` 与 `MEANING` 是 `SKILL.md`「非 0 退出码处置表」的**唯一来源**：
`scripts/check_release_consistency.py` 会逐码核对表里的 `N NAME` 标签与含义文字，
表与代码各说各话就红。（`AGENT_ACTION` 在表里允许精简表述，但标签与含义必须逐字一致。）
"""
from __future__ import annotations

__all__ = ["OK", "FAIL", "ENV", "INPUT", "NAME", "AGENT_ACTION", "describe", "table"]

OK = 0
FAIL = 1        # 数据/自检/一致性没过
ENV = 2         # 环境未就绪（preflight 闸门）
INPUT = 3       # 参数/文件问题（调用方自己错）

NAME = {OK: "OK", FAIL: "FAIL", ENV: "ENV", INPUT: "INPUT"}

AGENT_ACTION = {
    OK: "继续下一层",
    FAIL: "**不要交付**：按输出定位是数据问题还是代码问题，修完重跑；"
          "若是「有意的输出变化」，先按 SKILL.md 维护者矩阵重录基线并在 CHANGELOG 写明原因",
    ENV: "先跑 `scripts/setup.py` 把环境弄好，**不要带着坏环境排盘**；"
         "确实是缺星历的离线环境才用 `--allow-degraded`（会留痕）",
    INPUT: "改参数重跑（路径/日期格式/必填项，含漏给 --outdir）；"
           "产物目录由调用者显式指定，脚本不自己建文件夹",
}

MEANING = {
    OK: "成功",
    FAIL: "算出来了，但数据/自检/一致性没过",
    ENV: "环境没就绪（首检不过）",
    INPUT: "调用参数或文件路径有问题",
}


def describe(code: int) -> str:
    return f"{code} {NAME.get(code, '?')}：{MEANING.get(code, '未知')}"


def table() -> list[tuple[str, str, str]]:
    """给文档用：[(码, 含义, agent 动作)]，顺序固定。"""
    return [(f"{c} {NAME[c]}", MEANING[c], AGENT_ACTION[c])
            for c in (OK, FAIL, ENV, INPUT)]
