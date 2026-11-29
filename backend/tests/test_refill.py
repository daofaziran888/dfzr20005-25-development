"""余料改灌领域测试：余料验收、待排组合、克数防重复占用和工单释放。"""
from __future__ import annotations

import pytest

from app.services import service_for
from app.services.blend_remainder import (
    available_grams,
    confirmed_grams,
)
from app.services.refill_plan import generate_candidates
from app.store import store


@pytest.fixture()
def remainder():
    """每个用例独立建一条余料，避免共享示例数据被前序用例改动。"""
    svc = service_for("blend_remainder")
    entry, missing = svc.create_entry({
        "罐体编号": "T-B01", "关联调配批次": 1,
        "剩余毛重克数": 3000, "换桶损耗克数": 100,
        "交回凭据克数": 500, "交回产线": "乙线",
        "登记编号": "REMI-TEST", "负责人": "班长-何工",
    })
    assert entry is not None, missing
    return entry


def plans_for(remainder_id):
    return [
        row for row in store.rows("refill_plan")
        if str(row.get("关联混配余料")) == str(remainder_id)
    ]


class TestRemainderVerification:
    def test_new_remainder_stays_pending(self, remainder):
        assert remainder["status"] == "待核"
        assert remainder["余料验收状态"] == "待验收"
        assert remainder["交回状态"] == "待验收"
        assert available_grams(remainder) == 0

    def test_pending_remainder_has_no_candidates(self, remainder):
        assert generate_candidates(remainder) == []
        assert plans_for(remainder["id"]) == []

    def test_confirmed_grams_deduct_loss_and_pending_return(self, remainder):
        svc = service_for("blend_remainder")
        entry, _ = svc.run_action(remainder["id"], "验收余料")
        # 3000 - 100 = 2900；交回 500 还没验收不计入
        assert confirmed_grams(entry) == 2900
        assert entry["status"] == "可用"
        assert entry["交回状态"] == "待验收"

    def test_verifying_return_adds_grams(self, remainder):
        svc = service_for("blend_remainder")
        svc.run_action(remainder["id"], "验收余料")
        entry, _ = svc.run_action(remainder["id"], "验收交回")
        assert confirmed_grams(entry) == 3400

    def test_loss_cannot_exceed_gross(self):
        svc = service_for("blend_remainder")
        entry, missing = svc.create_entry({
            "罐体编号": "T-BAD", "关联调配批次": 1,
            "剩余毛重克数": 100, "换桶损耗克数": 100,
        })
        assert entry is None
        assert "换桶损耗" in missing[0]


class TestCandidatePlans:
    def test_candidates_only_on_available_lines(self, remainder):
        svc = service_for("blend_remainder")
        svc.run_action(remainder["id"], "验收余料")
        created = generate_candidates(remainder)
        lines = {plan["适用产线"] for plan in created}
        assert lines == {"甲线", "乙线"}
        # 丙线停机不参与
        assert "丙线" not in lines

    def test_candidate_grams_capped_by_available(self, remainder):
        svc = service_for("blend_remainder")
        svc.run_action(remainder["id"], "验收余料")
        created = {plan["适用产线"]: plan for plan in generate_candidates(remainder)}
        # 甲线 250g 单班 40 瓶，但只有 2900 克 -> 11 瓶 2750 克
        assert created["甲线"]["计划瓶数"] == 11
        assert created["甲线"]["计划克数"] == 2750
        # 乙线 500g -> 5 瓶 2500 克
        assert created["乙线"]["计划瓶数"] == 5
        assert created["乙线"]["计划克数"] == 2500


class TestNoDoubleBooking:
    def test_cannot_accept_more_than_available(self, remainder):
        svc = service_for("blend_remainder")
        svc.run_action(remainder["id"], "验收余料")
        created = {plan["适用产线"]: plan for plan in generate_candidates(remainder)}
        plan_svc = service_for("refill_plan")
        ok, _ = plan_svc.accept_plan(created["甲线"]["id"])
        assert ok is not None
        # 剩余 150 克，再要 500 克应被拒绝
        entry, message = plan_svc.accept_plan(created["乙线"]["id"], {"计划瓶数": 1})
        assert entry is None
        assert "不足方案所需" in message

    def test_accepted_plan_reserves_grams(self, remainder):
        svc = service_for("blend_remainder")
        svc.run_action(remainder["id"], "验收余料")
        created = {plan["适用产线"]: plan for plan in generate_candidates(remainder)}
        service_for("refill_plan").accept_plan(created["甲线"]["id"])
        assert available_grams(remainder) == 150


