"""监测井管理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

换井续接专项中新增「停采确认 → 已停采」动作：通用监测井管理页执行该动作时，
会把停采状态回灌给换井续接联台账，保证两个入口看到的旧井状态一致。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class MonitorWellService(BaseModuleService):
    MODULE = "monitor_well"
    ENTITY = "监测井档案"
    OPERATION_TERM = "建井登记"
    ACTION_HOLD = None
    LIST_FIELDS = ["井位编号", "关联地块", "井深", "成井日期", "洗井记录", "水位", "管理人", "备注说明"]
    REQUIRED_FIELDS = ["井位编号", "关联地块", "井深"]
    STATUS_ORDER = ["待建井", "已建井", "运行中", "已停采", "已废弃", "已封堵"]
    ACTION_RULES = {
        "建井登记": "已建井",
        "投入运行": "运行中",
        "停采确认": "已停采",
        "废弃登记": "已废弃",
        "封堵登记": "已封堵",
    }
    NEGATIVE_ACTIONS = []

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super()._run_action(entry_id, action)
        if entry is not None and action == "停采确认":
            # 回灌换井续接联台账（专项台账独立 SQLite，失败不影响通用动作结果）。
            try:
                from app.services.well_continuation import continuation

                continuation.sync_external_stop(
                    well_no=str(entry.get("井位编号", "")),
                    operator="监测井管理页面·停采确认",
                )
            except Exception:  # noqa: BLE001 - 跨台账同步为最佳努力
                pass
        return entry, message
