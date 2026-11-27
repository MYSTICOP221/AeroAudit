"""Visual layer: design tokens, CSS, and HTML builders for AeroAudit.

Every piece of data that reaches the page passes through esc(), because log text
and certificate fields are untrusted input.
"""
from __future__ import annotations

import html
from collections import Counter
from typing import Any

FIELD_LABELS: dict[str, str] = {
    "aircraft_reg": "Aircraft registration",
    "audit_date": "Audit date",
    "current_airframe_hours": "Current airframe hours",
    "last_100hr_inspection_hours": "Last 100-hr inspection (hours)",
    "last_elt_test_date": "Last ELT test date",
    "ame_license": "AME licence",
    "work_performed": "Work performed",
}

STATUS_TONE = {"PASS": "pass", "FAIL": "fail", "NEEDS_INFO": "hold"}
STATUS_TEXT = {"PASS": "PASS", "FAIL": "FAIL", "NEEDS_INFO": "NEEDS INFO"}

VERDICT_NOTE = {
    "pass": "Every check passed on the extracted data.",
    "fail": "At least one check failed on the extracted data.",
    "hold": "Required data is missing or unverified. Resolve the staff clarifications below.",
}

CSS = """
:root {
  --aa-surface: #111A2B;
  --aa-surface-2: #16233A;
  --aa-border: #23324D;
  --aa-text: #E6EDF7;
  --aa-muted: #8FA0BA;
  --aa-accent: #38BDF8;
  --aa-pass: #34D399;
  --aa-fail: #F87171;
  --aa-hold: #FBBF24;
  --aa-mono: ui-monospace, "SFMono-Regular", Menlo, Consolas, "Liberation Mono", monospace;
}
.block-container { padding-top: 3.4rem; max-width: 1380px; }
#MainMenu, footer, .stAppDeployButton { visibility: hidden; }

.aa-header { display:flex; align-items:center; justify-content:space-between; gap:16px;
  flex-wrap:wrap; padding:0 0 16px; margin-bottom:20px; border-bottom:1px solid var(--aa-border); }
.aa-title { font-size:1.6rem; font-weight:700; letter-spacing:-0.02em; color:var(--aa-text); line-height:1.2; }
.aa-sub { color:var(--aa-muted); font-size:0.9rem; margin-top:4px; }
.aa-chips { display:flex; gap:8px; flex-wrap:wrap; }
.aa-chip { font-family:var(--aa-mono); font-size:0.72rem; padding:4px 10px; border-radius:999px;
  border:1px solid var(--aa-border); background:var(--aa-surface); color:var(--aa-muted); white-space:nowrap; }
.aa-chip.info { color:var(--aa-accent); border-color:rgba(56,189,248,0.4); }
.aa-chip.ok { color:var(--aa-pass); border-color:rgba(52,211,153,0.4); }
.aa-chip.warn { color:var(--aa-hold); border-color:rgba(251,191,36,0.4); }

.aa-eyebrow { font-size:0.72rem; font-weight:600; letter-spacing:0.08em; text-transform:uppercase;
  color:var(--aa-muted); margin:4px 0 8px; }

.aa-verdict { border-radius:14px; padding:18px 20px; border:1px solid; display:flex;
  justify-content:space-between; align-items:center; gap:18px; flex-wrap:wrap; margin:6px 0 14px; }
.aa-verdict.pass { background:rgba(52,211,153,0.07); border-color:rgba(52,211,153,0.35); }
.aa-verdict.fail { background:rgba(248,113,113,0.07); border-color:rgba(248,113,113,0.4); }
.aa-verdict.hold { background:rgba(251,191,36,0.07); border-color:rgba(251,191,36,0.4); }
.aa-verdict-title { font-size:1.3rem; font-weight:700; color:var(--aa-text); }
.aa-verdict-note { font-size:0.86rem; color:var(--aa-muted); margin-top:4px; }
.aa-counts { display:flex; gap:8px; }
.aa-count { text-align:center; min-width:72px; padding:6px 10px; border-radius:10px;
  background:var(--aa-surface); border:1px solid var(--aa-border); }
.aa-count b { display:block; font-family:var(--aa-mono); font-size:1.15rem; color:var(--aa-text); }
.aa-count b.pass { color:var(--aa-pass); } .aa-count b.fail { color:var(--aa-fail); } .aa-count b.hold { color:var(--aa-hold); }
.aa-count span { font-size:0.7rem; color:var(--aa-muted); letter-spacing:0.06em; text-transform:uppercase; }

.aa-kpi { background:var(--aa-surface); border:1px solid var(--aa-border); border-radius:12px;
  padding:14px 16px; min-height:104px; }
.aa-kpi .l { font-size:0.72rem; color:var(--aa-muted); letter-spacing:0.04em; text-transform:uppercase; }
.aa-kpi .v { font-family:var(--aa-mono); font-size:1.2rem; font-weight:700; color:var(--aa-text);
  margin-top:6px; overflow-wrap:anywhere; }
.aa-kpi .s { font-size:0.78rem; color:var(--aa-muted); margin-top:4px; }

.aa-finding { display:flex; justify-content:space-between; gap:14px; align-items:flex-start;
  background:var(--aa-surface); border:1px solid var(--aa-border); border-left:3px solid;
  border-radius:10px; padding:12px 14px; margin-bottom:8px; }
.aa-finding.pass { border-left-color:var(--aa-pass); }
.aa-finding.fail { border-left-color:var(--aa-fail); }
.aa-finding.hold { border-left-color:var(--aa-hold); }
.aa-finding .t { font-weight:600; color:var(--aa-text); }
.aa-finding .d { font-size:0.84rem; color:var(--aa-muted); margin-top:3px; line-height:1.45; }

.aa-badge { font-family:var(--aa-mono); font-size:0.7rem; font-weight:700; padding:3px 9px; border-radius:999px;
  border:1px solid; white-space:nowrap; flex-shrink:0; letter-spacing:0.02em; }
.aa-badge.pass { color:var(--aa-pass); background:rgba(52,211,153,0.12); border-color:rgba(52,211,153,0.4); }
.aa-badge.fail { color:var(--aa-fail); background:rgba(248,113,113,0.12); border-color:rgba(248,113,113,0.45); }
.aa-badge.hold { color:var(--aa-hold); background:rgba(251,191,36,0.12); border-color:rgba(251,191,36,0.45); }
.aa-badge.null { color:var(--aa-muted); background:transparent; border-color:var(--aa-border); }

.aa-table { width:100%; border-collapse:collapse; font-size:0.85rem; }
.aa-table th { text-align:left; color:var(--aa-muted); font-weight:600; font-size:0.7rem; letter-spacing:0.06em;
  text-transform:uppercase; padding:8px 10px; border-bottom:1px solid var(--aa-border); }
.aa-table td { padding:10px; border-bottom:1px solid var(--aa-border); vertical-align:top; color:var(--aa-text); }
.aa-table .mono { font-family:var(--aa-mono); }
.aa-quote { display:block; font-family:var(--aa-mono); font-size:0.78rem; color:#7DD3FC;
  background:rgba(56,189,248,0.08); border-radius:6px; padding:6px 8px; overflow-wrap:anywhere; }
.aa-muted { color:var(--aa-muted); }

.stButton > button[kind="primary"] { background:#0369A1; border:1px solid #0369A1; color:#FFFFFF; font-weight:600; }
.stButton > button[kind="primary"]:hover { background:#075985; border-color:#075985; color:#FFFFFF; }
.stButton > button[kind="primary"]:disabled { opacity:0.5; }

.aa-notice { border-radius:10px; padding:12px 14px; border:1px solid; border-left-width:4px; margin:6px 0; }
.aa-notice .nt { font-weight:600; color:var(--aa-text); }
.aa-notice .nb { font-size:0.86rem; color:var(--aa-muted); margin-top:3px; line-height:1.45; }
.aa-notice.pass { background:rgba(52,211,153,0.08); border-color:rgba(52,211,153,0.35); border-left-color:var(--aa-pass); }
.aa-notice.fail { background:rgba(248,113,113,0.08); border-color:rgba(248,113,113,0.4); border-left-color:var(--aa-fail); }
.aa-notice.hold { background:rgba(251,191,36,0.08); border-color:rgba(251,191,36,0.4); border-left-color:var(--aa-hold); }
.aa-notice.info { background:rgba(56,189,248,0.07); border-color:rgba(56,189,248,0.3); border-left-color:var(--aa-accent); }

.aa-empty { border:1px dashed var(--aa-border); border-radius:14px; padding:24px 26px;
  background:var(--aa-surface); }
.aa-empty .h { font-size:1.05rem; font-weight:600; color:var(--aa-text); }
.aa-empty ol { margin:10px 0 0 18px; padding:0; color:var(--aa-muted); font-size:0.9rem; line-height:1.7; }

.aa-meta { display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:10px; margin:6px 0 10px; }
.aa-meta > div { background:var(--aa-surface-2); border:1px solid var(--aa-border); border-radius:10px; padding:9px 11px; }
.aa-meta .l { font-size:0.7rem; color:var(--aa-muted); letter-spacing:0.06em; text-transform:uppercase; }
.aa-meta .v { font-size:0.9rem; color:var(--aa-text); margin-top:3px; overflow-wrap:anywhere; font-family:var(--aa-mono); }

.aa-compare { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:10px; }
.aa-compare > div { background:var(--aa-surface-2); border:1px solid var(--aa-border); border-radius:10px; padding:10px 12px; }
.aa-compare .l { font-size:0.7rem; color:var(--aa-muted); letter-spacing:0.06em; text-transform:uppercase; }
.aa-compare .v { font-family:var(--aa-mono); font-size:1rem; color:var(--aa-text); margin-top:4px; overflow-wrap:anywhere; }
"""


