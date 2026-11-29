"""有机认证领域服务：管理有机认证档案，关联蜂场和产品，认证有效期为发运交付提供合规依据。"""
from __future__ import annotations

from typing import Any
from datetime import datetime, date

from app.services.base import BaseModuleService
from app.store import store


class CertOrganicService(BaseModuleService):
    MODULE = "cert_organic"
    ENTITY = "认证档案"
    OPERATION_TERM = "更新认证"
    LIST_FIELDS = ["认证标准", "审核机构", "取证日期", "有效期限", "关联蜂场", "关联产品", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["认证标准", "审核机构", "取证日期", "关联蜂场"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"更新认证": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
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
        if action == "更新认证":
            apiary_id = entry.get("关联蜂场")
            if apiary_id is not None:
                try:
                    aid = int(apiary_id)
                except (ValueError, TypeError):
                    return False, f"关联蜂场 ID 无效：{apiary_id}"
                if not store.exists_confirmed("apiary_site", aid):
                    return False, f"关联蜂场 {aid} 未确认，请先确认蜂场后再更新认证"
        return True, ""

    def check_cert_valid(self, apiary_id: int, product_name: str | None = None) -> tuple[bool, str]:
        """检查指定蜂场和产品的有机认证是否有效。
        Returns (is_valid, message)."""
        today = date.today()
        certs = store.find_by_field(self.MODULE, "关联蜂场", str(apiary_id))
        valid_certs = []
        for cert in certs:
            if cert.get("status") != "已确认":
                continue
            expiry_str = cert.get("有效期限")
            if not expiry_str:
                continue
            try:
                expiry_date = datetime.strptime(expiry_str, "%Y-%m-%d").date()
                if expiry_date >= today:
                    valid_certs.append(cert)
            except (ValueError, TypeError):
                pass

        if not valid_certs:
            return False, f"蜂场 {apiary_id} 未找到有效的有机认证，请先完成认证更新"

        if product_name:
            product_certs = [c for c in valid_certs if c.get("关联产品") == product_name]
            if not product_certs:
                return False, f"蜂场 {apiary_id} 的「{product_name}」产品暂未获得有效有机认证"

        return True, ""