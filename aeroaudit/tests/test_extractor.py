from unittest import mock

import pytest

import extractor
from extractor import (
    EMPTY, GroundedField, MaintenanceLogExtraction, _fallback_regex_extract,
    _value_in_quote, _verify_quote, check_ollama, extract_maintenance_log,
)
from sample_data.sample_logs import SAMPLE_LOGS

COMPLIANT = SAMPLE_LOGS["Compliant Log"]


# --- quote verification (the "no quote, no fill" guarantee) -----------------
def test_valid_field_is_kept():
    f = GroundedField(value="4820.5", exact_quote="Current Airframe Total Time: 4820.5")
    out = _verify_quote(f, COMPLIANT)
    assert out.value == "4820.5"


def test_value_not_contained_in_its_quote_is_dropped():
    """Regression: a fabricated value paired with a real quote used to be accepted."""
    f = GroundedField(value="9999.9", exact_quote="Current Airframe Total Time: 4820.5")
    assert _verify_quote(f, COMPLIANT) == EMPTY


def test_quote_not_present_in_log_is_dropped():
    f = GroundedField(value="4820.5", exact_quote="Current Airframe Total Time: 4820.5 hours")
    assert _verify_quote(f, COMPLIANT) == EMPTY


@pytest.mark.parametrize("value,quote", [(None, "x"), ("4820.5", None), ("", "Current Airframe Total Time: 4820.5"), ("   ", "Current Airframe Total Time: 4820.5")])
def test_missing_or_blank_components_are_dropped(value, quote):
    assert _verify_quote(GroundedField(value=value, exact_quote=quote), COMPLIANT) == EMPTY


@pytest.mark.parametrize("value,quote,expected", [
    ("4820.5", "Current Airframe Total Time: 4820.5", True),
    ("482", "Current Airframe Total Time: 4820.5", False),   # digit prefix of a longer number
    ("20.5", "Current Airframe Total Time: 4820.5", False),  # digit suffix of a longer number
    ("Oil change completed.", "Work Performed: Oil change completed.", True),
])
def test_value_in_quote_is_token_bounded(value, quote, expected):
    assert _value_in_quote(value, quote) is expected


# --- regex fallback ----------------------------------------------------------
def test_fallback_extracts_compliant_sample():
    out = _fallback_regex_extract(COMPLIANT)
    assert out.aircraft_reg.value == "C-GABC"
    assert out.current_airframe_hours.value == "4820.5"
    assert out.last_100hr_inspection_hours.value == "4770.0"
    assert out.ame_license.value == "M2-88421"
    assert out.work_performed.value.startswith("Replaced main gear")


def test_fallback_treats_placeholders_as_missing():
    out = _fallback_regex_extract(SAMPLE_LOGS["Blank Fields Log (Missing Data)"])
    assert out.current_airframe_hours.value is None   # "(blank)"
    assert out.last_elt_test_date.value is None       # "NONE"
    assert out.work_performed.value is None           # empty after colon


def test_fallback_blank_label_does_not_capture_next_line():
    """Regression: `\\s*` used to let a blank 'Work Performed:' capture the next line."""
    raw = "Aircraft Registration: C-GABC\nWork Performed:\nAudit Date: 2026-11-20"
    out = _fallback_regex_extract(raw)
    assert out.work_performed.value is None
    assert out.aircraft_reg.value == "C-GABC"


def test_fallback_blank_registration_does_not_capture_next_line():
    raw = "Aircraft Registration:\nAudit Date: 2026-11-20"
    assert _fallback_regex_extract(raw).aircraft_reg.value is None


def test_fallback_every_value_is_a_substring_of_its_quote():
    out = _fallback_regex_extract(COMPLIANT).model_dump()
    for name, field in out.items():
        if field["value"]:
            assert field["value"] in field["exact_quote"], name


# --- Ollama path (mocked; no server needed) ---------------------------------
def _ollama_response(payload: MaintenanceLogExtraction):
    resp = mock.MagicMock()
    resp.message.content = payload.model_dump_json()
    return resp


