"""
Step 6b - Write it up: a summary for the underwriter + an email to the broker.

Sarvam writes the words; Python has ALREADY decided the verdict (Step 6a).
Sarvam is only given the facts and the verdict, and is told:
    - mention only the issues we found (never invent any)
    - never change the verdict
    - never quote prices or promise cover

If Sarvam fails, we fall back to a simple message written by Python, so the
verdict ALWAYS comes back. (Safe here because the AI only affects the wording,
not the decision.)
"""

import re 

from app.checks.crosscheck import money
from app.services import sarvam

# ---------------------------------------------------------------------------
# Instructions for Sarvam
# ---------------------------------------------------------------------------
WRITER_INSTRUCTIONS = """You write for the underwriting team at Tarnfield Commercial Insurance.
You are given facts about one insurance submission, the triage verdict, and the issues found.

Reply with ONLY a JSON object, no other text, in exactly this shape:
{"summary": string, "email_subject": string, "email_body": string}

"summary": 2-3 sentences for the underwriter: what the business is, where it is,
its total insured value, and the verdict with the main reasons.

"email_body": a short, polite, professional email to the broker, signed "Tarnfield Underwriting Team".
- GREEN: thank them and confirm everything was received and passed to an underwriter.
- AMBER: thank them and list each item to fix or confirm as a bullet point starting with "- ". Ask them to reply with it.
  Do NOT say it has been passed to an underwriter: we need these items first.
- RED: thank them and politely decline, briefly explaining why it is outside our appetite. Do NOT ask for more documents.

Rules:
- Mention ONLY the issues given. Never invent issues.
- Never change the verdict.
- Never quote prices, premiums or promise coverage.
- Start the email with "Hi <broker first name>," if a first name is given, otherwise "Hello,"."""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Why Python, not AI: the "From:" line always has the same format, and the email
# address must be exact (an AI typo would send the email to the wrong person).
# Possible improvement: if there's no name in "From:", let Sarvam find it in the signature.
def get_broker(email_bytes: bytes) -> dict:
    """Read who sent the submission from the email's "From:" line.
    "From: Paul Kowalski <pkowalski@lakeshoreins.example>"
        -> {"name": "Paul Kowalski", "first_name": "Paul", "email": "pkowalski@lakeshoreins.example"}

    If there's no From line, everything is left blank (the email then starts "Hello,").
    """
    text = email_bytes.decode("utf-8", errors="replace")   # never crash on odd characters
    for line in text.splitlines():
        if line.lower().startswith("from:"):
            value = line[5:].strip()                        # "Paul Kowalski <pkowalski@...>"
            match = re.match(r"(.*?)\s*<(.+?)>", value)     # split "Name <address>"
            if match:
                name, address = match.group(1).strip(), match.group(2).strip()
            else:
                name, address = "", value                   # only an address was given
            return {"name": name, "first_name": name.split()[0] if name else "", "email": address}
    return {"name": "", "first_name": "", "email": ""}


def build_facts(verdict: dict, application: dict, schedule: dict, broker: dict) -> str:
    """Put together the facts Sarvam is allowed to use, as plain text."""
    issues = "\n".join(f"- {f['message']}" for f in verdict["key_flags"]) or "- None"
    return (
        f"Business: {application.get('business_name')}\n"
        f"Business type: {application.get('business_type')}\n"
        f"State: {application.get('state')}\n"
        f"Buildings: {schedule.get('location_count')}\n"
        f"Total insured value: {money(schedule.get('total_insured_value') or 0)}\n"
        f"Verdict: {verdict['verdict']} ({verdict['reason']})\n"
        f"Issues:\n{issues}\n"
        f"Broker first name: {broker['first_name'] or 'unknown'}"
    )

def fallback_report(verdict: dict, application: dict, broker: dict) -> dict:
    """A simple ready-made message, used only if Sarvam fails."""
    business = application.get("business_name") or "the submission"
    greeting = f"Hi {broker['first_name']}," if broker["first_name"] else "Hello,"
    issues = "\n".join(f"- {f['message']}" for f in verdict["key_flags"])

    if verdict["verdict"] == "GREEN":
        middle = "Thank you. We have received everything and passed it to an underwriter."
    elif verdict["verdict"] == "AMBER":
        middle = f"Thank you. Before we can quote, please send or confirm the following:\n{issues}"
    else:
        middle = f"Thank you, but this risk is outside our appetite for the following reason(s):\n{issues}"

    return {
        "summary": f"{business}: {verdict['verdict']}. {verdict['reason']}",
        "email_subject": f"Re: {business} - {verdict['verdict']}",
        "email_body": f"{greeting}\n\n{middle}\n\nKind regards,\nTarnfield Underwriting Team",
    }

# ---------------------------------------------------------------------------
# Main function
# ---------------------------------------------------------------------------

def write_report(verdict: dict, application: dict, schedule: dict, email_bytes: bytes) -> dict:
    """Write the underwriter summary and the broker email.

    In plain words: "Find out who the broker is, give Sarvam the facts and the verdict,
    and get back a short summary + a ready-to-send email. If Sarvam fails, use a
    simple template instead."
    """
    broker = get_broker(email_bytes)

    try:
        text = sarvam.chat_json(WRITER_INSTRUCTIONS, build_facts(verdict, application, schedule, broker))
        report = {
            "summary": str(text.get("summary") or "").strip(),
            "email_subject": str(text.get("email_subject") or "").strip(),
            "email_body": str(text.get("email_body") or "").strip(),
        }
        # Any part missing? Treat it as a failure and use the template
        if not all(report.values()):
            raise ValueError("Sarvam left part of the report empty")
        written_by = "sarvam"
    except Exception:
        report = fallback_report(verdict, application, broker)
        written_by = "template"

    return {
        "summary": report["summary"],
        "broker_email": {
            "to": f"{broker['name']} <{broker['email']}>" if broker["name"] else broker["email"],
            "subject": report["email_subject"],
            "body": report["email_body"],
        },
        "written_by": written_by,   # shows whether Sarvam or the fallback template wrote it
    }