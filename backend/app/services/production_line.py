"""灌装机组领域服务：维护甲/乙等灌装线体的可用状态和当前在产瓶型。

余料改灌在推荐瓶型时必须落在一条「可用」的线体上，停机线体不参与候选组合。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ProductionLineService(BaseModuleService):
    MODULE = "production_line"
    ENTITY = "灌装机组"
    OPERATION_TERM = "启用产线"
    LIST_FIELDS = [
        "产线名称", "当前瓶型", "线体状态", "单班工时", "登记编号", "负责人",
        "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["产线名称", "线体状态"]
    STATUS_ORDER = ["可用", "停机", "已撤回"]
    ACTION_RULES = {"启用产线": "可用", "停用产线": "停机", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["停用产线", "撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        name = str(values.get("产线名称") or "").strip()
        if not name:
            return False, "产线名称不能为空"
        if any(
            str(row.get("产线名称", "")).strip() == name
            and row.get("status") != "已撤回"
            for row in store.rows(self.MODULE)
        ):
            return False, f"产线「{name}」已存在"
        return True, ""

    def initial_status(self, values: dict[str, Any]) -> str:
        return "可用" if str(values.get("线体状态") or "可用") != "停机" else "停机"

    def run_action(
        self, entry_id: int, action: str, values: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is not None and action in ("启用产线", "停用产线"):
            # 线体状态是独立字段，切换时同步，避免和 status 口径不一致。
            entry["线体状态"] = "可用" if action == "启用产线" else "停机"
        return super().run_action(entry_id, action, values)

    def available_lines(self) -> list[dict[str, Any]]:
        return [
            row for row in store.rows(self.MODULE)
            if row.get("status") == "可用"
        ]

    def line_status(self, line_name: str) -> str:
        for row in store.rows(self.MODULE):
            if str(row.get("产线名称", "")).strip() == str(line_name).strip():
                return str(row.get("status", ""))
        return ""
