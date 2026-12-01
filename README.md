# Instant Merchant Onboarding AI

> **AI-Accelerated Merchant Onboarding POC for Payment Gateways** — Compress 7–10 day merchant KYC/KYB, website compliance audits, and risk underwriting into minutes using parallel verification checks and risk-based triage (**Green**, **Amber**, and **Red** lanes) built for payment processors like Razorpay & PayU.

Intake is a working proof of concept for payment gateway onboarding. It shows how a merchant application can move from submission to a routing recommendation with evidence and next steps. The 7–10 day window is an illustrative baseline for the business hypothesis. The console measures only the current demo run.

## The Problem

Merchant onboarding involves reviewing registration documents, verifying business details, checking website policies and product categories, and referring higher-risk cases to underwriting. When reviews run sequentially or applicants receive vague requests for more evidence, merchants can wait longer and analysts spend time revisiting the same applications.

## What I'm Building

- **Merchant portal.** Submit legal and trade names, a merchant category code (MCC), a website URL, and registration evidence.
- **Parallel checks.** Compare the application with registration text, look up simulated registry and bank evidence, and audit the website for policies and products inconsistent with the declared category. The console displays each result as it arrives.
- **Risk-based routing.** Green is a simulated approval when all checks pass. Amber gives the merchant or reviewer specific evidence gaps to resolve. Red sends material risk signals to human underwriting.
- **AI-assisted review.** An optional model summarizes check evidence and drafts a refund or cancellation policy when a gap warrants it. The local rules assign the lane and preserve a result if the model is unavailable.

## Technology Stack

| Layer | Technology | Role |
| --- | --- | --- |
| Frontend | HTML, CSS, vanilla JavaScript | Merchant form and live review console with no build step |
| API and orchestration | Python 3.11+, FastAPI, Uvicorn, asyncio | Accept multipart submissions, run three checks concurrently, and stream newline-delimited JSON (NDJSON) |
| Document and verification checks | pypdf, UTF-8 parsing, Python fixtures | Extract selectable document text, compare entity names, and simulate registry and bank verification |
| Website audit | HTTPX, Beautiful Soup | Fetch public pages with bounded requests and evaluate policy and catalog evidence using heuristics |
| Decision and AI assistance | Python rules, optional DeepSeek JSON output | Assign a reproducible risk lane and generate reviewable notes or drafts from bounded evidence |

### Architecture

1. [The FastAPI endpoint](app/main.py) accepts an application and starts the document, verification, and website checks concurrently.
2. [Document and verification checks](app/checks.py) compare merchant details against submitted evidence and [fictional fixtures](app/fixtures.py). [The website audit](app/website.py) checks same-origin pages and uses a five-minute in-memory cache for live sites.
3. [The review console](app/static/) displays streamed results. Local rules prioritize Red risk signals over Amber evidence gaps. The optional AI step runs after the lane is set, with a timeout that preserves the local decision.

## How I'll Measure Success

The console currently reports elapsed time for individual checks and the full demo run. A pilot would compare the following metrics against the existing review process using the same application mix.

- **Speed.** Measure median and 95th-percentile time from complete submission to a routing decision. Track time to activation separately, including merchant and reviewer wait time.
- **Routing quality.** Compare lane assignments with a human-reviewed set. Track high-risk cases incorrectly routed Green and unnecessary escalations.
- **Operational effort.** Measure analyst minutes per application and how often merchants resolve Amber requests on their first resubmission.
- **Reliability and cost.** Track check timeouts, AI fallback rates, and the cost of checks, AI calls, and manual review per completed application.

## Business Value Hypothesis

| Architecture choice | Expected business outcome | How to test it |
| --- | --- | --- |
| Run independent checks concurrently | Shorter time to a routing decision for merchants with complete submissions | Compare decision latency with the same checks run sequentially |
| Return specific Amber actions and a reviewable draft when applicable | Fewer clarification cycles and faster resolution of missing evidence | Compare first-resubmission resolution rates and time to resolve Amber cases |
| Route Red cases to underwriting with the underlying evidence | More analyst time for higher-risk applications while maintaining risk detection | Compare analyst minutes per case and high-risk misses against human review |
| Keep routing in local rules and use AI to summarize evidence | Shorter review preparation while preserving consistent routing during model failures | Compare preparation time and evidence accuracy with AI on and off, including timeout scenarios |

Any effect on activation rates or onboarding cost remains a hypothesis. Estimate savings from measured analyst time and loaded labor cost, then deduct verification and AI costs. Evaluate merchant activation separately to see whether faster routing leads to more completed onboardings.

## Project Status

The local proof of concept supports three fictional demo merchants, public website checks for custom inputs, and optional AI assistance. Registry and bank checks are simulated. The app surfaces evidence and routing recommendations for review. Merchant activation and payment operations are outside the demo scope.

A production pilot would need live verification integrations, an auditable review workflow, and a human-labeled evaluation set before making activation decisions.

## Run Locally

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

## About This Project

This is an independent proof of concept for payment gateway teams. Razorpay and PayU illustrate the target audience. Demo personas and verification records are fictional.

## Contributing

Stage specific files and keep each commit focused on one logical change. Review
`git diff --cached` before committing. Keep credentials in your local `.env`
and use fictional merchant records for examples.
