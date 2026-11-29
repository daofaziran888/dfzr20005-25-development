"""余料改灌专用接口：一次返回待排瓶型组合、余料重量和产线状态，供班长同屏核对。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.schemas import ActionPayload, ActionResult, EntryPayload
from app.services import service_for
from app.services.blend_remainder import (
    available_grams,
    confirmed_grams,
    enrich_remainder,
    to_grams,
)
from app.services.filling_line import plan_for_order
from app.services.refill_plan import generate_candidates
from app.store import store

router = APIRouter(prefix="/api/refill", tags=["余料改灌"])


def _plans(remainder_id: int | None = None) -> list[dict[str, Any]]:
    plans = []
    for row in store.rows("refill_plan"):
        if remainder_id is not None and str(row.get("关联混配余料")) != str(remainder_id):
            continue
        plans.append(dict(row))
    return plans


def _orders(remainder_id: int | None = None) -> list[dict[str, Any]]:
    orders = []
    for row in store.rows("filling_line"):
        if row.get("关联改灌方案") in (None, ""):
            continue
        if remainder_id is not None and str(row.get("关联混配余料")) != str(remainder_id):
            continue
        orders.append(dict(row))
    return orders


def _refresh_candidates() -> None:
    """为所有已验收且仍有可安排重量的余料补齐待排组合。"""
    for remainder in store.rows("blend_remainder"):
        if remainder.get("status") != "可用":
            continue
        generate_candidates(remainder)


def _detail(remainder: dict[str, Any]) -> dict[str, Any]:
    if remainder.get("status") == "可用":
        generate_candidates(remainder)
    enriched = enrich_remainder(remainder) or {}
    enriched["待排组合"] = [
        plan for plan in _plans(int(remainder["id"])) if plan.get("status") == "待排"
    ]
    enriched["全部方案"] = _plans(int(remainder["id"]))
    enriched["灌装工单"] = _orders(int(remainder["id"]))
    return enriched


@router.get("/board")
def board() -> dict[str, Any]:
    """余料改灌看板：余料、待排组合、已排工单和产线停机情况。"""
    _refresh_candidates()
    remainders = [_detail(row) for row in store.rows("blend_remainder")]
    lines = [dict(row) for row in store.rows("production_line")]
    orders = _orders()
    pending_plans = [plan for plan in _plans() if plan.get("status") == "待排"]
    summary = [
        {"label": "混配余料罐", "value": len(remainders)},
        {"label": "待核余料", "value": sum(1 for r in remainders if r.get("status") == "待核")},
        {"label": "待排瓶型组合", "value": len(pending_plans)},
        {"label": "待开工工单", "value": sum(1 for o in orders if o.get("status") == "待开工")},
    ]
    return {
        "summary": summary,
        "remainders": remainders,
        "plans": _plans(),
        "workOrders": orders,
        "lines": lines,
    }


@router.get("/remainders/{remainder_id}")
def remainder_detail(remainder_id: int) -> dict[str, Any]:
    remainder = store.find("blend_remainder", remainder_id)
    if remainder is None:
        raise HTTPException(status_code=404, detail=f"混配余料 {remainder_id} 不存在或已归档")
    generate_candidates(remainder)
    return _detail(remainder)


@router.post("/remainders")
def create_remainder(payload: EntryPayload) -> ActionResult:
    service = service_for("blend_remainder")
    entry, missing = service.create_entry(payload.values)
    if entry is None:
        return ActionResult(ok=False, message=f"缺少或无效字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="混配余料已登记，等待验收", entry=_detail(entry))


@router.post("/remainders/{remainder_id}/actions")
def remainder_action(remainder_id: int, payload: ActionPayload) -> ActionResult:
    service = service_for("blend_remainder")
    entry, message = service.run_action(remainder_id, payload.action.strip(), payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=_detail(entry) if entry else None)


@router.post("/plans/{plan_id}/actions")
def plan_action(plan_id: int, payload: ActionPayload) -> ActionResult:
    service = service_for("refill_plan")
    entry, message = service.run_action(plan_id, payload.action.strip(), payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/work-orders")
def create_work_order(payload: EntryPayload) -> ActionResult:
    """从已接受方案排活：净重与瓶型直接取方案，避免二次录入走样。"""
    values = dict(payload.values)
    plan_id = values.get("关联改灌方案")
    if plan_id in (None, ""):
        return ActionResult(ok=False, message="请选择已接受的改灌方案")
    plan = store.find("refill_plan", int(plan_id))
    if plan is None:
        return ActionResult(ok=False, message=f"改灌方案 {plan_id} 不存在")
    values.setdefault("瓶型规格", plan.get("瓶型规格"))
    values.setdefault("灌装量", f"{to_grams(plan.get('单瓶净重克数')):g}g")
    values.setdefault("封口方式", "铝箔感应封口+旋盖")
    values.setdefault("关联调配批次", plan.get("关联调配批次"))
    values.setdefault("负责人", "产线长-周工")
    service = service_for("filling_line")
    entry, missing = service.create_entry(values)
    if entry is None:
        return ActionResult(ok=False, message=f"缺少或无效字段：{'、'.join(missing)}")
    return ActionResult(
        ok=True,
        message=(
            f"已按方案 {plan_id} 排入{entry.get('适用产线')}，"
            f"上机次序第{entry.get('上机次序')}序，领料 {entry.get('领料净重克数')} 克"
        ),
        entry=entry,
    )


@router.post("/work-orders/{order_id}/actions")
def work_order_action(order_id: int, payload: ActionPayload) -> ActionResult:
    service = service_for("filling_line")
    entry, message = service.run_action(order_id, payload.action.strip(), payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/work-orders/{order_id}")
def work_order_detail(order_id: int) -> dict[str, Any]:
    order = store.find("filling_line", order_id)
    if order is None or order.get("关联改灌方案") in (None, ""):
        raise HTTPException(status_code=404, detail=f"改灌工单 {order_id} 不存在")
    plan = plan_for_order(order)
    return {"order": order, "plan": plan}


@router.get("/summary/{remainder_id}")
def remainder_summary(remainder_id: int) -> dict[str, Any]:
    """小结：实际排成瓶数、已用净重、剩余可安排重量。"""
    remainder = store.find("blend_remainder", remainder_id)
    if remainder is None:
        raise HTTPException(status_code=404, detail=f"混配余料 {remainder_id} 不存在")
    orders = _orders(remainder_id)
    bottles = sum(int(to_grams(o.get("完工瓶数"))) for o in orders)
    return {
        "确认可用克数": round(confirmed_grams(remainder), 3),
        "可再安排克数": round(available_grams(remainder), 3),
        "实际排成瓶数": bottles,
        "工单": orders,
    }
