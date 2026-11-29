"""花期监测领域服务：记录蜜源植物花期，为转场调度提供蜜源可用性依据。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class FloralPeriodService(BaseModuleService):
    MODULE = "floral_period"
    ENTITY = "花期记录"
    OPERATION_TERM = "记录花期"
    LIST_FIELDS = ["蜜源植物", "开花始日", "盛花日期", "流蜜强度", "关联蜂场", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["蜜源植物", "开花始日", "盛花日期", "关联蜂场"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"记录花期": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        apiary_id = values.get("关联蜂场")
        if apiary_id is not None:
            try:
                aid = int(apiary_id)
            except (ValueError, TypeError):
                return False, f"关联蜂场 ID 无效：{apiary_id}"
            if not store.exists("apiary_site", aid):
                return False, f"关联蜂场 {aid} 不存在或已被撤回"
        return True, ""

    def validate_action(
        self, entry: dict[str, Any], action: str, values: dict[str, Any] | None = None
    ) -> tuple[bool, str]:
        if action == "记录花期":
            apiary_id = entry.get("关联蜂场")
            if apiary_id is not None:
                try:
                    aid = int(apiary_id)
                except (ValueError, TypeError):
                    return False, f"关联蜂场 ID 无效：{apiary_id}"
                if not store.exists_confirmed("apiary_site", aid):
                    return False, f"关联蜂场 {aid} 未确认，请先确认蜂场"
        return True, ""