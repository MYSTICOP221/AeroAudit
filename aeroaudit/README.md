# AeroAudit Local

Quote-grounded maintenance-log checks against Transport Canada CARs thresholds, with
tamper-evident sealed certificates. Runs entirely on your machine.

## Setup

```bash
pip install -r requirements.txt
ollama pull qwen2.5:7b          # optional: local model for extraction
streamlit run app.py
```

Run `streamlit run` from this folder so `.streamlit/config.toml` (the dark theme) is picked up.

If Ollama is not running, the app still works. It uses a deterministic parser for standard
`Label: value` lines, and the sidebar shows which mode is active.

### Sample data

`sample_data/sample_logs.py` and `sample_data/cars_rules.json` were recreated for testing, because
the originals were not included in the upload. Replace them with your own files. The app expects:

- `SAMPLE_LOGS`: a dict of name → log text. It must include `"Prompt Injection Attack Log"`
  for the red-team lab.
- `cars_rules.json`: keys `jurisdiction`, `max_hours_since_100hr_inspection`,
  `max_days_since_elt_test`, and `valid_ame_prefixes`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

101 tests cover:

- **Grounding:** a value must be a verbatim quote from the log and must appear inside that quote.
- **Regex fallback:** blank labels cannot capture the next line.
- **Rules:** boundaries (exactly 100.0 h and 365 days pass; one step over fails), precedence of
  FAIL over HOLD, and missing-data handling.
- **Ollama path:** mocked, so no server is needed. Covers success, hallucinated values, invented
  quotes, connection errors, and malformed model output.
- **Sealing:** tamper detection, forged signatures, the Ed25519 fallback, and the ML-DSA-65 path.
- **Ingest:** text and PDF extraction, and certificate upload validation.
- **End-to-end:** drives the real Streamlit script through every workflow, including a regression
  check that log text is HTML-escaped.

## What changed

**Correctness fixes**

- A value now survives only if it appears inside its supporting quote. Previously a model could
  return a fabricated number alongside a real quote, and it would be accepted.
- The regex fallback no longer lets a blank label capture the following line.
- Uploading invalid JSON to the vault shows an error instead of crashing.
- Corrupt PDFs show an error instead of crashing.
- Log text and certificate fields are HTML-escaped before display.
- The injection lab compares the verdict with and without the injected text. Previously it showed a
  red "neutralized" banner next to a PASS verdict, which read as contradictory.
- Tamper and injection results stay on screen until you run them again.
- Each audit can be sealed once, so duplicate certificates are not created.
- Certificates include a SHA-256 hash of the source log.

**Design**

- Verdict-first layout with PASS / FAIL / INFO counts.
- Status-coded rule rows and a quote-receipts table.
- Certificate cards with metadata and a download button.
- Consistent dark theme. The Google Fonts import was removed because it contradicted the
  "zero-cloud" claim.
- Sidebar shows live Ollama status.

## Known limitations

**Certificates are self-verifying, not trusted.** Each certificate embeds the public key that signed
it, so someone who edits a certificate and re-signs it with their own key still gets a VALID result.
The test `test_self_signed_forgery_currently_verifies_documented_limitation` records this on purpose.
Fixing it requires pinning a trusted public key outside the certificate, and that also means
persisting the signing key, which the app does not do yet.

**The regex fallback only reads standard labels.** Unusual formatting falls back to NULL, which
then produces a HOLD verdict. Install Ollama for free-text logs.

**Extraction quality depends on the model.** The quote check guarantees that every value is
grounded in the log text. It does not guarantee that the model picked the right line.

**Rule checks are a sample.** The thresholds and rules in `rules_engine.py` are a starting point.
Check them against the current CARs before relying on them.
