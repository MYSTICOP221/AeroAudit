from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from extractor import MaintenanceLogExtraction


def _parse_decimal(val: str | None) -> Decimal | None:
    if not val:
        return None
    m = re.search(r"[-+]?\d+(?:\.\d+)?", val.strip())
    if not m:
        return None
    try:
        return Decimal(m.group(0))
    except InvalidOperation:
        return None


def _parse_date(val: str | None) -> date | None:
    if not val:
        return None
    m = re.search(r"\d{4}-\d{2}-\d{2}", val.strip())
    if not m:
        return None
    try:
        return date.fromisoformat(m.group(0))
    except ValueError:
        return None


def evaluate_cars_compliance(
    extraction: MaintenanceLogExtraction,
    rules: dict[str, Any],
) -> dict[str, Any]:
    """Deterministic CARs rule evaluation using Decimal & date arithmetic."""
    findings: list[dict[str, str]] = []
    clarifications: list[str] = []

    max_100hr = Decimal(str(rules.get("max_hours_since_100hr_inspection", 100.0)))
    max_elt_days = int(rules.get("max_days_since_elt_test", 365))
    valid_prefixes = tuple(p.upper() for p in rules.get("valid_ame_prefixes", ["M1", "M2", "E", "S"]))

    curr_hrs = _parse_decimal(extraction.current_airframe_hours.value)
    last_100_hrs = _parse_decimal(extraction.last_100hr_inspection_hours.value)
    audit_dt = _parse_date(extraction.audit_date.value) or date.today()
    elt_dt = _parse_date(extraction.last_elt_test_date.value)
    ame_lic = (extraction.ame_license.value or "").strip().upper()

    # 1. 100-Hour / Inspection Interval Check
    if curr_hrs is not None and last_100_hrs is not None:
        delta_hrs = curr_hrs - last_100_hrs
        status = "FAIL" if delta_hrs > max_100hr else "PASS"
        findings.append({
            "check": "100-Hour Inspection Interval (CAR 605 / Std 625)",
            "status": status,
            "detail": f"Elapsed {delta_hrs} hrs since last 100-hr inspection (limit: {max_100hr} hrs)."
        })
    else:
        findings.append({
            "check": "100-Hour Inspection Interval (CAR 605 / Std 625)",
            "status": "NEEDS_INFO",
            "detail": "Missing verified current airframe hours or last 100-hr inspection hours."
        })
        clarifications.append("Confirm exact current airframe total time and last 100-hr inspection hours from the logbook.")

    # 2. ELT Test Recency Check
    if elt_dt is not None:
        days_since_elt = (audit_dt - elt_dt).days
        status = "FAIL" if days_since_elt > max_elt_days else "PASS"
        findings.append({
            "check": "ELT Operational/Bench Recency",
            "status": status,
            "detail": f"ELT test was {days_since_elt} days ago on {elt_dt.isoformat()} (max: {max_elt_days} days)."
        })
    else:
        findings.append({
            "check": "ELT Operational/Bench Recency",
            "status": "NEEDS_INFO",
            "detail": "Missing verified last ELT test date."
        })
        clarifications.append("Provide the verified date of the most recent ELT operational/bench test.")

    # 3. AME License / Maintenance Release Sign-Off Check
    has_valid_prefix = any(ame_lic.startswith(prefix) for prefix in valid_prefixes)
    if ame_lic and has_valid_prefix:
        findings.append({
            "check": "AME Release License Format (CAR 571)",
            "status": "PASS",
            "detail": f"AME license '{ame_lic}' matches expected Transport Canada category prefix."
        })
    else:
        findings.append({
            "check": "AME Release License Format (CAR 571)",
            "status": "FAIL",
            "detail": f"Missing or invalid AME license ({extraction.ame_license.value or 'None'})."
        })
        clarifications.append("Verify the certifying Aircraft Maintenance Engineer's (AME) license number and category.")

    # 4. Work Performed Presence Check
    if extraction.work_performed.value:
        findings.append({
            "check": "Work Performed Description",
            "status": "PASS",
            "detail": "Maintenance work description recorded."
        })
    else:
        findings.append({
            "check": "Work Performed Description",
            "status": "FAIL",
            "detail": "No grounded work description found in entry."
        })
        clarifications.append("Enter the specific maintenance action performed prior to release.")

    statuses = {f["status"] for f in findings}
    if "FAIL" in statuses:
        overall_status = "FAIL (NON-COMPLIANT)"
    elif "NEEDS_INFO" in statuses:
        overall_status = "HOLD (MISSING VERIFIED DATA)"
    else:
        overall_status = "PASS (COMPLIANT)"

    return {
        "overall_status": overall_status,
        "findings": findings,
        "clarifications": clarifications,
    }


if __name__ == "__main__":
    import json
    from pathlib import Path
    from extractor import extract_maintenance_log
    from sample_data.sample_logs import SAMPLE_LOGS

    rules = json.loads(Path("sample_data/cars_rules.json").read_text(encoding="utf-8"))
    ext, mode = extract_maintenance_log(SAMPLE_LOGS["Violation Log (Overdue 100-Hr + Missing AME)"])
    result = evaluate_cars_compliance(ext, rules)
    print("Extractor Mode:", mode)
    print(json.dumps(result, indent=2))