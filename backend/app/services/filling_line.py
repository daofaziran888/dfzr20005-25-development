"""灌装产线领域服务：承接调配后的蜂蜜进行灌装。

两套入口共用同一张表：
- 普通灌装批次：关联调配批次必须已确认，原有状态流草稿→待确认→已确认→已撤回；
- 余料改灌工单：从已接受的改灌方案排产，状态流待开工→已开工→已完工，关闭后回到待排。

改灌工单按方案进入车间领料；已经开过工的保留原领料量，撤掉尚未开工的才释放重量。
同一批余料不能被两张工单重复占用，方案与工单通过「关联改灌方案」一一对应。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.blend_remainder import to_grams
from app.store import store


ORDER_STATUSES = ["待开工", "已开工", "已完工", "已关闭", "已撤回"]
REFILL_FIELDS = [
    "工单编号", "瓶型规格", "单瓶净重克数", "领料净重克数", "计划瓶数", "关联改灌方案",
    "关联混配余料", "关联调配批次", "适用产线", "上机次序", "完工瓶数", "完工剩余克数",
    "登记编号", "负责人", "生效版本", "备注说明",
]


def order_bottle_grams(order: dict[str, Any]) -> float:
    value = to_grams(order.get("单瓶净重克数"))
    return value if value > 0 else 1.0


def plan_for_order(order: dict[str, Any]) -> dict[str, Any] | None:
    plan_id = order.get("关联改灌方案")
    if plan_id in (None, ""):
        return None
    return store.find("refill_plan", int(plan_id))


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return to_grams(value)
    except ValueError:
        return default


def next_sequence(line_name: str) -> int:
    used = {
        int(row.get("上机次序") or 0)
        for row in store.rows("filling_line")
        if str(row.get("适用产线", "")) == str(line_name)
        and row.get("status") in ("待开工", "已开工")
    }
    sequence = 1
    while sequence in used:
        sequence += 1
    return sequence


class FillingLineService(BaseModuleService):
    MODULE = "filling_line"
    ENTITY = "灌装批次"
    OPERATION_TERM = "确认灌装"
    LIST_FIELDS = [
        "瓶型规格", "灌装量", "封口方式", "喷码信息", "关联调配批次",
        "工单编号", "单瓶净重克数", "领料净重克数", "计划瓶数", "关联改灌方案",
        "关联混配余料", "适用产线", "上机次序", "完工瓶数", "完工剩余克数",
        "登记编号", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["瓶型规格", "灌装量", "封口方式", "关联调配批次"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "待开工", "已开工", "已完工", "已关闭", "已撤回"]
    ACTION_RULES = {
        "确认灌装": "已确认",
        "提交确认": "待确认",
        "撤回记录": "已撤回",
        "开工灌装": "已开工",
        "确认完工": "已完工",
        "关闭工单": "已关闭",
    }
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        blend_id = values.get("关联调配批次")
        if blend_id is not None:
            try:
                bid = int(blend_id)
            except (ValueError, TypeError):
                return False, f"关联调配批次 ID 无效：{blend_id}"
            if not store.exists("blending_honey", bid):
                return False, f"关联调配批次 {bid} 不存在或已被撤回"

        plan_id = values.get("关联改灌方案")
        if plan_id not in (None, ""):
            try:
                pid = int(plan_id)
            except (ValueError, TypeError):
                return False, f"关联改灌方案 ID 无效：{plan_id}"
            plan = store.find("refill_plan", pid)
            if plan is None:
                return False, f"改灌方案 {pid} 不存在或已归档"
            if any(
                str(row.get("关联改灌方案", "")) == str(pid)
                and row.get("status") not in ("已关闭", "已撤回")
                for row in store.rows(self.MODULE)
            ):
                return False, f"改灌方案 {pid} 已经排过工单，不能重复排产"
            if plan.get("status") != "已接受":
                return False, f"改灌方案 {pid} 尚未接受，不能排产"
        return True, ""

    def initial_status(self, values: dict[str, Any]) -> str:
        return (
            "待开工"
            if values.get("关联改灌方案") not in (None, "")
            else self.STATUS_ORDER[0]
        )

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        # 余料改灌工单的瓶型、净重和调配批次一律取自方案，先补齐再走通用必填校验。
        plan_id = values.get("关联改灌方案")
        if plan_id not in (None, ""):
            try:
                plan = store.find("refill_plan", int(plan_id))
            except (TypeError, ValueError):
                plan = None
            if plan is not None:
                values = dict(values)
                values.setdefault("瓶型规格", plan.get("瓶型规格"))
                values.setdefault("关联调配批次", plan.get("关联调配批次"))
                values.setdefault("灌装量", f"{to_grams(plan.get('单瓶净重克数')):g}g")
                values.setdefault("封口方式", "铝箔感应封口+旋盖")

        entry, missing = super().create_entry(values)
        if entry is None:
            return entry, missing
        plan_id = entry.get("关联改灌方案")
        if plan_id not in (None, ""):
            plan = store.find("refill_plan", int(plan_id))
            if plan is not None:
                entry["工单编号"] = f"WO-{plan_id}"
                entry["关联混配余料"] = plan.get("关联混配余料")
                entry["关联调配批次"] = plan.get("关联调配批次")
                entry["瓶型规格"] = plan.get("瓶型规格")
                entry["单瓶净重克数"] = plan.get("单瓶净重克数")
                entry["计划瓶数"] = plan.get("计划瓶数")
                entry["领料净重克数"] = plan.get("计划克数")
                entry["灌装量"] = f"{to_grams(plan.get('单瓶净重克数')):g}g"
                entry["封口方式"] = "铝箔感应封口+旋盖"
                entry["适用产线"] = plan.get("适用产线")
                sequence = next_sequence(str(plan.get("适用产线")))
                entry["上机次序"] = sequence
                plan["上机次序"] = sequence
                plan["status"] = "已排产"
                plan["pending"] = False
        return entry, []

    def validate_action(
        self, entry: dict[str, Any], action: str, values: dict[str, Any] | None = None
    ) -> tuple[bool, str]:
        values = values or {}
        is_refill = entry.get("关联改灌方案") not in (None, "")
        if is_refill and action in ("确认灌装", "提交确认", "撤回记录"):
            return False, (
                f"工单 {entry.get('工单编号') or entry.get('id')} 是余料改灌工单，"
                f"请使用开工/完工/关闭工单处理，不能执行「{action}」"
            )
        if action == "确认灌装":
            blend_id = entry.get("关联调配批次")
            if blend_id is not None:
                try:
                    bid = int(blend_id)
                except (ValueError, TypeError):
                    return False, f"关联调配批次 ID 无效：{blend_id}"
                if not store.exists_confirmed("blending_honey", bid):
                    return False, f"关联调配批次 {bid} 未确认，请先确认调配批次后再灌装"
        if action in ("开工灌装", "确认完工", "关闭工单"):
            if entry.get("关联改灌方案") in (None, ""):
                return False, f"灌装批次 {entry.get('id')} 不是余料改灌工单，不能执行「{action}」"
        if action == "开工灌装":
            if entry.get("status") not in ("待开工", "已开工"):
                return False, f"工单当前状态为「{entry.get('status')}」，不能开工"
        if action == "确认完工":
            if entry.get("status") != "已开工":
                return False, "工单尚未开工，不能确认完工"
            try:
                bottles = int(float(str(values.get("完工瓶数", "")).replace("瓶", "")))
            except (TypeError, ValueError):
                return False, "请填写完工瓶数"
            if bottles < 0:
                return False, "完工瓶数不能为负数"
            remaining = _num(values.get("完工剩余克数"))
            issued = _num(entry.get("领料净重克数"))
            per_bottle = order_bottle_grams(entry)
            used = bottles * per_bottle
            if used + remaining > issued + 1e-9:
                return False, (
                    f"完工瓶数 {bottles} 瓶 × {per_bottle:g} 克 + 剩余 {remaining:g} 克"
                    f"超过原领料量 {issued:g} 克，请核对"
                )
        if action == "关闭工单":
            if entry.get("status") == "已开工":
                return False, f"工单已开工，保留原领料量，不能关闭；请先确认完工"
            if entry.get("status") in ("已完工", "已关闭"):
                return False, f"工单当前状态为「{entry.get('status')}」，无需关闭"
        return True, ""

    def run_action(
        self, entry_id: int, action: str, values: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        values = values or {}
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        ok, msg = self.validate_action(entry, action, values)
        if not ok:
            return None, msg

        if action == "开工灌装":
            entry["status"] = "已开工"
            entry["pending"] = False
            return entry, f"工单 {entry.get('工单编号') or entry_id} 已开工，领料量保持 {to_grams(entry.get('领料净重克数')):g} 克"

        if action == "确认完工":
            bottles = int(float(str(values.get("完工瓶数", "")).replace("瓶", "")))
            remaining = _num(values.get("完工剩余克数"))
            entry["完工瓶数"] = bottles
            entry["完工剩余克数"] = remaining
            entry["status"] = "已完工"
            entry["pending"] = False
            plan = plan_for_order(entry)
            if plan is not None:
                plan["status"] = "已完工"
                plan["pending"] = False
            remainder_id = entry.get("关联混配余料")
            remainder = (
                store.find("blend_remainder", int(remainder_id))
                if remainder_id not in (None, "") else None
            )
            tail = ""
            if remainder is not None:
                from app.services.blend_remainder import available_grams
                tail = f"，该罐剩余可安排 {available_grams(remainder):g} 克"
            return entry, (
                f"工单已完工：上机次序 {entry.get('上机次序') or '—'}，"
                f"实际排成 {bottles} 瓶，剩余 {remaining:g} 克{tail}"
            )
        if action == "关闭工单":
            released = _num(entry.get("领料净重克数"))
            entry["status"] = "已关闭"
            entry["pending"] = False
            entry["cancel_reason"] = str(values.get("备注说明") or "待开工单关闭")
            plan = plan_for_order(entry)
            if plan is not None and plan.get("status") == "已排产":
                from app.services.refill_plan import refresh_remainder_plans
                plan["status"] = "待排"
                plan["pending"] = False
                refresh_remainder_plans(plan.get("关联混配余料"))
            return entry, (
                f"待开工工单已关闭，释放 {released:g} 克余料，可重新组合排活"
            )

        return super().run_action(entry_id, action, values)
