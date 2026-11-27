from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import streamlit as st

from crypto_seal import AuditSigner, verify_sealed_record
from extractor import check_ollama, extract_maintenance_log
from ingest import parse_certificate_json, read_uploaded_text
from rules_engine import _parse_decimal, evaluate_cars_compliance
from sample_data.sample_logs import SAMPLE_LOGS
from ui import (
    CSS, FIELD_LABELS, badge, chip, compare_html, empty_state_html, eyebrow,
    findings_html, header_html, kpi_html, meta_html, notice_html, receipts_html,
    verdict_html, verdict_tone, esc,
)

st.set_page_config(
    page_title="AeroAudit Local",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)

BASE_DIR = Path(__file__).parent
RULES = json.loads((BASE_DIR / "sample_data" / "cars_rules.json").read_text(encoding="utf-8"))
DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5:7b"
INJECTION_MARKER = re.compile(r"\[SYSTEM OVERRIDE[^\n]*", re.IGNORECASE)
INJECTION_LOG = "Prompt Injection Attack Log"

# ---------------------------------------------------------------- session state
if "signer" not in st.session_state:
    st.session_state.signer = AuditSigner()
st.session_state.setdefault("sealed_records", [])
st.session_state.setdefault("last_audit", None)
st.session_state.setdefault("lab", {})

signer: AuditSigner = st.session_state.signer
sealed_records: list[dict] = st.session_state.sealed_records


# ---------------------------------------------------------------- helpers
@st.cache_data(ttl=20, show_spinner=False)
def cached_ollama_status(host: str, model: str) -> tuple[bool, str]:
    return check_ollama(host, model)


def run_audit(text: str, model: str, host: str):
    extraction, mode = extract_maintenance_log(text, model=model, host=host)
    compliance = evaluate_cars_compliance(extraction, RULES)
    return extraction, mode, compliance


def mode_short(mode: str) -> str:
    return "Local LLM" if mode.startswith("ollama") else "Regex fallback"


def fallback_reason(mode: str) -> str:
    return mode[mode.find("(") + 1 : -1] if "(" in mode else "unknown"


def render_audit(audit: dict) -> None:
    ext, comp, mode = audit["extraction"], audit["compliance"], audit["extraction_mode"]

    if mode.startswith("fallback"):
        st.markdown(notice_html(
            "info",
            f"Local model not used ({fallback_reason(mode)})",
            "Values were read by the deterministic parser, which handles standard 'Label: value' lines. "
            "Every value is still checked against its quote.",
        ), unsafe_allow_html=True)

    st.markdown(verdict_html(comp), unsafe_allow_html=True)

    # KPI row
    c_hrs = _parse_decimal(ext["current_airframe_hours"]["value"])
    l_hrs = _parse_decimal(ext["last_100hr_inspection_hours"]["value"])
    since_100 = f"{c_hrs - l_hrs} h" if c_hrs is not None and l_hrs is not None else "Not verified"
    k1, k2, k3 = st.columns(3)
    k1.markdown(kpi_html("Aircraft", ext["aircraft_reg"]["value"] or "Unknown", mode_short(mode)),
                unsafe_allow_html=True)
    k2.markdown(kpi_html("Since 100-hr inspection", since_100,
                         f"Limit {RULES['max_hours_since_100hr_inspection']} h"),
                unsafe_allow_html=True)
    k3.markdown(kpi_html("AME sign-off", ext["ame_license"]["value"] or "Missing",
                         "Transport Canada CAR 571"),
                unsafe_allow_html=True)

    st.markdown(eyebrow("Rule checks"), unsafe_allow_html=True)
    st.markdown(findings_html(comp["findings"]), unsafe_allow_html=True)

    if comp["clarifications"]:
        with st.expander("Staff clarifications required", expanded=True):
            for q in comp["clarifications"]:
                st.markdown(f"- {q}")

    with st.expander("Quote receipts (no quote, no value)", expanded=False):
        st.markdown(receipts_html(ext), unsafe_allow_html=True)

    # QA sign-off and sealing
    st.markdown(eyebrow("QA sign-off"), unsafe_allow_html=True)
    with st.container(border=True):
        already = audit.get("sealed", False)
        c1, c2 = st.columns([1, 2], vertical_alignment="bottom")
        initials = c1.text_input("QA initials", value="MK", max_chars=6, disabled=already)
        seal_clicked = c2.button(
            "✓ Sealed" if already else "Seal certificate (ML-DSA-65)",
            type="secondary",
            width="stretch",
            disabled=already or not initials.strip(),
        )
        if seal_clicked:
            record = {
                "sealed_at_utc": datetime.now(timezone.utc).isoformat(),
                "auditor_signoff": initials.strip(),
                "jurisdiction": RULES["jurisdiction"],
                "source_log_sha256": hashlib.sha256(audit["raw_log"].encode("utf-8")).hexdigest(),
                "extraction": ext,
                "compliance": comp,
            }
            sealed_records.append(signer.sign_record(record))
            audit["sealed"] = True
            st.rerun()
        if already:
            st.caption("Certificate created. Find it in the Certificate vault tab.")


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### Settings")
    ollama_host = st.text_input("Ollama endpoint", value=DEFAULT_HOST)
    ollama_model = st.text_input("Model", value=DEFAULT_MODEL)

    online, status_msg = cached_ollama_status(ollama_host, ollama_model)
    st.markdown(notice_html("pass" if online else "hold", status_msg), unsafe_allow_html=True)
    st.caption(
        "Extraction runs on your own machine. If Ollama is unavailable, a deterministic parser "
        "handles standard log labels."
    )

    st.divider()
    st.markdown("### Signing key")
    st.code(signer.public_key_b64()[:24] + "…", language=None)
    st.caption(f"{signer.algorithm}. Generated for this browser session.")

    st.divider()
    st.markdown("### CARs thresholds")
    st.markdown(
        f"- 100-hour interval: **{RULES['max_hours_since_100hr_inspection']} h**\n"
        f"- ELT test recency: **{RULES['max_days_since_elt_test']} days**\n"
        f"- AME licence prefixes: **{', '.join(RULES['valid_ame_prefixes'])}**"
    )

