"""
Tarnfield Triage Desk - backend API.

Run from the backend folder:
    uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs
"""

import time
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.checks.crosscheck import run_crosschecks
from app.checks.rules import RuleCheckError, run_rule_checks
from app.checks.verdict import decide_verdict
from app.services import sarvam
from app.services.excel_reader import ExcelReadError, read_property_schedule
from app.services.pdf_reader import AIReadError, PdfReadError, read_application, read_loss_runs
from app.services.report_writer import write_report
from app.services.upload_check import check_uploads

app = FastAPI(title="Tarnfield Triage Desk")

# Allow the frontend to call this API when it's served SEPARATELY on port 5500
# (local development with "python -m http.server 5500").
# Browsers block a page on one address from calling another address unless
# the API says it's allowed; this is called CORS.
# Not needed on Render: there, this same server also serves the page (see the bottom of this file).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500", "http://127.0.0.1:5500"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Health checks
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    """Is the server running?"""
    return {"status": "ok"}


@app.get("/health/llm")
def health_llm():
    """Send 'hi' to Sarvam and check we get a reply."""
    start = time.perf_counter()
    try:
        reply = sarvam.chat("hi")
    except Exception as e:
        # Sarvam failed (bad key, no internet, Sarvam down) -> report it, don't crash
        return JSONResponse(
            status_code=503,
            content={"status": "error", "model": sarvam.CHAT_MODEL, "error": str(e)},
        )
    return {
        "status": "ok",
        "model": sarvam.CHAT_MODEL,
        "sent": "hi",
        "reply": reply,
        "latency_ms": round((time.perf_counter() - start) * 1000),
    }


# ---------------------------------------------------------------------------
# Triage
# ---------------------------------------------------------------------------

@app.post("/triage")
async def triage(
    # Each parameter becomes an upload box on the /docs page.
    # File(None) means "optional" for FastAPI. We do our OWN check below,
    # so the user gets a friendly "please upload all files" message
    # instead of FastAPI's technical validation error.
    email: UploadFile | None = File(None, description="Broker's covering email (.txt)"),
    application: UploadFile | None = File(None, description="Application form (.pdf)"),
    property_schedule: UploadFile | None = File(None, description="Building list / SOV (.xlsx)"),
    loss_runs: UploadFile | None = File(None, description="Claims history (.pdf)"),
):
    """Upload a broker submission (4 files) and get a triage report."""

    uploads = {
        "email": email,
        "application": application,
        "property_schedule": property_schedule,
        "loss_runs": loss_runs,
    }

    # Step 1: are all 4 files there, non-empty and the right type?
    problems = check_uploads(uploads)
    if problems:
        return JSONResponse(
            status_code=400,  # 400 = "Bad Request": the user needs to fix their upload
            content={
                "status": "error",
                "error": "Please upload all required files.",
                "problems": problems,
            },
        )

    # Read every file into memory. Nothing is saved to disk, so the
    # files disappear as soon as this request finishes.
    contents = {name: await file.read() for name, file in uploads.items()}

    # Step 2: read the Excel building list
    # Hand the uploaded Excel file to our reader and get back the buildings + total.
    try:
        property_schedule_data = read_property_schedule(contents["property_schedule"])
    except ExcelReadError as e:
        # The Excel file is broken or has no building list -> tell the user what's wrong
        return JSONResponse(
            status_code=400,
            content={"status": "error", "error": f"Could not read property_schedule: {e}"},
        )

    # Step 3: read the 2 PDFs with Sarvam (application form + claims history)
    try:
        application_data = read_application(contents["application"])
        loss_runs_data = read_loss_runs(contents["loss_runs"])
    except PdfReadError as e:
        # The user uploaded a broken or scanned PDF -> they need to fix it (400)
        return JSONResponse(
            status_code=400,
            content={"status": "error", "error": f"Could not read a PDF: {e}"},
        )
    except AIReadError as e:
        # Sarvam had a problem -> not the user's fault (502 = "problem with an outside service")
        return JSONResponse(
            status_code=502,
            content={"status": "error", "error": str(e)},
        )
    # Step 4: cross-check the documents against each other
    # (do they agree? is anything missing?) -> a list of flags
    flags = run_crosschecks(application_data, property_schedule_data, loss_runs_data)

    # Step 5: check Tarnfield's rules (state, size, claims, business type)
    # and ADD any broken rules to the same flags list
    try:
        flags += run_rule_checks(application_data, property_schedule_data, loss_runs_data)
    except RuleCheckError as e:
        # Sarvam couldn't judge the business type -> stop here.
        # We never let a business through just because the AI failed.
        return JSONResponse(
            status_code=502,
            content={"status": "error", "error": str(e)},
        )

    # Step 6a: decide the verdict from the flags (Python only, never AI)
    verdict = decide_verdict(flags)

    # Step 6b: write the underwriter summary + broker email
    # (Sarvam writes it; if Sarvam fails, a simple template is used instead)
    report = write_report(verdict, application_data, property_schedule_data, contents["email"])

    # The final triage report: most important things first
    return {
        "status": "done",
        "verdict": verdict["verdict"],             # GREEN / AMBER / RED
        "verdict_reason": verdict["reason"],       # one line: why
        "summary": report["summary"],              # 2-3 sentences for the underwriter
        "broker_email": report["broker_email"],    # ready-to-send email: to, subject, body
        "written_by": report["written_by"],        # "sarvam" or "template"
        "flag_count": len(flags),
        "flags": flags,                            # every problem found, with sources
        "application": application_data,          # raw details, for anyone who wants to dig in
        "property_schedule": property_schedule_data,
        "loss_runs": loss_runs_data,
    }


# ---------------------------------------------------------------------------
# The web page (frontend/ folder)
# ---------------------------------------------------------------------------
# Serve the frontend at "/" so ONE server gives both the page and the API:
#     http://127.0.0.1:8000/          -> the web page (frontend/index.html)
#     http://127.0.0.1:8000/triage    -> the API
# This is how it runs on Render (one service, one link, no CORS needed).
#
# Must stay at the BOTTOM of this file: the API routes above are checked first,
# and anything they don't match falls through to the frontend files.
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"   # insurance-submission/frontend
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")