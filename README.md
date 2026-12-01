# Intake · Payment gateway onboarding demo

> **AI-Accelerated Merchant Onboarding POC for Payment Gateways** — Compress 7–10 day merchant KYC/KYB, website compliance audits, and risk underwriting into minutes using parallel verification checks and risk-based triage (**Green**, **Amber**, and **Red** lanes) built for payment processors like Razorpay & PayU.

Intake demonstrates how parallel checks and risk-based triage can compress a hypothetical 7–10 day merchant onboarding process into minutes. The console also reports the measured runtime for the current demo run.

## Run locally

Requires Python 3.11+.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn app.main:app --reload
```

Open [the merchant portal](http://127.0.0.1:8000). On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1` and copy the example using `Copy-Item .env.example .env`.

Leave `DEEPSEEK_API_KEY` blank to run the complete fixture demo offline. To enable AI-assisted briefs and policy drafts, add your key to `.env` and restart Uvicorn. The app calls the [DeepSeek JSON output endpoint](https://api-docs.deepseek.com/guides/json_mode/) using `deepseek-flash` by default. With the key enabled, bounded check evidence, including extracted entity names and website evidence, is sent to DeepSeek. Use fictional data.

## Demo walkthrough

Choose a preset, optionally edit its details, then select **Run onboarding checks**.

| Persona | Expected decision | Evidence |
| --- | --- | --- |
| Fieldnote | Green · Auto-approved in demo | Entity matches, mock registry and bank pass, and the stationery catalog and four policy pages are present. |
| Morrow Studio | Amber · Merchant action required | A missing refund/cancellation policy triggers an editable-by-copy draft with placeholders. |
| Northline Supply | Red · Escalated to underwriting | A catalog excerpt shows restricted vape products under a declared stationery MCC. |

For a second Amber example, load Fieldnote and replace the registration text with an unreadable fragment. For a custom run, enter a public merchant site and provide a UTF-8 text file, a PDF with selectable text, or pasted registration text. Use the labels `Legal name:`, `Trade name:`, and `Registration:`. Image-only scans and unreadable files return a resubmission prompt. The mock registry covers the three fixture legal names, so other merchants have a manual verification step.

## Architecture

- `app/main.py` serves the UI and accepts multipart submissions. Three asynchronous tasks run concurrently, streaming newline-delimited JSON as checks finish.
- `app/checks.py` extracts text from up to four PDF pages or UTF-8 text, compares the application against the document and mock KYB data, and assigns the lane. DeepSeek can add an underwriting note and draft. A bounded timeout preserves the local result if the model is unavailable.
- `app/website.py` audits homepage, About, catalog, and policy evidence with bounded HTTP fetches. The three sample URLs use local evidence. Custom sites use a five-minute in-memory cache and return an Amber evidence gap when the site is unavailable. The live audit examines same-origin links and conventional paths, skips redirects, and uses simple policy and catalog heuristics.
- `app/fixtures.py` defines the demo merchants and mock evidence. `app/static/` contains the build-free split-screen client.

These are simulated routing decisions. No merchant is enrolled and no payment or bank operation is performed.

## Contributing

Stage specific files and keep each commit focused on one logical change. Review
`git diff --cached` before committing. Keep credentials in your local `.env`
and use fictional merchant records for examples.
