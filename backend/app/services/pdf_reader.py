"""
step 3 - Read the PDFs with Sarvam 

Two of the uploaded files are PDFs:
    application.pdf  -> who the business is, where, how much cover, signed or not
    loss_runs.pdf    -> every claim the business made in past years

For each PDF we do 2 stages:
    1. Python pulls the TEXT out of the PDF (like Ctrl+A, Ctrl+C)
    2. Sarvam reads that text and fills in a neat form (a dictionary)

Then Python CHECKS and cleans Sarvam's answer before anything uses it.
This step only READS the facts. Judging them (e.g. "only 3 years of claims
is a problem") happens in Step 4.
"""

from io import BytesIO
from pypdf import PdfReader
from app.services import sarvam

# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class PdfReadError(Exception):
    """The PDF couldn't be opened, or has no text in it (e.g. a scanned image)."""

class AIReadError(Exception):
    """Sarvam couldn't be reached, or gave an answer we can't use."""

# ---------------------------------------------------------------------------
# Instructions for Sarvam
#
# These tell Sarvam exactly what to pull out and in what shape.
# Key rules: copy what's written, never guess, use null if it's missing.
# ---------------------------------------------------------------------------

APPLICATION_INSTRUCTIONS = """You extract data from a commercial insurance application form.
Reply with ONLY a JSON object, no other text, in exactly this shape:
{
  "business_name": string or null,
  "business_type": string or null,
  "description": string or null,
  "state": string or null,
  "total_insured_value": number or null,
  "locations": [
    {"address": string, "city": string or null, "state": string or null,
     "construction": string or null, "year_built": number or null, "sprinklered": "Y" or "N" or null}
  ],
  "signature_text": string or null
}
Rules:
- Copy values exactly as written in the document. Never guess or invent.
- If a value is not in the document, use null.
- Numbers must be plain numbers (2200000, not "$2,200,000").
- "state" is the 2-letter state of the mailing address.
- "sprinklered": "Y" for Yes, "N" for No, null if blank.
- "signature_text": copy the exact text written next to "Applicant signature". If nothing is written there, use null."""

LOSS_RUN_INSTRUCTIONS = """You extract data from an insurance loss run (claims history) report.
Reply with ONLY a JSON object, no other text, in exactly this shape:
{
  "years_covered": [list of policy years as numbers, e.g. 2022, 2023],
  "claims": [
    {"date": "YYYY-MM-DD", "type": string, "description": string, "amount": number, "status": string}
  ]
}
Rules:
- Include every policy period listed, even ones with no losses.
- Include every claim. Never invent claims.
- "amount" is the total incurred as a plain number (27900, not "$27,900").
- If there are no claims at all, use an empty list."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def extract_text(file_bytes: bytes, document_name: str) -> str:
    """Stage 1: pull all the text out of a PDF (it's never saved to disk)."""
    try:
        reader = PdfReader(BytesIO(file_bytes))
        # Join the text of every page into one long string
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:
        raise PdfReadError(f"The {document_name} could not be opened as a PDF")

    # A scanned/photographed PDF has no text inside, only an image
    if not text.strip():
        raise PdfReadError(f"No text found in the {document_name} (it may be a scanned image)")
    return text

def ask_sarvam(instructions: str, text: str, document_name: str) -> dict:
    """Stage 2: ask Sarvam to fill in the form. Any failure becomes a clear AIReadError."""
    try:
        return sarvam.chat_json(instructions, text)
    except Exception as e:
        raise AIReadError(f"Sarvam could not read the {document_name}: {e}")


def to_number(value): 
    """Clean a number Sarvam gave us: 2200000, "2,200,000" and "$2,200,000" all -> a number.
    Returns None if it's blank or not a number at all.
    """
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        return float(str(value).replace("$", "").replace(",", "").strip())
    except ValueError:
        return None


def to_yes_no(value):
    """Clean a sprinkler answer: "Y"/"Yes" -> "Y", "N"/"No" -> "N", anything else -> None."""
    text = str(value).strip().upper() if value is not None else ""
    if text in ("Y", "YES"):
        return "Y"
    if text in ("N", "NO"):
        return "N"
    return None

# ---------------------------------------------------------------------------
# Main functions
# ---------------------------------------------------------------------------

def read_application(file_bytes: bytes) -> dict:
    """Read the application form and return its key details."""
    text = extract_text(file_bytes, "application")
    data = ask_sarvam(APPLICATION_INSTRUCTIONS, text, "application")

    # Check and clean each building. Skip anything that doesn't even have an address.
    locations = []
    for loc in data.get("locations") or []:
        if not isinstance(loc, dict) or not loc.get("address"):
            continue
        year = to_number(loc.get("year_built"))
        locations.append({
            "address": str(loc["address"]).strip(),
            "city": loc.get("city"),
            "state": loc.get("state"),
            "construction": loc.get("construction"),
            "year_built": int(year) if year else None,
            "sprinklered": to_yes_no(loc.get("sprinklered")),
        })

    # Sarvam only COPIES what's written next to "Applicant signature".
    # Python decides "signed": any text there = signed, nothing = not signed.
    # (When we asked Sarvam for true/false directly, it wrongly said "signed" for a blank form.)
    signature = str(data.get("signature_text") or "").strip()

    return {
        "business_name": data.get("business_name"),
        "business_type": data.get("business_type"),
        "description": data.get("description"),
        "state": data.get("state"),
        "total_insured_value": to_number(data.get("total_insured_value")),
        "locations": locations,
        "signature_text": signature or None,
        "signed": bool(signature),
    }

def read_loss_runs(file_bytes: bytes) -> dict:
    """Read the claims history and return the years covered + every claim."""
    text = extract_text(file_bytes, "loss runs")
    data = ask_sarvam(LOSS_RUN_INSTRUCTIONS, text, "loss runs")

    # Clean the years: turn each into a whole number, drop blanks/duplicates, sort them
    years = set()
    for value in data.get("years_covered") or []:
        year = to_number(value)
        if year:
            years.add(int(year))

    # Check and clean each claim
    claims = []
    for claim in data.get("claims") or []:
        if not isinstance(claim, dict):
            continue
        claims.append({
            "date": claim.get("date"),
            "type": claim.get("type"),
            "description": claim.get("description"),
            "amount": to_number(claim.get("amount")) or 0,
            "status": claim.get("status"),
        })

    return {
        "years_covered": sorted(years),
        "claim_count": len(claims),
        "claims": claims,
    }
