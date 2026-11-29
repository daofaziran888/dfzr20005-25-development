"""混配余料领域服务：灌装换线后留在混配罐里的余料单独建账。

一次换线可能同时产生两部分物料：
- 罐内剩余毛重：扣掉换桶损耗后才是可利用的重量；
- 交回凭据：退桶时交回、尚未验收的蜂蜜，验收前不能并入可用克数。

罐内余料尚未验收时整条记录保持「待核」，不能生成改灌方案；交回凭据单独按
「交回状态」跟踪，验收后才并入确认可用克数。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


def to_grams(value: Any) -> float:
    """把表单里的克数转成数字；空值按 0 处理，非法值抛 ValueError。"""
    if value is None or str(value).strip() == "":
        return 0.0
    text = str(value).strip().lower().replace("克", "").replace("g", "")
    try:
        number = float(text)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"克数格式无效：{value}") from exc
    if number < 0:
        raise ValueError(f"克数不能为负数：{value}")
    return number


def loss_grams(remainder: dict[str, Any]) -> float:
    return to_grams(remainder.get("换桶损耗克数"))


def return_grams(remainder: dict[str, Any]) -> float:
    return to_grams(remainder.get("交回凭据克数"))


def verified_return_grams(remainder: dict[str, Any]) -> float:
    """只有验收通过的交回凭据才能并入可用克数。"""
    if str(remainder.get("交回状态", "")) != "已验收":
        return 0.0
    return return_grams(remainder)


def confirmed_grams(remainder: dict[str, Any]) -> float:
    """已确认可用克数 = 剩余毛重 - 换桶损耗 + 已验收交回。"""
    gross = to_grams(remainder.get("剩余毛重克数"))
    return max(0.0, gross - loss_grams(remainder)) + verified_return_grams(remainder)


def has_pending_remainder(remainder: dict[str, Any]) -> bool:
    return str(remainder.get("余料验收状态", "")) != "已验收"


def recompute_status(remainder: dict[str, Any]) -> str:
    """停工余料尚未验收时保持待核。"""
    if remainder.get("status") == "已撤回":
        return "已撤回"
    if has_pending_remainder(remainder):
        return "待核"
    return "可用"


def linked_work_orders(remainder_id: int | str) -> list[dict[str, Any]]:
    return [
        row for row in store.rows("filling_line")
        if str(row.get("关联混配余料", "")) == str(remainder_id)
    ]


def committed_grams(remainder_id: int | str) -> float:
    """已被灌装工单占用的重量。

    待开工、已开工按领料净重占用（已经开过工的保留原领料量）；
    已完工只算实际消耗；已关闭/已撤回不再占用。
    """
    total = 0.0
    for order in linked_work_orders(remainder_id):
        status = str(order.get("status", ""))
        issued = to_grams(order.get("领料净重克数"))
        if status in ("待开工", "已开工"):
            total += issued
        elif status == "已完工":
            total += max(0.0, issued - to_grams(order.get("完工剩余克数")))
    return total


def reserved_grams(remainder_id: int | str) -> float:
    """已被接受、尚未排入产线的方案先按方案克数预留。"""
    return sum(
        to_grams(plan.get("计划克数"))
        for plan in store.rows("refill_plan")
        if str(plan.get("关联混配余料", "")) == str(remainder_id)
        and plan.get("status") == "已接受"
    )


def available_grams(remainder: dict[str, Any]) -> float:
    """可再安排的克数：确认可用 - 工单占用 - 已接受方案预留。

    余料尚未验收（状态待核）时不可安排任何克数，避免把未核实重量排进计划。
    """
    if remainder.get("status") != "可用":
        return 0.0
    return max(
        0.0,
        confirmed_grams(remainder)
        - committed_grams(int(remainder["id"]))
        - reserved_grams(int(remainder["id"])),
    )


def enrich_remainder(remainder: dict[str, Any] | None) -> dict[str, Any] | None:
    """给列表补上实时重量口径，方便班长同时核对剩料和瓶型。"""
    if remainder is None:
        return None
    row = dict(remainder)
    row["确认可用克数"] = round(confirmed_grams(remainder), 3)
    row["已占用克数"] = round(committed_grams(int(remainder["id"])), 3)
    row["已预留克数"] = round(reserved_grams(int(remainder["id"])), 3)
    row["可再安排克数"] = round(available_grams(remainder), 3)
    row["交回状态"] = remainder.get("交回状态") or "无需交回"
    return row


class BlendRemainderService(BaseModuleService):
    MODULE = "blend_remainder"
    ENTITY = "混配余料"
    OPERATION_TERM = "验收余料"
    LIST_FIELDS = [
        "罐体编号", "关联调配批次", "剩余毛重克数", "换桶损耗克数", "余料验收状态",
        "交回凭据克数", "交回产线", "交回状态", "登记编号", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["罐体编号", "关联调配批次", "剩余毛重克数"]
    STATUS_ORDER = ["待核", "可用", "已撤回"]
    ACTION_RULES = {"验收余料": "可用", "验收交回": "可用", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        blend_id = values.get("关联调配批次")
        try:
            bid = int(blend_id)
        except (ValueError, TypeError):
            return False, f"关联调配批次 ID 无效：{blend_id}"
        if not store.exists("blending_honey", bid):
            return False, f"关联调配批次 {bid} 不存在或已被撤回"
        try:
            gross = to_grams(values.get("剩余毛重克数"))
            loss = to_grams(values.get("换桶损耗克数"))
        except ValueError as exc:
            return False, str(exc)
        if gross <= 0:
            return False, "剩余毛重克数必须大于 0"
        if loss >= gross:
            return False, f"换桶损耗 {loss:g} 克不能大于等于剩余毛重 {gross:g} 克"
        return True, ""

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is None:
            return entry, missing
        # 新登记的余料一律从待核开始；有交回凭据时按待验收跟踪。
        entry["余料验收状态"] = "待验收"
        entry["交回状态"] = "待验收" if return_grams(entry) > 0 else "无需交回"
        entry["status"] = recompute_status(entry)
        entry["pending"] = True
        return entry, []

    def run_action(
        self, entry_id: int, action: str, values: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if entry.get("status") == "已撤回":
            return None, f"{self.ENTITY} {entry_id} 已撤回，不能再执行「{action}」"

        if action == "验收余料":
            if str(entry.get("余料验收状态")) == "已验收":
                return None, f"{self.ENTITY} {entry_id} 的罐内余料已经验收，无需重复验收"
            entry["余料验收状态"] = "已验收"
        elif action == "验收交回":
            if return_grams(entry) <= 0:
                return None, f"{self.ENTITY} {entry_id} 没有交回凭据需要验收"
            if str(entry.get("交回状态")) == "已验收":
                return None, f"{self.ENTITY} {entry_id} 的交回凭据已经验收，无需重复验收"
            entry["交回状态"] = "已验收"
        else:  # 撤回记录
            occupied = committed_grams(entry_id) + reserved_grams(entry_id)
            if occupied > 0:
                return None, (
                    f"{self.ENTITY} {entry_id} 已有 {occupied:g} 克被工单或方案占用，"
                    f"请先关闭待开工单或撤回方案后再撤回"
                )
            entry["status"] = "已撤回"
            entry["pending"] = False
            return entry, f"{self.ENTITY}已撤回"

        entry["status"] = recompute_status(entry)
        entry["pending"] = entry["status"] != "可用"
        if entry["status"] == "待核":
            return entry, (
                f"{self.ENTITY}罐内余料已验收，等待交回凭据验收后确认可用克数"
            )
        pending_return = (
            return_grams(entry) > 0 and str(entry.get("交回状态")) != "已验收"
        )
        suffix = "（交回凭据尚未验收，暂不计入）" if pending_return else ""
        return entry, (
            f"{self.ENTITY}已验收，确认可用 {confirmed_grams(entry):g} 克{suffix}"
        )

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = super().list_entries(
            filters=filters, keyword=keyword, status=status, page=page, size=size
        )
        return [enrich_remainder(row) for row in rows], total  # type: ignore[misc]

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return enrich_remainder(store.find(self.MODULE, entry_id))
