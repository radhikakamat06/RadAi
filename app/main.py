"""FastAPI routes and newline-delimited progress stream."""

import asyncio
import json
import logging
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .checks import document_check, mock_verification, triage
from .fixtures import CATEGORIES, PERSONAS
from .website import audit, website_url

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT.parent / ".env")
app = FastAPI(title="Merchant Onboarding Demo")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
logger = logging.getLogger(__name__)

LIMIT = 2 * 1024 * 1024


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/presets")
async def presets():
    return {"personas": PERSONAS, "categories": CATEGORIES}


def event(kind, **data):
    return json.dumps({"type": kind, **data}, ensure_ascii=False) + "\n"


async def run_checks(checks):
    started = perf_counter()

    async def run(name, check, args):
        try:
            result = await check(*args)
        except Exception:
            logger.exception("Check failed: %s", name)
            result = {
                "status": "review", "source": "Local check", "summary": "Check could not complete",
                "evidence": [], "actions": [f"Retry the {name} check or review the evidence manually."],
            }
        return name, result, round((perf_counter() - started) * 1000)

    tasks = [asyncio.create_task(run(name, check, args)) for name, check, args in checks]
    results = {}
    try:
        yield event("started", checks=[name for name, _, _ in checks])
        for completed in asyncio.as_completed(tasks):
            name, result, elapsed = await completed
            results[name] = result
            yield event("check", check=name, result=result, elapsed_ms=elapsed)
        yield event("triage_started")
        ordered = {name: results[name] for name, _, _ in checks}
        decision = await triage(ordered)
        yield event("decision", result=decision, elapsed_ms=round((perf_counter() - started) * 1000))
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


@app.post("/api/onboarding")
async def onboard(
    business: str = Form(min_length=1, max_length=160),
    trade: str = Form(min_length=1, max_length=160),
    category: str = Form(max_length=12),
    website: str = Form(max_length=700),
    document: str = Form(default="", max_length=16000),
    file: UploadFile | None = File(default=None),
):
    business, trade = business.strip(), trade.strip()
    if not business or not trade or category not in CATEGORIES:
        raise HTTPException(422, "Enter both business names and select a supported MCC.")
    try:
        url = website_url(website.strip())
    except ValueError:
        raise HTTPException(422, "Enter a public HTTP or HTTPS website URL using its standard port.") from None
    uploaded, filename = None, ""
    if file is not None:
        try:
            filename = file.filename or ""
            if Path(filename).suffix.lower() not in {".pdf", ".txt"}:
                raise HTTPException(422, "Upload a PDF or UTF-8 text file.")
            uploaded = await file.read(LIMIT + 1)
            if len(uploaded) > LIMIT:
                raise HTTPException(413, "Document must be 2 MB or smaller.")
        finally:
            await file.close()

    checks = [
        ("document", document_check, (business, trade, uploaded, filename, document)),
        ("verification", mock_verification, (business,)),
        ("website", audit, (url, category)),
    ]
    return StreamingResponse(
        run_checks(checks), media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
