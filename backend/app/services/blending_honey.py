"""蜂蜜调配领域服务：承接浓缩后的蜂蜜进行风味调配，上游浓缩记录必须已确认。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class BlendingHoneyService(BaseModuleService):
    MODULE = "blending_honey"
    ENTITY = "调配批次"
    OPERATION_TERM = "确认调配"
    LIST_FIELDS = ["蜜源配比", "调配日期", "色泽评分", "风味描述", "关联浓缩记录", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["蜜源配比", "调配日期", "色泽评分", "关联浓缩记录"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认调配": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        conc_id = values.get("关联浓缩记录")
        if conc_id is not None:
            try:
                cid = int(conc_id)
            except (ValueError, TypeError):
                return False, f"关联浓缩记录 ID 无效：{conc_id}"
            if not store.exists("concentrate", cid):
                return False, f"关联浓缩记录 {cid} 不存在或已被撤回"
        return True, ""

    def validate_action(
        self, entry: dict[str, Any], action: str, values: dict[str, Any] | None = None
    ) -> tuple[bool, str]:
        if action == "确认调配":
            conc_id = entry.get("关联浓缩记录")
            if conc_id is not None:
                try:
                    cid = int(conc_id)
                except (ValueError, TypeError):
                    return False, f"关联浓缩记录 ID 无效：{conc_id}"
                if not store.exists_confirmed("concentrate", cid):
                    return False, f"关联浓缩记录 {cid} 未确认，请先确认浓缩记录后再调配"
        return True, ""