class TestWorkOrderLifecycle:
    def _prepare(self, remainder):
        svc = service_for("blend_remainder")
        svc.run_action(remainder["id"], "验收余料")
        svc.run_action(remainder["id"], "验收交回")
        created = {plan["适用产线"]: plan for plan in generate_candidates(remainder)}
        plan_svc = service_for("refill_plan")
        # 确认可用 3400 克，甲线取 11 瓶 2750 克，乙线 1 瓶 500 克，余 150 克
        plan_svc.accept_plan(created["甲线"]["id"], {"计划瓶数": 11})
        plan_svc.accept_plan(created["乙线"]["id"], {"计划瓶数": 1})
        return created

    def test_schedule_carries_plan_weight_and_sequence(self, remainder):
        created = self._prepare(remainder)
        fill_svc = service_for("filling_line")
        order, missing = fill_svc.create_entry({"关联改灌方案": created["甲线"]["id"]})
        assert order is not None, missing
        assert order["status"] == "待开工"
        assert order["领料净重克数"] == 2750
        assert order["计划瓶数"] == 11
        assert order["瓶型规格"] == "250g圆肩玻璃瓶"
        assert isinstance(order["上机次序"], int) and order["上机次序"] >= 1

    def test_same_plan_cannot_schedule_twice(self, remainder):
        created = self._prepare(remainder)
        fill_svc = service_for("filling_line")
        fill_svc.create_entry({"关联改灌方案": created["甲线"]["id"]})
        order, missing = fill_svc.create_entry({"关联改灌方案": created["甲线"]["id"]})
        assert order is None
        assert "不能重复排产" in missing[0]

    def test_started_order_keeps_issued_weight_and_cannot_close(self, remainder):
        created = self._prepare(remainder)
        fill_svc = service_for("filling_line")
        order, _ = fill_svc.create_entry({"关联改灌方案": created["甲线"]["id"]})
        entry, _ = fill_svc.run_action(order["id"], "开工灌装")
        assert entry["领料净重克数"] == 2750
        closed, message = fill_svc.run_action(order["id"], "关闭工单")
        assert closed is None
        assert "保留原领料量" in message

    def test_close_pending_order_releases_grams(self, remainder):
        created = self._prepare(remainder)
        fill_svc = service_for("filling_line")
        fill_svc.create_entry({"关联改灌方案": created["甲线"]["id"]})
        order, _ = fill_svc.create_entry({"关联改灌方案": created["乙线"]["id"]})
        before = available_grams(remainder)
        assert before == 150
        closed, _ = fill_svc.run_action(order["id"], "关闭工单")
        assert closed["status"] == "已关闭"
        # 释放 500 克后，可再安排回到 650
        assert available_grams(remainder) == 650
        plan = store.find("refill_plan", created["乙线"]["id"])
        assert plan["status"] == "待排"

    def test_completion_returns_bottles_and_remainder(self, remainder):
        created = self._prepare(remainder)
        fill_svc = service_for("filling_line")
        order, _ = fill_svc.create_entry({"关联改灌方案": created["甲线"]["id"]})
        fill_svc.run_action(order["id"], "开工灌装")
        entry, message = fill_svc.run_action(
            order["id"], "确认完工", {"完工瓶数": 11, "完工剩余克数": 0}
        )
        assert entry is not None, message
        assert entry["完工瓶数"] == 11
        assert entry["完工剩余克数"] == 0
        assert f"上机次序 {entry['上机次序']}" in message
        assert "11 瓶" in message
        # 甲线实际消耗 2750，乙线预留 500，剩余 150
        assert available_grams(remainder) == 150

    def test_completion_cannot_exceed_issued_weight(self, remainder):
        created = self._prepare(remainder)
        fill_svc = service_for("filling_line")
        order, _ = fill_svc.create_entry({"关联改灌方案": created["甲线"]["id"]})
        fill_svc.run_action(order["id"], "开工灌装")
        entry, message = fill_svc.run_action(
            order["id"], "确认完工", {"完工瓶数": 12, "完工剩余克数": 0}
        )
        assert entry is None
        assert "超过原领料量" in message


class TestSeedRemainder:
    def test_seed_remainder_is_verifiable(self):
        seed = store.find("blend_remainder", 1)
        assert seed is not None
        svc = service_for("blend_remainder")
        assert confirmed_grams(seed) == 2900
        entry, _ = svc.run_action(seed["id"], "验收交回")
        assert entry["交回状态"] == "已验收"
        assert confirmed_grams(entry) == 3400


class TestLegacyActionsBlocked:
    def test_refill_order_rejects_legacy_actions(self, remainder):
        svc = service_for("blend_remainder")
        svc.run_action(remainder["id"], "验收余料")
        svc.run_action(remainder["id"], "验收交回")
        created = {plan["适用产线"]: plan for plan in generate_candidates(remainder)}
        service_for("refill_plan").accept_plan(created["甲线"]["id"], {"计划瓶数": 1})
        fill_svc = service_for("filling_line")
        order, _ = fill_svc.create_entry({"关联改灌方案": created["甲线"]["id"]})
        blocked, message = fill_svc.run_action(order["id"], "确认灌装")
        assert blocked is None
        assert "余料改灌工单" in message


class TestLineAvailability:
    def test_stopped_line_cannot_accept_plan(self, remainder):
        svc = service_for("blend_remainder")
        svc.run_action(remainder["id"], "验收余料")
        created = {plan["适用产线"]: plan for plan in generate_candidates(remainder)}
        line = next(
            row for row in store.rows("production_line")
            if row["产线名称"] == created["乙线"]["适用产线"]
        )
        line["status"] = "停机"
        try:
            entry, message = service_for("refill_plan").accept_plan(created["乙线"]["id"])
            assert entry is None
            assert "停机" in message or "不再适用" in message
        finally:
            line["status"] = "可用"
