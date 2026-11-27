from ingest import parse_certificate_json, read_uploaded_text
from ui import compare_html, esc, findings_html, receipts_html, verdict_html, verdict_tone


# --- ingest ------------------------------------------------------------------
def make_pdf(lines):
    def pdf_escape(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    content = "BT /F1 12 Tf 50 750 Td " + " ".join(f"({pdf_escape(l)}) Tj 0 -16 Td" for l in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def test_txt_passthrough():
    assert read_uploaded_text("log.txt", b"Aircraft Registration: C-GABC") == "Aircraft Registration: C-GABC"


def test_txt_invalid_bytes_replaced_not_crashing():
    assert "hello" in read_uploaded_text("log.txt", b"hello \xff")


def test_pdf_text_is_extracted():
    pdf = make_pdf(["Aircraft Registration: C-GPDF", "AME License: M2-12345"])
    text = read_uploaded_text("entry.PDF", pdf)
    assert "Aircraft Registration: C-GPDF" in text
    assert "AME License: M2-12345" in text


def test_corrupt_pdf_raises_for_the_app_to_catch():
    import pytest
    with pytest.raises(Exception):
        read_uploaded_text("bad.pdf", b"this is not a pdf")


def test_certificate_json_valid_object():
    rec, err = parse_certificate_json(b'{"seal": {}}')
    assert err is None and rec == {"seal": {}}


def test_certificate_json_invalid_syntax_reports_position():
    rec, err = parse_certificate_json(b'{"a": ')
    assert rec is None and "Not valid JSON" in err


def test_certificate_json_wrong_top_level_type():
    rec, err = parse_certificate_json(b"[1, 2, 3]")
    assert rec is None and "JSON object" in err


def test_certificate_json_not_utf8():
    rec, err = parse_certificate_json(b"\xff\xfe\x00")
    assert rec is None and "UTF-8" in err


# --- ui helpers ----------------------------------------------------------------
def test_esc_neutralises_html_and_handles_empty():
    assert esc("<img src=x onerror=alert(1)>") == "&lt;img src=x onerror=alert(1)&gt;"
    assert esc(None) == "—"
    assert esc("") == "—"
    assert esc('"quoted"') == "&quot;quoted&quot;"


def test_verdict_tone_mapping():
    assert verdict_tone("PASS (COMPLIANT)") == "pass"
    assert verdict_tone("FAIL (NON-COMPLIANT)") == "fail"
    assert verdict_tone("HOLD (MISSING VERIFIED DATA)") == "hold"


def test_verdict_html_counts_statuses():
    comp = {
        "overall_status": "FAIL (NON-COMPLIANT)",
        "findings": [
            {"check": "a", "status": "PASS", "detail": ""},
            {"check": "b", "status": "FAIL", "detail": ""},
            {"check": "c", "status": "FAIL", "detail": ""},
            {"check": "d", "status": "NEEDS_INFO", "detail": ""},
        ],
    }
    out = verdict_html(comp)
    assert "FAIL (NON-COMPLIANT)" in out
    assert '<b class="pass">1</b>' in out
    assert '<b class="fail">2</b>' in out
    assert '<b class="hold">1</b>' in out


def test_findings_escape_untrusted_detail():
    html_out = findings_html([{"check": "x", "status": "FAIL", "detail": "<script>bad()</script>"}])
    assert "<script>" not in html_out
    assert "&lt;script&gt;" in html_out


def test_receipts_show_null_for_ungrounded_fields():
    ext = {"aircraft_reg": {"value": "C-GABC", "exact_quote": "Aircraft Registration: C-GABC"}}
    out = receipts_html(ext)
    assert "C-GABC" in out and "NULL" in out
    assert out.count("NULL") == 6  # every other field is absent


def test_receipts_escape_quotes_from_log():
    ext = {"work_performed": {"value": "<b>x</b>", "exact_quote": "Work Performed: <b>x</b>"}}
    out = receipts_html(ext)
    assert "<b>x</b>" not in out
    assert "&lt;b&gt;x&lt;/b&gt;" in out


def test_compare_html_escapes():
    assert "<i>" not in compare_html("a", "<i>", "b", "c")
