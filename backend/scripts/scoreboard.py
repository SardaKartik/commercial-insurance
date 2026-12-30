"""
Step 7 - Scoreboard: prove the agent works, with one command.

Like marking an exam with an answer sheet:
    1. Take every fake submission in submissions/   (the exam questions)
    2. Send each one to POST /triage, exactly like a real user would
    3. Compare the agent's answers with answer_key.json   (the answer sheet)
    4. Print a scorecard

For each submission it checks:
    - Right verdict?                 (GREEN / AMBER / RED)
    - Every planted problem caught?  (by flag type)
    - No false alarms?               (no problems flagged that weren't planted)

How to run (the server must be running first):
    Terminal 1:  cd backend
                 uvicorn app.main:app --reload
    Terminal 2:  cd backend
                 .\\.venv\\Scripts\\python.exe scripts\\scoreboard.py

Each run makes 4 small Sarvam calls per submission (a few rupees in total).
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
TRIAGE_URL = "http://127.0.0.1:8000/triage"

# This file lives at: insurance-submission/backend/scripts/scoreboard.py
# parents[2] = insurance-submission (the project folder)
PROJECT_DIR = Path(__file__).resolve().parents[2]
SUBMISSIONS_DIR = PROJECT_DIR / "submissions"
ANSWER_KEY = PROJECT_DIR / "answer_key.json"

# The 4 upload boxes on /triage and the file that goes in each one
UPLOAD_FILES = {
    "email": "email.txt",
    "application": "application.pdf",
    "property_schedule": "property_schedule.xlsx",
    "loss_runs": "loss_runs.pdf",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def send_to_agent(folder: Path) -> tuple[dict, float]:
    """Upload one submission's 4 files to /triage. Returns (response, seconds taken)."""
    files = {box: open(folder / name, "rb") for box, name in UPLOAD_FILES.items()}
    try:
        start = time.perf_counter()
        response = httpx.post(TRIAGE_URL, files=files, timeout=240)
        seconds = time.perf_counter() - start
    finally:
        for f in files.values():   # always close the files, even if the request fails
            f.close()

    if response.status_code != 200:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
    return response.json(), seconds


def compare_issues(expected: list[str], found: list[str]) -> tuple[int, int, list[str]]:
    """Compare the planted problem types with the ones the agent found.

    Counter counts how many of each type, e.g. ["MISSING_INFO", "MISSING_INFO"] -> {"MISSING_INFO": 2}.
        caught       = planted problems the agent found
        false_alarms = problems the agent found that weren't planted
        missed       = planted problems the agent did NOT find
    """
    expected_count, found_count = Counter(expected), Counter(found)
    caught = sum((expected_count & found_count).values())        # in both
    false_alarms = sum((found_count - expected_count).values())  # found, but not planted
    missed = list((expected_count - found_count).elements())     # planted, but not found
    return caught, false_alarms, missed


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    answer_key = json.loads(ANSWER_KEY.read_text(encoding="utf-8"))

    # Is the server running? Check before spending any Sarvam calls.
    try:
        httpx.get(TRIAGE_URL.replace("/triage", "/health"), timeout=5)
    except httpx.HTTPError:
        print("The agent isn't running. Start it first:\n"
              "    cd backend\n    uvicorn app.main:app --reload")
        return 1

    print("\nTarnfield Triage Desk: Scoreboard")
    print("=" * 92)
    print(f"{'Submission':38s}{'Expected':10s}{'Agent':8s}{'Issues caught':15s}{'False alarms':14s}Result")
    print("-" * 92)

    totals = {"verdicts": 0, "caught": 0, "planted": 0, "false_alarms": 0, "seconds": 0.0, "count": 0}
    problems = []   # details of anything that went wrong, printed at the end

    for folder in sorted(p for p in SUBMISSIONS_DIR.iterdir() if p.is_dir()):
        sub_id = folder.name.split("_")[0]                      # "SUB-001_joes_bakery" -> "SUB-001"
        key = answer_key.get(sub_id)
        if key is None:
            continue                                            # no answer for it -> can't mark it

        label = f"{sub_id} {key['business'][:29]}"
        try:
            result, seconds = send_to_agent(folder)
        except Exception as e:
            print(f"{label:38s}{key['expected_verdict']:10s}{'ERROR':8s}{'':15s}{'':14s}FAIL")
            problems.append(f"{sub_id}: {e}")
            continue

        # Planted problem types from the answer key, e.g. "VALUE_MISMATCH: ..." -> "VALUE_MISMATCH"
        expected_types = [issue.split(":")[0] for issue in key["planted_issues"]]
        found_types = [flag["type"] for flag in result["flags"]]
        caught, false_alarms, missed = compare_issues(expected_types, found_types)

        verdict_ok = result["verdict"] == key["expected_verdict"]
        passed = verdict_ok and not missed and false_alarms == 0

        print(f"{label:38s}{key['expected_verdict']:10s}{result['verdict']:8s}"
              f"{f'{caught}/{len(expected_types)}':15s}{false_alarms:<14d}{'PASS' if passed else 'FAIL'}")

        # Keep a running total
        totals["verdicts"] += verdict_ok
        totals["caught"] += caught
        totals["planted"] += len(expected_types)
        totals["false_alarms"] += false_alarms
        totals["seconds"] += seconds
        totals["count"] += 1

        # Remember what went wrong, so we can show exactly where to look
        if not verdict_ok:
            problems.append(f"{sub_id}: verdict was {result['verdict']}, expected {key['expected_verdict']}")
        if missed:
            problems.append(f"{sub_id}: missed {', '.join(missed)}")
        if false_alarms:
            extra = [f["message"] for f in result["flags"]]
            problems.append(f"{sub_id}: {false_alarms} false alarm(s). Flags found: {extra}")

    # ---- Summary ----
    count = totals["count"] or 1
    print("=" * 92)
    print(f"Verdicts correct:            {totals['verdicts']}/{len(answer_key)}")
    print(f"Planted issues caught:       {totals['caught']}/{totals['planted']}")
    print(f"False alarms:                {totals['false_alarms']}")
    print(f"Average time per submission: {totals['seconds'] / count:.1f}s")

    if problems:
        print("\nWhat went wrong:")
        for p in problems:
            print(f"  - {p}")
        return 1

    print("\nAll submissions passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())   # exit code 0 = all passed, 1 = something failed
