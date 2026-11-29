"""转场调度领域服务：转场计划必须引用已确认的蜂场和蜂群，并检查目标花期记录确保蜜源可用。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class MigrationService(BaseModuleService):
    MODULE = "migration"
    ENTITY = "转场计划"
    OPERATION_TERM = "排定转场"
    LIST_FIELDS = ["出发蜂场", "目标蜜源", "转运日期", "运输车辆", "关联蜂场", "关联蜂群", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["出发蜂场", "目标蜜源", "转运日期", "关联蜂场", "关联蜂群"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"排定转场": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        apiary_id = values.get("关联蜂场")
        colony_id = values.get("关联蜂群")

        if apiary_id is not None:
            try:
                aid = int(apiary_id)
            except (ValueError, TypeError):
                return False, f"关联蜂场 ID 无效：{apiary_id}"
            if not store.exists("apiary_site", aid):
                return False, f"关联蜂场 {aid} 不存在或已被撤回"

        if colony_id is not None:
            try:
                cid = int(colony_id)
            except (ValueError, TypeError):
                return False, f"关联蜂群 ID 无效：{colony_id}"
            if not store.exists("colony", cid):
                return False, f"关联蜂群 {cid} 不存在或已被撤回"

            # 蜂群的关联蜂场必须与转场计划的关联蜂场一致
            colony_entry = store.find("colony", cid)
            if colony_entry and apiary_id is not None:
                colony_apiary = str(colony_entry.get("关联蜂场", ""))
                if colony_apiary != str(apiary_id):
                    return False, f"蜂群 {cid} 不属于蜂场 {apiary_id}（蜂群关联蜂场为 {colony_apiary}）"

        return True, ""

    def validate_action(
        self, entry: dict[str, Any], action: str, values: dict[str, Any] | None = None
    ) -> tuple[bool, str]:
        if action == "排定转场":
            apiary_id = entry.get("关联蜂场")
            colony_id = entry.get("关联蜂群")

            if apiary_id is not None:
                try:
                    aid = int(apiary_id)
                except (ValueError, TypeError):
                    return False, f"关联蜂场 ID 无效：{apiary_id}"
                if not store.exists_confirmed("apiary_site", aid):
                    return False, f"关联蜂场 {aid} 未确认，请先确认蜂场"

            if colony_id is not None:
                try:
                    cid = int(colony_id)
                except (ValueError, TypeError):
                    return False, f"关联蜂群 ID 无效：{colony_id}"
                if not store.exists_confirmed("colony", cid):
                    return False, f"关联蜂群 {cid} 未确认，请先确认蜂群"

            # 检查目标是否有活跃花期记录
            target = entry.get("目标蜜源", "")
            if target:
                floral_records = store.find_by_field("floral_period", "蜜源植物", target)
                active_floral = [r for r in floral_records if r.get("status") == "已确认"]
                if not active_floral:
                    return False, f"目标蜜源「{target}」暂无已确认的花期记录，建议先建立花期监测数据"

        return True, ""