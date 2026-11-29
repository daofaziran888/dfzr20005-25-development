"""蜂蜜采收领域服务：采收前需检查蜂群是否有活跃病害防治记录（休药期内），确保蜂蜜安全。采收批次进入加工链起点。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class HoneyExtractService(BaseModuleService):
    MODULE = "honey_extract"
    ENTITY = "采收批次"
    OPERATION_TERM = "登记采收"
    LIST_FIELDS = ["采收日期", "蜜脾数量", "含水率", "波美度", "关联蜂群", "关联蜂场", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["采收日期", "蜜脾数量", "含水率", "关联蜂群", "关联蜂场"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记采收": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        colony_id = values.get("关联蜂群")
        apiary_id = values.get("关联蜂场")

        if colony_id is not None:
            try:
                cid = int(colony_id)
            except (ValueError, TypeError):
                return False, f"关联蜂群 ID 无效：{colony_id}"
            if not store.exists("colony", cid):
                return False, f"关联蜂群 {cid} 不存在或已被撤回"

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
        if action in ("登记采收", "提交确认"):
            colony_id = entry.get("关联蜂群")
            apiary_id = entry.get("关联蜂场")

            if colony_id is not None:
                try:
                    cid = int(colony_id)
                except (ValueError, TypeError):
                    return False, f"关联蜂群 ID 无效：{colony_id}"
                if not store.exists_confirmed("colony", cid):
                    return False, f"关联蜂群 {cid} 未确认，请先确认蜂群"

                # 检查休药期 - 是否有活跃的病害防治记录
                active_treatments = store.get_active_treatments("disease_ctrl", cid)
                if active_treatments:
                    treatment_ids = [str(t["id"]) for t in active_treatments]
                    return False, (
                        f"蜂群 {cid} 仍有活跃的病害防治记录（ID: {', '.join(treatment_ids)}），"
                        f"尚在休药期内，禁止采收蜂蜜。请等待休药期满后再登记采收"
                    )

            if apiary_id is not None:
                try:
                    aid = int(apiary_id)
                except (ValueError, TypeError):
                    return False, f"关联蜂场 ID 无效：{apiary_id}"
                if not store.exists_confirmed("apiary_site", aid):
                    return False, f"关联蜂场 {aid} 未确认，请先确认蜂场"

        return True, ""