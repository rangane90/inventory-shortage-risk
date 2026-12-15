from datetime import date

import pytest

from src.inventory import calculate, read_tables, run
from src.make_fixture import generate

DATE = date(2027, 1, 4)
DUE = "2027-01-08"
LATE = "2027-01-09"


def fixture(qtys=(12,), stocked=10, blocked=0):
    return {
        "sites": [{"site_id": "A"}, {"site_id": "B"}],
        "parts": [{"part_id": "P"}],
        "assemblies": [{"assembly_id": "X"}],
        "bom": [{"assembly_id": "X", "part_id": "P", "bom_version": "v1", "qty_per_assembly": "1",
                 "valid_from": "2027-01-01", "valid_to": ""}],
        "stock": [{"as_of_date": str(DATE), "site_id": "A", "part_id": "P", "on_hand_qty": str(stocked),
                   "blocked_qty": str(blocked), "safety_stock_qty": "5"}],
        "work_orders": [{"work_order_id": f"WO{i}", "line_id": "1", "site_id": "A", "assembly_id": "X",
                         "bom_version": "v1", "quantity": str(q), "need_date": DUE, "priority": str(i + 1)}
                        for i, q in enumerate(qtys)],
        "reservations": [], "po_schedule": [],
    }


def po(qty=3, eta=DUE, status="OPEN", site="A", received=0):
    return dict(po_id="PO", line_id="1", schedule_id="1", site_id=site, part_id="P",
                ordered_qty=str(qty), received_qty=str(received), status=status, eta=eta, confirmed="1")


@pytest.mark.parametrize("eta,short,late,recovery", [(DUE, 0, 0, ""), (LATE, 2, 2, LATE)])
def test_receipt_timing(eta, short, late, recovery):
    t = fixture()
    t["po_schedule"] = [po(eta=eta)]
    r = calculate(t, DATE)["component_allocation"][0]
    assert (r["on_time_short_qty"], r["late_qty"], r["recovery_date"]) == (short, late, recovery)


def test_common_supply_not_double_counted_and_tie_break_is_stable():
    t = fixture((6, 7))
    t["work_orders"][1]["priority"] = "1"
    t["work_orders"].reverse()
    rows = calculate(t, DATE)["component_allocation"]
    assert [(r["work_order_id"], r["on_time_short_qty"]) for r in rows] == [("WO0", 0), ("WO1", 3)]


def test_linked_reservation_not_double_counted():
    t = fixture((8,))
    t["reservations"] = [dict(reservation_id="R", status="ACTIVE", site_id="A", part_id="P",
                              quantity="4", work_order_id="WO0", line_id="1")]
    result = calculate(t, DATE)
    r = result["component_allocation"][0]
    assert (r["on_time_qty"], r["reserved_qty"], r["on_time_short_qty"]) == (8, 4, 0)
    assert result["site_part_daily_balance"][-1]["closing_free_qty"] == 2


def test_exclude_blocked_and_cancelled():
    t = fixture((8,), blocked=4)
    t["po_schedule"] = [po(qty=9, status="CANCELLED")]
    result = calculate(t, DATE)
    assert result["component_allocation"][0]["on_time_short_qty"] == 2
    assert result["exceptions"][0]["reason"] == "PO status is not eligible"


def test_wrong_site_cannot_cover_demand():
    t = fixture()
    t["po_schedule"] = [po(qty=14, site="B")]
    assert calculate(t, DATE)["component_allocation"][0]["on_time_short_qty"] == 2


def test_count_only_remaining_po_and_keep_overdue_fifo():
    t = fixture((12, 4))
    t["work_orders"][1]["need_date"] = LATE
    t["po_schedule"] = [po(qty=6, eta=LATE, status="PART_RECEIVED", received=3)]
    result = calculate(t, DATE)
    first, second = result["component_allocation"]
    assert (first["on_time_short_qty"], first["late_qty"], second["on_time_po_qty"]) == (2, 2, 1)
    assert sum(r["receipt_qty"] for r in result["site_part_daily_balance"]) == 3
    for row in result["site_part_daily_balance"]:
        assert row["opening_free_qty"] + row["receipt_qty"] - row["allocated_shared_qty"] == row["closing_free_qty"]


def test_external_hold_and_missing_snapshot():
    t = fixture((10,))
    t["reservations"] = [dict(reservation_id="R", status="ACTIVE", site_id="A", part_id="P",
                              quantity="4", work_order_id="", line_id="")]
    assert calculate(t, DATE)["component_allocation"][0]["on_time_short_qty"] == 4
    t["stock"][0]["as_of_date"] = "2027-01-03"
    assert calculate(t, DATE)["component_allocation"][0]["on_time_short_qty"] == 10


def test_safety_breach_not_a_shortage():
    r = calculate(fixture((8,)), DATE)
    assert r["site_part_daily_balance"][-1]["below_safety_stock"] == 1
    assert r["assembly_risk"][0]["recommendation"] == "Monitor"


def test_duplicate_snapshot_key_fails(tmp_path):
    generate(tmp_path)
    f = tmp_path / "stock.csv"
    f.write_text(f.read_text() + f.read_text().splitlines()[1] + "\n")
    with pytest.raises(ValueError, match="duplicate key"):
        read_tables(tmp_path)


def test_build_offline_demo(tmp_path):
    generate(tmp_path / "fixtures")
    r = run(tmp_path / "fixtures", tmp_path / "out", DATE)
    blocker = next(c for c in r["component_allocation"] if c["part_id"] == "PART-017" and c["site_id"] == "SITE-A")
    assert blocker["on_time_short_qty"] == 2 and blocker["recovery_date"] == "2027-01-22"
    assert r["exceptions"][0]["record_id"] == "PO-035/1/1"
    html = (tmp_path / "out/dashboard.html").read_text()
    assert "__DATA__" not in html and "PO-017/1/1" in html


def test_distinct_order_and_po_composite_keys_keep_separators_unambiguous():
    t = fixture((2, 1), stocked=0)
    t["work_orders"][0].update(work_order_id="A/B", line_id="C")
    t["work_orders"][1].update(work_order_id="A", line_id="B/C")
    p, q = po(qty=1), po(qty=1)
    p.update(po_id="PO/A", line_id="B")
    q.update(po_id="PO", line_id="A/B")
    t["po_schedule"] = [p, q]
    result = calculate(t, DATE)
    assert {x["demand_key"] for x in result["assembly_risk"]} == {"A%2FB/C", "A/B%2FC"}
    assert "PO%2FA/B/1 × 1; PO/A%2FB/1 × 1" == result["component_allocation"][0]["po_sources"]


def test_rejects_duplicate_column_header_even_without_rows(tmp_path):
    generate(tmp_path)
    f = tmp_path / "stock.csv"
    f.write_text(f.read_text().splitlines()[0] + ",site_id\n")
    with pytest.raises(ValueError, match="schema mismatch"):
        read_tables(tmp_path)


def test_validate_all_bom_ranges_and_require_extended_iso_days():
    t = fixture(())
    t["bom"][0]["valid_to"] = "2026-12-31"
    with pytest.raises(ValueError, match="end precedes start"):
        calculate(t, DATE)
    t["bom"][0]["valid_to"] = ""
    t["bom"][0]["valid_from"] = "20270101"
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        calculate(t, DATE)
