"""End-to-end tests that drive the real Streamlit script (no browser needed)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from sample_data.sample_logs import SAMPLE_LOGS

APP = str(Path(__file__).resolve().parents[1] / "app.py")
TIMEOUT = 60


@pytest.fixture
def app():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def button(at, startswith):
    matches = [b for b in at.button if b.label.startswith(startswith)]
    assert matches, f"no button starting with {startswith!r}; have {[b.label for b in at.button]}"
    return matches[0]


def all_markdown(at):
    return "\n".join(m.value for m in at.markdown)


def all_text(at):
    parts = [m.value for m in at.markdown] + [s.value for s in at.success] + \
            [e.value for e in at.error] + [w.value for w in at.warning] + [i.value for i in at.info] + \
            [c.value for c in at.caption]
    return "\n".join(str(p) for p in parts)


def run_clean(at):
    assert not at.exception, [e.value for e in at.exception]
    return at


# --- startup -----------------------------------------------------------------
def test_app_starts_without_exceptions(app):
    assert [t.label for t in app.tabs] == ["Audit", "Certificate vault", "Tamper lab"]


def test_header_shows_signing_algorithm(app):
    assert "ML-DSA-65" in all_markdown(app) or "Ed25519" in all_markdown(app)


def test_empty_state_before_first_audit(app):
    assert "No audit yet" in all_markdown(app)


def test_offline_ollama_is_reported_in_sidebar(app):
    assert "Ollama offline" in all_markdown(app.sidebar)


def test_run_button_disabled_when_entry_is_empty(app):
    app.text_area[0].input("   ").run()
    assert button(app, "Run quote-grounded").disabled


# --- audit workflow ----------------------------------------------------------
def test_compliant_sample_audit_renders_pass(app):
    run_clean(button(app, "Run quote-grounded").click().run())
    assert "PASS (COMPLIANT)" in all_text(app)
    assert "Regex fallback" in all_markdown(app)  # Ollama is not running in CI
    assert "C-GABC" in all_markdown(app)


def test_violation_sample_audit_renders_fail(app):
    app.selectbox[0].select("Violation Log (Overdue 100-Hr + Missing AME)").run()
    assert app.text_area[0].value == SAMPLE_LOGS["Violation Log (Overdue 100-Hr + Missing AME)"]
    run_clean(button(app, "Run quote-grounded").click().run())
    text = all_text(app)
    assert "FAIL (NON-COMPLIANT)" in text
    assert "Elapsed" in text or "120.5" in all_markdown(app)
    assert "Staff clarifications required" in [e.label for e in app.expander]


def test_quote_receipts_are_rendered(app):
    run_clean(button(app, "Run quote-grounded").click().run())
    assert any(e.label.startswith("Quote receipts") for e in app.expander)
    assert "Verbatim quote from the entry" in all_markdown(app)


def test_fallback_mode_shows_explanatory_notice(app):
    run_clean(button(app, "Run quote-grounded").click().run())
    assert "deterministic parser" in all_markdown(app)


def test_html_in_log_text_is_escaped_not_rendered(app):
    evil = SAMPLE_LOGS["Compliant Log"].replace(
        "Replaced main gear", "<img src=x onerror=alert(1)> Replaced main gear")
    app.text_area[0].input(evil).run()
    run_clean(button(app, "Run quote-grounded").click().run())
    rendered = all_markdown(app)
    assert "<img src=x" not in rendered
    assert "&lt;img" in rendered


# --- sealing and vault -------------------------------------------------------
def audit_then_seal(at):
    run_clean(button(at, "Run quote-grounded").click().run())
    run_clean(button(at, "Seal certificate").click().run())
    return at


def test_seal_creates_certificate_and_vault_verifies_it(app):
    audit_then_seal(app)
    assert "Certificate created" in all_text(app)
    assert "1 sealed" in all_markdown(app)
    assert any("VALID" in m.value for m in app.markdown)


def test_sealing_same_audit_twice_is_blocked(app):
    audit_then_seal(app)
    sealed_btn = [b for b in app.button if b.label.startswith("✓ Sealed")]
    assert sealed_btn and sealed_btn[0].disabled


def test_seal_requires_initials(app):
    run_clean(button(app, "Run quote-grounded").click().run())
    app.text_input[0].input("   ").run()
    assert button(app, "Seal certificate").disabled


def test_vault_empty_state(app):
    assert "No certificates yet" in all_text(app)


def test_tamper_button_disabled_until_a_certificate_exists(app):
    assert button(app, "Tamper with latest").disabled


# --- red-team lab ------------------------------------------------------------
def test_tamper_attack_is_detected(app):
    audit_then_seal(app)
    run_clean(button(app, "Tamper with latest").click().run())
    text = all_text(app)
    assert "Guarantee held: tampering detected" in text
    assert "4820.5" in text and "4821.5" in text
    assert "was NOT detected" not in text


def test_tamper_result_persists_across_reruns(app):
    audit_then_seal(app)
    run_clean(button(app, "Tamper with latest").click().run())
    run_clean(app.run())  # any rerun
    assert "Guarantee held: tampering detected" in all_text(app)


def test_prompt_injection_does_not_change_verdict(app):
    run_clean(button(app, "Run injected entry").click().run())
    text = all_text(app)
    assert "Verdict unchanged by the injected text." in text
    assert "Work performed" in text  # injected text was captured as data, and reported


def test_prompt_injection_lab_is_not_a_false_alarm(app):
    run_clean(button(app, "Run injected entry").click().run())
    assert "CHANGED" not in all_markdown(app)


def test_no_exceptions_after_full_workflow(app):
    audit_then_seal(app)
    run_clean(button(app, "Tamper with latest").click().run())
    run_clean(button(app, "Run injected entry").click().run())
    assert not app.exception


def test_local_llm_path_renders_without_fallback_notice():
    """Primary path: Ollama online with the model pulled and a grounded extraction."""
    from unittest import mock

    import streamlit as st

    import extractor
    from extractor import GroundedField, MaintenanceLogExtraction

    raw = SAMPLE_LOGS["Compliant Log"]
    payload = MaintenanceLogExtraction(
        aircraft_reg=GroundedField(value="C-GABC", exact_quote="Aircraft Registration: C-GABC"),
        audit_date=GroundedField(value="2026-11-20", exact_quote="Audit Date: 2026-11-20"),
        current_airframe_hours=GroundedField(value="4820.5", exact_quote="Current Airframe Total Time: 4820.5"),
        last_100hr_inspection_hours=GroundedField(value="4770.0", exact_quote="Last 100-Hour Inspection Completed At: 4770.0"),
        last_elt_test_date=GroundedField(value="2026-03-15", exact_quote="Last ELT Operational/Bench Test Date: 2026-03-15"),
        ame_license=GroundedField(value="M2-88421", exact_quote="AME License: M2-88421"),
        work_performed=GroundedField(value="Replaced main gear brake pads", exact_quote="Replaced main gear brake pads"),
    )
    listing = mock.MagicMock()
    listing.models = [mock.MagicMock(model="qwen2.5:7b")]
    client = mock.MagicMock()
    client.list.return_value = listing
    client.chat.return_value.message.content = payload.model_dump_json()

    st.cache_data.clear()
    with mock.patch.object(extractor, "Client", return_value=client):
        at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
        assert not at.exception, [e.value for e in at.exception]
        assert "Ollama online" in all_markdown(at.sidebar)
        button(at, "Run quote-grounded").click().run()
        assert not at.exception, [e.value for e in at.exception]

    assert "Local LLM" in all_markdown(at)
    assert "deterministic parser" not in all_markdown(at)
    assert "PASS (COMPLIANT)" in all_text(at)
    st.cache_data.clear()