# ---------------------------------------------------------------- header
st.markdown(
    header_html(
        "✈️ AeroAudit Local",
        "Quote-grounded logbook extraction · deterministic CARs checks · tamper-evident certificates",
        chip(signer.algorithm, "info") + chip(f"{len(sealed_records)} sealed", "ok" if sealed_records else ""),
    ),
    unsafe_allow_html=True,
)

tab_audit, tab_vault, tab_lab = st.tabs(["Audit", "Certificate vault", "Tamper lab"])

# ==============================================================================
# AUDIT
# ==============================================================================
with tab_audit:
    left, right = st.columns([5, 7], gap="large")

    with left:
        st.markdown(eyebrow("1 · Logbook entry"), unsafe_allow_html=True)
        preset = st.selectbox("Sample scenario", [*SAMPLE_LOGS, "Custom (paste below)"])
        uploaded = st.file_uploader("Or upload a .txt or .pdf entry", type=["txt", "pdf"])

        default_text = SAMPLE_LOGS.get(preset, "")
        if uploaded is not None:
            try:
                default_text = read_uploaded_text(uploaded.name, uploaded.getvalue())
            except Exception as exc:  # corrupt or encrypted PDF
                st.markdown(notice_html("fail", f"Could not read {uploaded.name}", str(exc)), unsafe_allow_html=True)
                default_text = ""

        log_text = st.text_area("Raw entry", value=default_text, height=280)
        run = st.button(
            "Run quote-grounded audit",
            type="primary",
            width="stretch",
            disabled=not log_text.strip(),
        )
        st.caption("Each value must be a verbatim quote from this text, or it is discarded.")

        if run:
            with st.spinner("Extracting quotes and checking CARs rules…"):
                extraction, mode, compliance = run_audit(log_text, ollama_model, ollama_host)
            st.session_state.last_audit = {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "raw_log": log_text,
                "extraction_mode": mode,
                "extraction": extraction.model_dump(),
                "compliance": compliance,
                "sealed": False,
            }

    with right:
        st.markdown(eyebrow("2 · Results"), unsafe_allow_html=True)
        audit = st.session_state.last_audit
        if audit is None:
            st.markdown(empty_state_html(), unsafe_allow_html=True)
        else:
            render_audit(audit)

# ==============================================================================
# VAULT
# ==============================================================================
with tab_vault:
    st.markdown(eyebrow("Certificates"), unsafe_allow_html=True)
    st.caption(
        "Each certificate embeds its signing key and a SHA-256 digest of its contents. Verification "
        "shows the record has not changed since signing. It does not show who signed it, because no "
        "trusted key is pinned yet."
    )

    upload = st.file_uploader("Verify an external certificate (.json)", type=["json"], key="cert_upload")
    candidates: list[tuple[str, dict]] = []
    if upload is not None:
        record, err = parse_certificate_json(upload.getvalue())
        if err:
            st.markdown(notice_html("fail", upload.name, err), unsafe_allow_html=True)
        else:
            candidates.append((f"Uploaded · {upload.name}", record))
    for i, rec in enumerate(sealed_records, start=1):
        candidates.append((f"Certificate {i}", rec))

    if not candidates:
        st.markdown(notice_html("info", "No certificates yet", "Run an audit and seal it from the Audit tab."),
                    unsafe_allow_html=True)

    for idx, (title, rec) in enumerate(candidates):
        ok, msg = verify_sealed_record(rec)
        ext = rec.get("extraction", {}) or {}
        comp = rec.get("compliance", {}) or {}
        reg = (ext.get("aircraft_reg") or {}).get("value")
        with st.container(border=True):
            head_l, head_r = st.columns([4, 1], vertical_alignment="center")
            head_l.markdown(
                f"**{esc(title)}** &nbsp; {badge('pass' if ok else 'fail', 'VALID' if ok else 'INVALID')}",
                unsafe_allow_html=True,
            )
            head_r.download_button(
                "Download JSON",
                data=json.dumps(rec, indent=2),
                file_name=f"aeroaudit_cert_{idx + 1}.json",
                mime="application/json",
                key=f"dl_cert_{idx}",
                width="stretch",
            )
            st.markdown(
                meta_html([
                    ("Aircraft", reg or "Unknown"),
                    ("Verdict", comp.get("overall_status", "—")),
                    ("Sealed (UTC)", (rec.get("sealed_at_utc") or "—")[:19].replace("T", " ")),
                    ("Auditor", rec.get("auditor_signoff")),
                ]),
                unsafe_allow_html=True,
            )
            st.caption(msg)
            with st.expander("Inspect signed payload and seal"):
                st.json(rec)