def esc(value: Any, empty: str = "—") -> str:
    """HTML-escape any value for safe display; None or empty becomes a dash."""
    if value is None or value == "":
        return empty
    return html.escape(str(value), quote=True)


def _flat(markup: str) -> str:
    """Collapse HTML to one line so Markdown never mistakes indentation for a code block."""
    return " ".join(line.strip() for line in markup.splitlines() if line.strip())


def notice_html(tone: str, title: str, body: str = "") -> str:
    """One consistent notice style for every status message in the app."""
    body_markup = f'<div class="nb">{esc(body)}</div>' if body else ""
    return _flat(f'<div class="aa-notice {tone}"><div class="nt">{esc(title)}</div>{body_markup}</div>')


def verdict_tone(overall_status: str) -> str:
    if overall_status.startswith("PASS"):
        return "pass"
    if overall_status.startswith("FAIL"):
        return "fail"
    return "hold"


def badge(tone: str, text: str) -> str:
    return _flat(f'<span class="aa-badge {tone}">{esc(text)}</span>')


def chip(text: str, tone: str = "") -> str:
    return _flat(f'<span class="aa-chip {tone}">{esc(text)}</span>')


def eyebrow(text: str) -> str:
    return _flat(f'<div class="aa-eyebrow">{esc(text)}</div>')


