"""All calls to Sarvam go through this file."""
import json 
import os
from functools import lru_cache
from pathlib import Path

from sarvamai import SarvamAI

CHAT_MODEL = "sarvam-105b-conversations"

# Load backend/.env into the environment (tiny loader, no extra dependency).
_env_file = Path(__file__).resolve().parents[2] / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        if "=" in _line and not _line.strip().startswith("#"):
            _key, _value = _line.split("=", 1)
            os.environ.setdefault(_key.strip(), _value.strip())


@lru_cache
def get_client() -> SarvamAI:
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise RuntimeError("SARVAM_API_KEY is not set. Paste your key into backend/.env.")
    return SarvamAI(api_subscription_key=api_key)


def chat(message: str) -> str:
    """Send one message to Sarvam and return the reply text."""
    response = get_client().chat.completions(
        model=CHAT_MODEL,
        messages=[{"role": "user", "content": message}],
    )
    return response.choices[0].message.content


def chat_json(instructions: str, text: str) -> dict:
    """Send instructions + a document's text to Sarvam and get back a dictionary.

    instructions = the "system" message: what to pull out and in what shape
    text         = the document text Sarvam should read

    Used by Step 3 to read the application form and the claims history.
    """
    response = get_client().chat.completions(
        model = CHAT_MODEL,
        temperature = 0, # 0 = precise and repeatable, no creativity
        response_format = {"type": "json_object"},    # ask Sarvam to reply with JSON only
        messages=[
            {"role": "system", "content": instructions},   # the rules
            {"role": "user", "content": text},             # the document
        ],
    )
    reply = response.choices[0].message.content or ""

    # Safety net: if Sarvam adds any chatter around the JSON,
    # keep only the part from the first "{" to the last "}".
    start, end = reply.find("{"), reply.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("Sarvam did not reply with JSON")

    # Turn the JSON text into a Python dictionary
    return json.loads(reply[start:end + 1])