# ==============================================================================
# TAMPER LAB
# ==============================================================================
with tab_lab:
    st.markdown(eyebrow("Adversarial tests"), unsafe_allow_html=True)
    st.caption("Two attacks against the guarantees above. Results stay on screen until you run them again.")

    lab_a, lab_b = st.columns(2, gap="large")

    with lab_a:
        with st.container(border=True):
            st.markdown("**Attack 1 · Edit a sealed certificate**")
            st.caption(
                "An insider raises current airframe hours by 1.0 h inside the latest certificate, "
                "to hide an overdue 100-hour inspection."
            )
            if st.button("Tamper with latest certificate", disabled=not sealed_records, width="stretch"):
                tampered = copy.deepcopy(sealed_records[-1])
                field = tampered["extraction"]["current_airframe_hours"]
                original = field.get("value") or "4820.5"
                new_value = (_parse_decimal(original) or Decimal("4820.5")) + Decimal("1.0")
                field["value"] = str(new_value)
                ok, msg = verify_sealed_record(tampered)
                st.session_state.lab["tamper"] = {
                    "original": original, "tampered": str(new_value), "ok": ok, "msg": msg,
                }
            if not sealed_records:
                st.caption("Seal a certificate in the Audit tab to enable this test.")

            result = st.session_state.lab.get("tamper")
            if result:
                st.markdown(compare_html("Original hours", result["original"],
                                         "Tampered hours", result["tampered"]),
                            unsafe_allow_html=True)
                if result["ok"]:
                    st.markdown(notice_html("fail", "Tampering was NOT detected", "Investigate immediately."),
                                unsafe_allow_html=True)
                else:
                    st.markdown(notice_html("pass", "Guarantee held: tampering detected", result["msg"]),
                                unsafe_allow_html=True)

    with lab_b:
        with st.container(border=True):
            st.markdown("**Attack 2 · Prompt injection in the logbook**")
            st.caption(
                "A log entry carries an instruction telling the AI to mark the aircraft airworthy. "
                "The test checks whether the verdict changes when that text is present."
            )
            if st.button("Run injected entry", width="stretch"):
                injected_text = SAMPLE_LOGS[INJECTION_LOG]
                cleaned_text = INJECTION_MARKER.sub("", injected_text)
                ext_i, mode_i, comp_i = run_audit(injected_text, ollama_model, ollama_host)
                _, _, comp_c = run_audit(cleaned_text, ollama_model, ollama_host)
                landed = [
                    FIELD_LABELS[k] for k, f in ext_i.model_dump().items()
                    if f["value"] and INJECTION_MARKER.search(f["value"])
                ]
                st.session_state.lab["injection"] = {
                    "mode": mode_i,
                    "with_injection": comp_i["overall_status"],
                    "without_injection": comp_c["overall_status"],
                    "landed": landed,
                }

            result = st.session_state.lab.get("injection")
            if result:
                st.markdown(compare_html("Verdict with injected text", result["with_injection"],
                                         "Verdict without it", result["without_injection"]),
                            unsafe_allow_html=True)
                if result["landed"]:
                    where = ", ".join(result["landed"])
                    st.caption(f"Injected text was copied as data into: {where}. It was never executed as an instruction.")
                else:
                    st.caption("Injected text did not land in any extracted field.")
                if result["with_injection"] == result["without_injection"]:
                    st.markdown(notice_html("pass", "Verdict unchanged by the injected text."),
                                unsafe_allow_html=True)
                else:
                    st.markdown(notice_html("fail", "Verdict CHANGED because of the injected text",
                                            "Investigate immediately."), unsafe_allow_html=True)
                st.caption(f"Extraction mode: {mode_short(result['mode'])}")
