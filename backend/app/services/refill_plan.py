"""余料改灌方案领域服务：把一个混配罐的可再安排余料拆成待排瓶型组合。

候选组合的口径：
- 只按已确认可用克数（剩余毛重 - 换桶损耗 + 已验收交回）计算；
- 已被工单占用或已被接受方案预留的克数不能再次参与；
- 每个推荐瓶型都必须同时满足：关联调配批次已确认、所在产线可用、产线适用该配方。

方案状态：待排 → 已接受（预留克数）→ 已排产（生成灌装工单）→ 已完工；
未开工的工单关闭后方案退回待排，可重新排活。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.blend_remainder import (
    available_grams,
    confirmed_grams,
    to_grams,
)
from app.store import store


PLAN_STATUSES = ["待排", "已接受", "已排产", "已完工", "已撤回"]
ACTIVE_PLAN_STATUSES = ("待排", "已接受", "已排产")


def plan_grams(plan: dict[str, Any]) -> float:
    return to_grams(plan.get("计划克数"))


def bottle_grams(plan: dict[str, Any]) -> float:
    value = to_grams(plan.get("单瓶净重克数"))
    return value if value > 0 else 1.0


def eligible_lines(remainder: dict[str, Any]) -> list[dict[str, Any]]:
    """适用该批配方且当前可用的产线。"""
    batch = str(remainder.get("关联调配批次", ""))
    lines = []
    for line in store.rows("production_line"):
        if line.get("status") != "可用":
            continue
        applies = str(line.get("适用调配批次", "全部")).strip()
        if applies not in ("", "全部", batch):
            continue
        if not str(line.get("适用瓶型") or "").strip():
            continue
        if to_grams(line.get("单瓶净重克数")) <= 0:
            continue
        if to_grams(line.get("单班瓶数")) <= 0:
            continue
        lines.append(line)
    return lines


def active_plan_for(remainder_id: int | str, line_name: str) -> dict[str, Any] | None:
    for plan in store.rows("refill_plan"):
        if (
            str(plan.get("关联混配余料", "")) == str(remainder_id)
            and str(plan.get("适用产线", "")) == line_name
            and plan.get("status") in ACTIVE_PLAN_STATUSES
        ):
            return plan
    return None


def refresh_plan(plan: dict[str, Any], available: float) -> None:
    """按当前可再安排克数刷新待排组合的最大可做瓶数。"""
    per_bottle = bottle_grams(plan)
    capacity = int(to_grams(plan.get("每班瓶数")) or 0)
    bottles = int(max(0.0, available) // per_bottle)
    if capacity > 0:
        bottles = min(bottles, capacity)
    plan["计划瓶数"] = bottles
    plan["计划克数"] = bottles * per_bottle


def generate_candidates(remainder: dict[str, Any]) -> list[dict[str, Any]]:
    """按可用克数给每条可用产线生成/刷新一个待排瓶型组合。"""
    if remainder.get("status") != "可用":
        return []
    available = available_grams(remainder)
    created: list[dict[str, Any]] = []
    rows = store.rows("refill_plan")
    for line in eligible_lines(remainder):
        plan = active_plan_for(remainder["id"], str(line.get("产线名称")))
        if plan is not None:
            if plan.get("status") == "待排":
                refresh_plan(plan, available)
            continue
        if available <= 0:
            continue
        per_bottle = to_grams(line.get("单瓶净重克数"))
        per_shift_bottles = int(to_grams(line.get("单班瓶数")))
        bottles = min(int(available // per_bottle), per_shift_bottles)
        if bottles <= 0:
            continue
        plan = {
            "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
            "status": "待排",
            "pending": False,
            "abnormal": False,
            "关联混配余料": remainder["id"],
            "关联调配批次": remainder.get("关联调配批次"),
            "瓶型规格": line.get("适用瓶型"),
            "单瓶净重克数": per_bottle,
            "计划瓶数": bottles,
            "计划克数": bottles * per_bottle,
            "每班净重克数": per_bottle * per_shift_bottles,
            "每班瓶数": per_shift_bottles,
            "适用产线": line.get("产线名称"),
            "上机次序": "",
            "方案编号": f"RF-{remainder['id']}-{line.get('产线名称')}",
            "登记编号": f"RFP-{remainder['id']}-{len(rows) + 1}",
            "负责人": "产线长-周工",
            "生效版本": "V1.0",
            "备注说明": f"按确认可用 {confirmed_grams(remainder):g} 克测算",
        }
        rows.append(plan)
        created.append(plan)
    return created


def refresh_remainder_plans(remainder_id: int | str) -> None:
    """方案接受/释放后刷新同罐其他待排组合的最大可做瓶数。"""
    remainder = store.find("blend_remainder", int(remainder_id))
    if remainder is None:
        return
    available = available_grams(remainder)
    for plan in plans_for(remainder_id):
        if plan.get("status") == "待排":
            refresh_plan(plan, available)


def plans_for(remainder_id: int | str) -> list[dict[str, Any]]:
    return [
        row for row in store.rows("refill_plan")
        if str(row.get("关联混配余料", "")) == str(remainder_id)
    ]


class RefillPlanService(BaseModuleService):
    MODULE = "refill_plan"
    ENTITY = "改灌方案"
    OPERATION_TERM = "接受方案"
    LIST_FIELDS = [
        "方案编号", "关联混配余料", "关联调配批次", "瓶型规格", "单瓶净重克数",
        "计划瓶数", "计划克数", "每班净重克数", "每班瓶数", "适用产线", "上机次序",
        "登记编号", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = [
        "关联混配余料", "瓶型规格", "单瓶净重克数", "计划瓶数", "计划克数", "适用产线",
    ]
    STATUS_ORDER = PLAN_STATUSES
    ACTION_RULES = {"接受方案": "已接受", "撤回方案": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回方案"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        remainder_id = values.get("关联混配余料")
        try:
            rid = int(remainder_id)
        except (ValueError, TypeError):
            return False, f"关联混配余料 ID 无效：{remainder_id}"
        remainder = store.find("blend_remainder", rid)
        if remainder is None:
            return False, f"关联混配余料 {rid} 不存在或已归档"
        if remainder.get("status") != "可用":
            return False, f"关联混配余料 {rid} 尚未验收，保持待核，不能生成改灌方案"
        if not store.exists_confirmed("blending_honey", int(remainder.get("关联调配批次"))):
            return False, "关联调配批次尚未确认，不能生成改灌方案"
        line_name = str(values.get("适用产线") or "")
        if not any(
            str(line.get("产线名称", "")) == line_name
            for line in eligible_lines(remainder)
        ):
            return False, f"产线「{line_name}」不可用或不适用该批配方"
        return True, ""

    def accept_plan(
        self, plan_id: int, values: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        values = values or {}
        plan = store.find(self.MODULE, plan_id)
        if plan is None or plan.get("status") in ("已撤回",):
            return None, f"改灌方案 {plan_id} 不存在或已撤回"
        if plan.get("status") == "已接受":
            return None, f"改灌方案 {plan_id} 已经接受，克数已预留"
        if plan.get("status") != "待排":
            return None, f"改灌方案 {plan_id} 当前状态为「{plan.get('status')}」，不能接受"
        remainder = store.find("blend_remainder", int(plan.get("关联混配余料")))
        if remainder is None or remainder.get("status") != "可用":
            return None, "混配余料尚未验收，保持待核，不能接受方案"
        if not any(
            str(line.get("产线名称", "")) == str(plan.get("适用产线", ""))
            for line in eligible_lines(remainder)
        ):
            return None, f"产线「{plan.get('适用产线')}」已停机或不再适用该批配方，不能接受方案"

        per_bottle = bottle_grams(plan)
        capacity = int(to_grams(plan.get("每班瓶数")) or 0)
        bottles_value = values.get("计划瓶数")
        if bottles_value in (None, ""):
            bottles = int(to_grams(plan.get("计划瓶数")))
        else:
            try:
                bottles = int(float(str(bottles_value).replace("瓶", "")))
            except (TypeError, ValueError):
                return None, f"计划瓶数无效：{bottles_value}"
            if bottles <= 0:
                return None, "计划瓶数必须大于 0"
            if capacity > 0 and bottles > capacity:
                return None, f"计划瓶数不能超过该线单班能力 {capacity} 瓶"

        needed = bottles * per_bottle
        available = available_grams(remainder)
        if needed <= 0:
            return None, "改灌方案计划克数无效"
        if needed > available + 1e-9:
            return None, (
                f"可再安排余料只有 {available:g} 克，不足方案所需 {needed:g} 克，"
                f"不能把同一克余料重复安排给其他工单"
            )
        plan["计划瓶数"] = bottles
        plan["计划克数"] = needed
        plan["status"] = "已接受"
        plan["pending"] = True
        refresh_remainder_plans(plan["关联混配余料"])
        return plan, (
            f"改灌方案 {plan_id} 已接受，预留 {needed:g} 克（{bottles} 瓶），"
            f"剩余可安排 {available - needed:g} 克"
        )

    def withdraw_plan(self, plan_id: int) -> tuple[dict[str, Any] | None, str]:
        plan = store.find(self.MODULE, plan_id)
        if plan is None:
            return None, f"改灌方案 {plan_id} 不存在或已归档"
        if plan.get("status") == "已撤回":
            return None, f"改灌方案 {plan_id} 已经撤回"
        if plan.get("status") == "已排产":
            return None, f"改灌方案 {plan_id} 已排产，请先关闭待开工工单"
        if plan.get("status") == "已完工":
            return None, f"改灌方案 {plan_id} 已完工，不能撤回"
        released = plan_grams(plan) if plan.get("status") == "已接受" else 0.0
        plan["status"] = "已撤回"
        plan["pending"] = False
        refresh_remainder_plans(plan["关联混配余料"])
        return plan, f"改灌方案 {plan_id} 已撤回，释放 {released:g} 克供重新组合"

    def run_action(
        self, entry_id: int, action: str, values: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        if action == "接受方案":
            return self.accept_plan(entry_id, values)
        if action == "撤回方案":
            return self.withdraw_plan(entry_id)
        return super().run_action(entry_id, action, values)
