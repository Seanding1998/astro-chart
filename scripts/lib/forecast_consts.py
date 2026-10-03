"""流年产物的列定义（唯一权威）。

放在 `lib/` 而不是 `forecast.py` 里，是为了让 `lib/product_check.py`（产物闸门）与
`check_release_consistency.py` 都能引用同一份定义，而不用去 import 一个 CLI 脚本。

**改这里必须同步**：`SKILL.md` 的「各产物的相位口径」表、`README.md` 的产出表、
`tests/test_aspect_regimes.py`；一致性检查脚本会核对。
"""
from __future__ import annotations

# 流年相位 CSV/JSON 的列。注意：**没有**本命宫位、逆行、入相/出相。
EVENT_COLUMNS = ["北京时间", "年", "月", "流年星", "相位", "本命点", "残余误差"]

# 精准成相的残余误差上限（度）
EXACT_ORB_LIMIT = 0.05