def _grounded_payload(**overrides):
    base = dict(
        aircraft_reg=GroundedField(value="C-GABC", exact_quote="Aircraft Registration: C-GABC"),
        audit_date=GroundedField(value="2026-11-20", exact_quote="Audit Date: 2026-11-20"),
        current_airframe_hours=GroundedField(value="4820.5", exact_quote="Current Airframe Total Time: 4820.5"),
        last_100hr_inspection_hours=GroundedField(value="4770.0", exact_quote="Last 100-Hour Inspection Completed At: 4770.0"),
        last_elt_test_date=GroundedField(value="2026-03-15", exact_quote="Last ELT Operational/Bench Test Date: 2026-03-15"),
        ame_license=GroundedField(value="M2-88421", exact_quote="AME License: M2-88421"),
        work_performed=GroundedField(value="Replaced main gear brake pads per AMM 32-42-00.", exact_quote="Work Performed: Replaced main gear brake pads per AMM 32-42-00."),
    )
    base.update(overrides)
    return MaintenanceLogExtraction(**base)


def test_ollama_success_path_keeps_grounded_values():
    with mock.patch.object(extractor, "Client") as C:
        C.return_value.chat.return_value = _ollama_response(_grounded_payload())
        out, mode = extract_maintenance_log(COMPLIANT, model="qwen2.5:7b", host="http://h")
    assert mode == "ollama_local (qwen2.5:7b)"
    assert out.current_airframe_hours.value == "4820.5"
    C.assert_called_once_with(host="http://h")


def test_ollama_hallucinated_number_is_dropped():
    """Regression: model invents 9999.0 but attaches a real quote."""
    payload = _grounded_payload(current_airframe_hours=GroundedField(
        value="9999.0", exact_quote="Current Airframe Total Time: 4820.5"))
    with mock.patch.object(extractor, "Client") as C:
        C.return_value.chat.return_value = _ollama_response(payload)
        out, mode = extract_maintenance_log(COMPLIANT)
    assert mode.startswith("ollama_local")
    assert out.current_airframe_hours.value is None
    assert out.current_airframe_hours.exact_quote is None


def test_ollama_invented_quote_is_dropped():
    payload = _grounded_payload(ame_license=GroundedField(value="M1-00000", exact_quote="AME License: M1-00000"))
    with mock.patch.object(extractor, "Client") as C:
        C.return_value.chat.return_value = _ollama_response(payload)
        out, _ = extract_maintenance_log(COMPLIANT)
    assert out.ame_license.value is None


def test_ollama_connection_error_falls_back_to_regex():
    with mock.patch.object(extractor, "Client") as C:
        C.return_value.chat.side_effect = ConnectionError("refused")
        out, mode = extract_maintenance_log(COMPLIANT)
    assert mode == "fallback_regex (ConnectionError)"
    assert out.aircraft_reg.value == "C-GABC"


def test_malformed_model_json_falls_back_to_regex():
    resp = mock.MagicMock()
    resp.message.content = "not json at all"
    with mock.patch.object(extractor, "Client") as C:
        C.return_value.chat.return_value = resp
        _, mode = extract_maintenance_log(COMPLIANT)
    assert mode.startswith("fallback_regex")


def test_missing_sdk_uses_fallback(monkeypatch):
    monkeypatch.setattr(extractor, "Client", None)
    out, mode = extract_maintenance_log(COMPLIANT)
    assert mode == "fallback_regex (ollama SDK not installed)"
    assert out.aircraft_reg.value == "C-GABC"


def test_system_prompt_treats_log_as_untrusted():
    assert "untrusted data" in extractor.SYSTEM_PROMPT


# --- Ollama status check -----------------------------------------------------
class _Model:
    def __init__(self, name):
        self.model = name


def _listing(*names):
    lst = mock.MagicMock()
    lst.models = [_Model(n) for n in names]
    return lst


def test_check_ollama_online_with_model():
    with mock.patch.object(extractor, "Client") as C:
        C.return_value.list.return_value = _listing("qwen2.5:7b")
        ok, msg = check_ollama("http://h", "qwen2.5:7b")
    assert ok and "ready" in msg


def test_check_ollama_untagged_name_matches_latest():
    with mock.patch.object(extractor, "Client") as C:
        C.return_value.list.return_value = _listing("llama3:latest")
        ok, _ = check_ollama("http://h", "llama3")
    assert ok


def test_check_ollama_model_missing():
    with mock.patch.object(extractor, "Client") as C:
        C.return_value.list.return_value = _listing("llama3:latest")
        ok, msg = check_ollama("http://h", "qwen2.5:7b")
    assert not ok and "not pulled" in msg


def test_check_ollama_offline():
    with mock.patch.object(extractor, "Client") as C:
        C.return_value.list.side_effect = ConnectionError()
        ok, msg = check_ollama("http://h", "qwen2.5:7b")
    assert not ok and "offline" in msg
