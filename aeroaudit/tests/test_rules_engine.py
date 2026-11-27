from datetime import date

import pytest

from extractor import GroundedField, MaintenanceLogExtraction
from rules_engine import _parse_date, _parse_decimal, evaluate_cars_compliance

RULES = {
    "max_hours_since_100hr_inspection": 100.0,
    "max_days_since_elt_test": 365,
    "valid_ame_prefixes": ["M1", "M2", "E", "S"],
}
AUDIT = "2026-11-20"


def gf(v):
    return GroundedField(value=v, exact_quote=f"quote for {v}" if v is not None else None)


def make(hours="4820.5", last100="4770.0", elt="2026-03-15", ame="M2-88421", work="Did work", audit=AUDIT):
    return MaintenanceLogExtraction(
        aircraft_reg=gf("C-GABC"),
        audit_date=gf(audit),
        current_airframe_hours=gf(hours),
        last_100hr_inspection_hours=gf(last100),
        last_elt_test_date=gf(elt),
        ame_license=gf(ame),
        work_performed=gf(work),
    )


def check(result, name):
    return next(f for f in result["findings"] if f["check"].startswith(name))


# --- parsing helpers --------------------------------------------------------
@pytest.mark.parametrize("raw,expected", [
    ("4820.5", "4820.5"), ("  125 ", "125"), ("hours: -3.25", "-3.25"),
    ("(blank)", None), (None, None), ("", None), ("no digits", None),
])
def test_parse_decimal(raw, expected):
    result = _parse_decimal(raw)
    assert (str(result) if result is not None else None) == expected


def test_parse_date_variants():
    assert _parse_date("2026-11-20") == date(2026, 11, 20)
    assert _parse_date("Date: 2026-01-05 (checked)") == date(2026, 1, 5)
    assert _parse_date("2026-13-40") is None
    assert _parse_date(None) is None


# --- 100-hour rule ----------------------------------------------------------
def test_100hr_exactly_at_limit_passes():
    r = evaluate_cars_compliance(make(hours="4870.0", last100="4770.0"), RULES)
    assert check(r, "100-Hour")["status"] == "PASS"


def test_100hr_just_over_limit_fails():
    r = evaluate_cars_compliance(make(hours="4870.1", last100="4770.0"), RULES)
    assert check(r, "100-Hour")["status"] == "FAIL"
    assert "100.1" in check(r, "100-Hour")["detail"]


def test_100hr_missing_hours_needs_info_and_hold():
    r = evaluate_cars_compliance(make(hours=None), RULES)
    assert check(r, "100-Hour")["status"] == "NEEDS_INFO"
    assert r["overall_status"].startswith("HOLD")
    assert any("airframe total time" in c for c in r["clarifications"])


# --- ELT rule ---------------------------------------------------------------
def test_elt_exactly_365_days_passes():
    r = evaluate_cars_compliance(make(elt="2025-11-20"), RULES)  # 365 days before audit
    assert check(r, "ELT")["status"] == "PASS"


def test_elt_366_days_fails():
    r = evaluate_cars_compliance(make(elt="2025-11-19"), RULES)
    assert check(r, "ELT")["status"] == "FAIL"


def test_elt_missing_needs_info():
    r = evaluate_cars_compliance(make(elt=None), RULES)
    assert check(r, "ELT")["status"] == "NEEDS_INFO"


def test_elt_uses_today_when_audit_date_missing(monkeypatch):
    r = evaluate_cars_compliance(make(elt="2020-01-01", audit=None), RULES)
    assert check(r, "ELT")["status"] == "FAIL"


# --- AME rule ---------------------------------------------------------------
@pytest.mark.parametrize("lic", ["M1-1", "m2-88421", "E-10291", "S-55"])
def test_valid_ame_prefixes_pass(lic):
    r = evaluate_cars_compliance(make(ame=lic), RULES)
    assert check(r, "AME")["status"] == "PASS"


@pytest.mark.parametrize("lic", ["X-1", "", None])
def test_invalid_or_missing_ame_fails(lic):
    r = evaluate_cars_compliance(make(ame=lic), RULES)
    assert check(r, "AME")["status"] == "FAIL"


# --- work performed ---------------------------------------------------------
def test_missing_work_performed_fails():
    r = evaluate_cars_compliance(make(work=None), RULES)
    assert check(r, "Work Performed")["status"] == "FAIL"


# --- overall precedence -----------------------------------------------------
def test_all_good_is_pass():
    assert evaluate_cars_compliance(make(), RULES)["overall_status"] == "PASS (COMPLIANT)"


def test_fail_outranks_needs_info():
    r = evaluate_cars_compliance(make(hours=None, ame="X-1"), RULES)
    assert r["overall_status"] == "FAIL (NON-COMPLIANT)"


def test_needs_info_without_fail_is_hold():
    r = evaluate_cars_compliance(make(hours=None), RULES)
    assert r["overall_status"] == "HOLD (MISSING VERIFIED DATA)"


def test_clarifications_match_failures_and_gaps():
    r = evaluate_cars_compliance(make(ame=None, elt=None), RULES)
    assert len(r["clarifications"]) == 2
