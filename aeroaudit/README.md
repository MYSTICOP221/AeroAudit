# AeroAudit Local

> **Disclaimer.** This is an educational and prototype tool. It is not a certified
> airworthiness or compliance system and must not be the sole basis for any
> maintenance release, return-to-service, or regulatory decision. The thresholds in
> `sample_data/cars_rules.json` and the checks in `rules_engine.py` are examples, not
> verified CARs requirements. Verify all results against current Transport Canada
> regulations and your organisation's approved procedures.

Quote-grounded maintenance-log checks against Transport Canada CARs thresholds, with
tamper-evident sealed certificates. When run on your own machine, your data stays there.

**Live demo:** https://aeroaudit.streamlit.app/
The demo is for fictional data only. It has no local model, so it always uses the built-in
parser. Do not enter real logbook entries, registrations, or AME details into it.

## Setup (run on your own machine)

```bash
pip install -r requirements.txt
streamlit run app.py
```

Run this from inside the project folder so `.streamlit/config.toml` (the dark theme) is applied.
Then open the address Streamlit prints, usually `http://localhost:8501`.

## Ollama (optional, recommended for real logs)

Ollama runs an AI model on your own computer. The app uses it to read free-text logbook entries.
If Ollama is not available, the app uses its built-in parser, which only reads standard
`Label: value` lines.

1. Install Ollama from ollama.com.
2. Download the model:
   ```bash
   ollama pull qwen2.5:7b
   ```
3. Start the server if it is not already running:
   ```bash
   ollama serve
   ```

The app connects to `http://127.0.0.1:11434` by default. You can change the endpoint and model in
the sidebar. The sidebar shows the current status:

- **"Ollama online · qwen2.5:7b ready"**: the local model is used, and the KPI card shows
  "Local LLM."
- **"Ollama offline. Using regex fallback."**: the built-in parser is used, and the KPI card shows
  "Regex fallback."

The hosted demo cannot reach Ollama on your computer. Do not expose an Ollama port to the
internet.

## Test files

The `test_files/` folder contains fictional samples for testing every feature.

| File | What to do | Expected result |
|---|---|---|
| `compliant.txt` | Upload in Audit tab, run audit | PASS (COMPLIANT) |
| `violation.txt` | Upload, run audit | FAIL (NON-COMPLIANT), with staff clarifications |
| `blank.txt` | Upload, run audit | FAIL, with NULL rows in quote receipts |
| `injection.txt` | Upload, run audit | FAIL. The injected text is captured as data, not obeyed |
| `compliant.pdf` | Upload, run audit | PASS (COMPLIANT), confirming PDF extraction |
| `certificate_valid.json` | Upload in Certificate vault tab | VALID |
| `certificate_TAMPERED.json` | Upload in Certificate vault tab | INVALID, with a "modified after signing" message |
| `not_a_certificate.json` | Upload in Certificate vault tab | "Not valid JSON" error, no crash |

The certificate files were signed with throwaway keys. They show the verification logic works. They
are not proof of who signed anything.

## Sample data

`sample_data/sample_logs.py` and `sample_data/cars_rules.json` contain fictional placeholder data.
Replace them with your own files if you have them. The app expects:

- `SAMPLE_LOGS`: a dict of name → log text. It must include `"Prompt Injection Attack Log"` for the
  red-team lab.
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
- The injection lab compares the verdict with and without the injected text, instead of showing a
  "neutralized" banner next to a PASS verdict.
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
Fixing it requires pinning a trusted public key outside the certificate, and persisting the signing
key, which the app does not do yet.

**The regex fallback only reads standard labels.** Unusual formatting falls back to NULL, which can
produce a HOLD or FAIL verdict. Install Ollama for free-text logs.

**Extraction quality depends on the model.** The quote check guarantees that every value is grounded
in the log text. It does not guarantee that the model picked the right line.

**The hosted demo processes data on Streamlit's servers** and has no local model.

**Rule checks are a sample.** The thresholds and rules in `rules_engine.py` are a starting point.
Check them against current CARs before relying on them.

## License

MIT. See `LICENSE`.