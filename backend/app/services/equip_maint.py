"""设备维护领域服务：管理蜂场加工设备的保养维护记录，关联蜂场。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class EquipMaintService(BaseModuleService):
    MODULE = "equip_maint"
    ENTITY = "维护记录"
    OPERATION_TERM = "登记维护"
    LIST_FIELDS = ["设备名称", "保养项目", "保养周期", "执行日期", "关联蜂场", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["设备名称", "保养项目", "保养周期", "关联蜂场"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记维护": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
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
        if action == "登记维护":
            apiary_id = entry.get("关联蜂场")
            if apiary_id is not None:
                try:
                    aid = int(apiary_id)
                except (ValueError, TypeError):
                    return False, f"关联蜂场 ID 无效：{apiary_id}"
                if not store.exists_confirmed("apiary_site", aid):
                    return False, f"关联蜂场 {aid} 未确认，请先确认蜂场后再登记设备维护"
        return True, ""