def header_html(title: str, subtitle: str, chips_markup: str) -> str:
    return _flat(f"""
        <div class="aa-header">
          <div>
            <div class="aa-title">{esc(title)}</div>
            <div class="aa-sub">{esc(subtitle)}</div>
          </div>
          <div class="aa-chips">{chips_markup}</div>
        </div>
    """)


def empty_state_html() -> str:
    return _flat("""
        <div class="aa-empty">
          <div class="aa-eyebrow">Ready</div>
          <div class="h">No audit yet</div>
          <ol>
            <li>Choose a sample scenario, or upload a logbook entry.</li>
            <li>Run the audit. Every value must match an exact quote from the entry.</li>
            <li>Review the verdict, then seal the certificate for QA sign-off.</li>
          </ol>
        </div>
    """)


def verdict_html(compliance: dict[str, Any]) -> str:
    overall = compliance["overall_status"]
    tone = verdict_tone(overall)
    counts = Counter(f["status"] for f in compliance["findings"])

    def tile(label: str, key: str, cls: str) -> str:
        return (f'<div class="aa-count"><b class="{cls}">{counts.get(key, 0)}</b>'
                f'<span>{label}</span></div>')

    return _flat(f"""
        <div class="aa-verdict {tone}">
          <div>
            <div class="aa-eyebrow">Overall verdict</div>
            <div class="aa-verdict-title">{esc(overall)}</div>
            <div class="aa-verdict-note">{esc(VERDICT_NOTE[tone])}</div>
          </div>
          <div class="aa-counts">
            {tile("Pass", "PASS", "pass")}
            {tile("Fail", "FAIL", "fail")}
            {tile("Info", "NEEDS_INFO", "hold")}
          </div>
        </div>
    """)


def kpi_html(label: str, value: str, sub: str) -> str:
    return _flat(f"""
        <div class="aa-kpi">
          <div class="l">{esc(label)}</div>
          <div class="v">{esc(value)}</div>
          <div class="s">{esc(sub)}</div>
        </div>
    """)


def findings_html(findings: list[dict[str, str]]) -> str:
    rows = []
    for f in findings:
        tone = STATUS_TONE.get(f["status"], "hold")
        rows.append(_flat(f"""
            <div class="aa-finding {tone}">
              <div>
                <div class="t">{esc(f["check"])}</div>
                <div class="d">{esc(f["detail"])}</div>
              </div>
              <span class="aa-badge {tone}">{esc(STATUS_TEXT.get(f["status"], f["status"]))}</span>
            </div>
        """))
    return "".join(rows)


def receipts_html(extraction: dict[str, Any]) -> str:
    rows = []
    for key, label in FIELD_LABELS.items():
        field = extraction.get(key) or {}
        value, quote = field.get("value"), field.get("exact_quote")
        if value and quote:
            rows.append(
                f'<tr><td>{esc(label)}</td><td class="mono">{esc(value)}</td>'
                f'<td><span class="aa-quote">{esc(quote)}</span></td></tr>'
            )
        else:
            rows.append(
                f'<tr><td>{esc(label)}</td><td><span class="aa-badge null">NULL</span></td>'
                f'<td class="aa-muted">No verbatim quote found, so the value was left empty.</td></tr>'
            )
    return _flat(
        '<table class="aa-table"><thead><tr><th>Field</th><th>Extracted value</th>'
        '<th>Verbatim quote from the entry</th></tr></thead><tbody>'
        + "".join(rows) + "</tbody></table>"
    )


def meta_html(items: list[tuple[str, Any]]) -> str:
    cells = "".join(f'<div><div class="l">{esc(label)}</div><div class="v">{esc(value)}</div></div>'
                    for label, value in items)
    return _flat(f'<div class="aa-meta">{cells}</div>')


def compare_html(left_label: str, left: Any, right_label: str, right: Any) -> str:
    return _flat(f"""
        <div class="aa-compare">
          <div><div class="l">{esc(left_label)}</div><div class="v">{esc(left)}</div></div>
          <div><div class="l">{esc(right_label)}</div><div class="v">{esc(right)}</div></div>
        </div>
    """)
