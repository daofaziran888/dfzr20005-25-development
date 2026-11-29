"""浓缩工序领域服务：承接过滤后的蜂蜜进行真空浓缩，上游过滤记录必须已确认。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ConcentrateService(BaseModuleService):
    MODULE = "concentrate"
    ENTITY = "浓缩记录"
    OPERATION_TERM = "记录浓缩"
    LIST_FIELDS = ["真空度设定", "浓缩温度", "蒸发水量", "终含水量", "关联过滤记录", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["真空度设定", "浓缩温度", "蒸发水量", "关联过滤记录"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"记录浓缩": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        filter_id = values.get("关联过滤记录")
        if filter_id is not None:
            try:
                fid = int(filter_id)
            except (ValueError, TypeError):
                return False, f"关联过滤记录 ID 无效：{filter_id}"
            if not store.exists("filter_station", fid):
                return False, f"关联过滤记录 {fid} 不存在或已被撤回"
        return True, ""

    def validate_action(
        self, entry: dict[str, Any], action: str, values: dict[str, Any] | None = None
    ) -> tuple[bool, str]:
        if action == "记录浓缩":
            filter_id = entry.get("关联过滤记录")
            if filter_id is not None:
                try:
                    fid = int(filter_id)
                except (ValueError, TypeError):
                    return False, f"关联过滤记录 ID 无效：{filter_id}"
                if not store.exists_confirmed("filter_station", fid):
                    return False, f"关联过滤记录 {fid} 未确认，请先确认过滤记录后再浓缩"
        return True, ""