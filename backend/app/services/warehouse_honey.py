"""成品仓储领域服务：只有质量检测通过的灌装批次才能入库。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class WarehouseHoneyService(BaseModuleService):
    MODULE = "warehouse_honey"
    ENTITY = "仓储记录"
    OPERATION_TERM = "登记入库"
    LIST_FIELDS = ["入库温度", "入库湿度", "存放区域", "保质期限", "关联灌装批次", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["入库温度", "入库湿度", "存放区域", "关联灌装批次"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记入库": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        fill_id = values.get("关联灌装批次")
        if fill_id is not None:
            try:
                fid = int(fill_id)
            except (ValueError, TypeError):
                return False, f"关联灌装批次 ID 无效：{fill_id}"
            if not store.exists("filling_line", fid):
                return False, f"关联灌装批次 {fid} 不存在或已被撤回"
        return True, ""

    def validate_action(
        self, entry: dict[str, Any], action: str, values: dict[str, Any] | None = None
    ) -> tuple[bool, str]:
        if action == "登记入库":
            fill_id = entry.get("关联灌装批次")
            if fill_id is not None:
                try:
                    fid = int(fill_id)
                except (ValueError, TypeError):
                    return False, f"关联灌装批次 ID 无效：{fill_id}"
                if not store.exists_confirmed("filling_line", fid):
                    return False, f"关联灌装批次 {fid} 未确认，请先确认灌装批次后再入库"

                # 质量检测必须通过
                qc_records = store.find_by_field("quality_lab", "关联灌装批次", str(fid))
                if not qc_records:
                    return False, f"灌装批次 {fid} 尚未完成质量检测，请先签发检测报告"
                if not any(r.get("status") == "已确认" for r in qc_records):
                    return False, f"灌装批次 {fid} 的质量检测报告尚未通过，只有检测通过后才可以入库"
        return True, ""