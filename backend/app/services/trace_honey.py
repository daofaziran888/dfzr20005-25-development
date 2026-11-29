"""溯源批次领域服务：关联蜂场、采收、灌装形成完整溯源链，自动生成溯源编号。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class TraceHoneyService(BaseModuleService):
    MODULE = "trace_honey"
    ENTITY = "溯源记录"
    OPERATION_TERM = "生成溯源"
    LIST_FIELDS = ["溯源编号", "关联蜂场", "关联采收", "关联灌装", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["关联蜂场", "关联采收", "关联灌装"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"生成溯源": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """覆写以自动生成溯源编号。"""
        values = dict(values)
        if not values.get("溯源编号"):
            # 生成溯源编号：TRAC-{蜂场ID}-{采收ID}-{灌装ID}
            apiary = values.get("关联蜂场", "00")
            extract = values.get("关联采收", "00")
            filling = values.get("关联灌装", "00")
            values["溯源编号"] = f"TRAC-{apiary}-{extract}-{filling}"
        return super().create_entry(values)

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        apiary_id = values.get("关联蜂场")
        extract_id = values.get("关联采收")
        fill_id = values.get("关联灌装")

        if apiary_id is not None:
            try:
                aid = int(apiary_id)
            except (ValueError, TypeError):
                return False, f"关联蜂场 ID 无效：{apiary_id}"
            if not store.exists("apiary_site", aid):
                return False, f"关联蜂场 {aid} 不存在或已被撤回"

        if extract_id is not None:
            try:
                eid = int(extract_id)
            except (ValueError, TypeError):
                return False, f"关联采收 ID 无效：{extract_id}"
            if not store.exists("honey_extract", eid):
                return False, f"关联采收批次 {eid} 不存在或已被撤回"

        if fill_id is not None:
            try:
                fid = int(fill_id)
            except (ValueError, TypeError):
                return False, f"关联灌装 ID 无效：{fill_id}"
            if not store.exists("filling_line", fid):
                return False, f"关联灌装批次 {fid} 不存在或已被撤回"

        return True, ""

    def validate_action(
        self, entry: dict[str, Any], action: str, values: dict[str, Any] | None = None
    ) -> tuple[bool, str]:
        if action == "生成溯源":
            apiary_id = entry.get("关联蜂场")
            extract_id = entry.get("关联采收")
            fill_id = entry.get("关联灌装")

            if apiary_id is not None:
                try:
                    aid = int(apiary_id)
                except (ValueError, TypeError):
                    return False, f"关联蜂场 ID 无效：{apiary_id}"
                if not store.exists_confirmed("apiary_site", aid):
                    return False, f"关联蜂场 {aid} 未确认，请先确认蜂场后再生成溯源"

            if extract_id is not None:
                try:
                    eid = int(extract_id)
                except (ValueError, TypeError):
                    return False, f"关联采收 ID 无效：{extract_id}"
                if not store.exists_confirmed("honey_extract", eid):
                    return False, f"关联采收批次 {eid} 未确认，请先确认采收批次"

            if fill_id is not None:
                try:
                    fid = int(fill_id)
                except (ValueError, TypeError):
                    return False, f"关联灌装 ID 无效：{fill_id}"
                if not store.exists_confirmed("filling_line", fid):
                    return False, f"关联灌装批次 {fid} 未确认，请先确认灌装批次"

        return True, ""