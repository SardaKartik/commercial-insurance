# Tarnfield Triage Desk

An AI agent that triages commercial insurance submissions for **Tarnfield Commercial Insurance** (a fictional insurer).

A broker emails an application form, a list of buildings and a claims history. Today an assistant spends about **45 minutes** typing it all in, and only then finds that values don't match, something is missing, or the business is one Tarnfield doesn't insure.

This agent reads the documents and, in **about 2 seconds**, returns:

- a **verdict**: 🟢 GREEN (send to an underwriter) · 🟡 AMBER (ask the broker to fix something) · 🔴 RED (politely decline)
- every **problem found**, each saying which document it came from
- a short **summary** for the underwriter
- a **ready-to-send email** to the broker

A person always makes the final decision; the agent does the reading, checking and drafting.

> Built as a practice/demo project. All businesses, brokers and insurers are made up.

---

## How it works

![Architecture](docs/architecture.svg)

**From documents to decision:** [`docs/data-flow.svg`](docs/data-flow.svg) shows what the broker uploads, what the agent pulls out of each file, what it compares and checks, and what it gives back.

One endpoint, `POST /triage`, takes 4 uploaded files and runs 6 steps:

| Step | What happens | Who does it |
|---|---|---|
| 1. Check uploads | All 4 files there, not empty, right type? If not: "Please upload all required files." | Python |
| 2. Read the Excel | Each building's address, year built, sprinklers and values; adds up the total itself | Python (`openpyxl`) |
| 3. Read the PDFs | Pulls the text out, then Sarvam fills in a fixed form (application details, every claim) | Python (`pypdf`) + Sarvam |
| 4. Cross-check | Do the documents agree (totals, buildings, addresses, years)? Anything missing (5 years of claims, signature, sprinkler info)? | Python |
| 5. Rules | Approved state? Under $25M? At most 4 claims? No claim over $250K? Not a banned business type? | Python + Sarvam (business type only) |
| 6. Verdict + write-up | Python picks GREEN / AMBER / RED; Sarvam writes the summary and broker email | Python + Sarvam |

**Design principle: AI reads and writes, Python decides.**
- Sarvam is only used where judgment is needed: reading free-form PDFs, deciding "is this really a nightclub?", and writing friendly text.
- Every Sarvam answer is checked by Python before it's used (valid JSON, known categories, numbers cleaned).
- The verdict is a fixed Python rule, so the same flags always give the same answer:
  - any `OUT_OF_APPETITE` flag → **RED**
  - otherwise any other flag → **AMBER**
  - no flags → **GREEN**
- If Sarvam fails while reading or judging, the request stops with a clear error (a business is never approved just because the AI failed). If it fails while *writing*, a simple Python template is used instead, so the verdict still comes back.

The rules come from [`tarnfield_appetite_guide.md`](tarnfield_appetite_guide.md).

---

## Setup (one time)

Needs Python 3.12 and a Sarvam API key from <https://dashboard.sarvam.ai>.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # then open .env and paste your key after SARVAM_API_KEY=
```

`.env` holds your key and is ignored by git. Never share it.

## Run

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

### Option A: the web page (easiest)

Open <http://127.0.0.1:8000>. The backend serves the web page too, so nothing else needs starting.

Drop the 4 files from any folder in `submissions/` onto the page (or choose them one by one) and click **Run triage**. You'll see the verdict, the summary, every problem with its source, the draft broker email (with a **Copy email** button), and what the agent read.

The frontend is plain HTML, CSS and JavaScript in [`frontend/`](frontend/): no npm, no build step.

*Working on the frontend on its own?* You can also serve it separately with `cd frontend` then `python -m http.server 5500`, and open <http://localhost:5500>. It then calls the API on port 8000, which allows this through CORS for `localhost:5500` only.

### Option B: the API docs page

Open <http://127.0.0.1:8000/docs> → **POST /triage** → **Try it out** → upload the 4 files from any folder in `submissions/` → **Execute**.

| Endpoint | What it does |
|---|---|
| `GET /health` | Is the server running? |
| `GET /health/llm` | Sends "hi" to Sarvam: is the AI reachable? |
| `POST /triage` | Upload `email` (.txt), `application` (.pdf), `property_schedule` (.xlsx), `loss_runs` (.pdf) → triage report |

Example response (shortened):

```json
{
  "status": "done",
  "verdict": "AMBER",
  "verdict_reason": "In appetite, but 2 paperwork issue(s) need fixing before quoting.",
  "summary": "Maple Street Dental Group PC is a dental office in Michigan ...",
  "broker_email": {
    "to": "Paul Kowalski <pkowalski@lakeshoreins.example>",
    "subject": "Submission Review: Maple Street Dental Group PC",
    "body": "Hi Paul,\n\n... please address the following items:\n- Claims history covers only 3 year(s) ...\n- The application is not signed. ..."
  },
  "written_by": "sarvam",
  "flag_count": 2,
  "flags": [
    {"type": "MISSING_INFO", "message": "Claims history covers only 3 year(s) (2024-2026); 5 years are required.", "sources": ["loss_runs.pdf"]},
    {"type": "MISSING_INFO", "message": "The application is not signed.", "sources": ["application.pdf"]}
  ],
  "application": {"...": "..."},
  "property_schedule": {"...": "..."},
  "loss_runs": {"...": "..."}
}
```

## Test: the scoreboard

With the server running, in a second terminal:

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\scoreboard.py
```

It sends all 8 fake submissions through `/triage` and marks the results against [`answer_key.json`](answer_key.json):

```
Verdicts correct:            8/8
Planted issues caught:       11/11
False alarms:                0
Average time per submission: 2.0s
```

| Submission | Planted problem | Expected |
|---|---|---|
| Joe's Bakery (OH) | none | 🟢 GREEN |
| Lone Star Storage (TX) | Application total $5M vs building list $7.25M | 🟡 AMBER |
| Club Neon (FL) | Nightclub: banned business type | 🔴 RED |
| Maple Street Dental (MI) | Only 3 years of claims; application not signed | 🟡 AMBER |
| Ridgeview Furniture (NC) | Year built 1998 vs 1989; address 123 vs 132; sprinkler blank | 🟡 AMBER |
| Harborview Hotels (GA) | $37.9M, over the $25M limit | 🔴 RED |
| Golden Coast Bistro (CA) | California is not an approved state | 🔴 RED |
| Prairie Auto Parts (IN) | 6 claims (max 4); one $620K claim (max $250K) | 🔴 RED |

Each run makes 4 small Sarvam calls per submission (a few rupees in total).

Saved results from past runs are in [`results/`](results/):
- `scoreboard_<date>.txt`: the scorecard from one run
- `reports_<date>/`: the full triage report for every submission. Start at `index.md`; each submission has a readable `.md` (verdict, problems, summary, draft broker email, what the agent read) and the raw `.json` returned by `/triage`.

To re-create the fake submissions and answer key: `python generate_submissions.py` (needs `reportlab` and `openpyxl`).

---

## Deploy to Render (free)

[`render.yaml`](render.yaml) describes **one free web service** that runs the API *and* serves the web page, so you get a single link and no CORS setup.

1. Push this repo to GitHub (`.env` is ignored, so your key is never uploaded).
2. On <https://render.com>, sign in and connect your GitHub account.
3. **New → Blueprint** → pick this repository. Render reads `render.yaml`.
4. When asked, paste your Sarvam key into **`SARVAM_API_KEY`**. Render stores it as a secret.
5. Wait for the first build (a few minutes), then open the service's `https://….onrender.com` link.

Every push to `main` redeploys automatically.

**Free plan notes**
- The service **sleeps after 15 minutes** without visitors; the next visit takes **about a minute** to wake it. Open the link a minute before a demo.
- Anyone with the link can run triage, and each run uses your Sarvam credit (4 small calls). Share the link only with people you trust.

---

## Project layout

```
insurance-submission/
├── README.md                     you are here
├── render.yaml                   how Render builds and runs the app (one free web service)
├── docs/architecture.svg         how it works, as a diagram
├── tarnfield_appetite_guide.md   Tarnfield's rulebook (what it will and won't insure)
├── submissions/                  8 fake broker submissions (4 files each)
├── answer_key.json               correct answers, used by the scoreboard
├── results/                      saved scoreboard results + full triage reports and emails
├── frontend/                     simple web page that calls the API (no build step)
│   ├── index.html                the page layout
│   ├── styles.css                the look (light + dark mode)
│   └── app.js                    uploads the files to POST /triage and shows the result
├── generate_submissions.py       re-creates submissions/ and answer_key.json
└── backend/
    ├── app/
    │   ├── main.py               the API: health checks + POST /triage (runs steps 1-6)
    │   ├── services/             code that READS or WRITES
    │   │   ├── upload_check.py   step 1: all 4 files present and the right type?
    │   │   ├── excel_reader.py   step 2: read the building list
    │   │   ├── pdf_reader.py     step 3: read the application and claims history
    │   │   ├── report_writer.py  step 6b: summary + broker email
    │   │   └── sarvam.py         every Sarvam call goes through here
    │   └── checks/               code that JUDGES
    │       ├── crosscheck.py     step 4: do the documents agree? anything missing?
    │       ├── rules.py          step 5: Tarnfield's rules
    │       └── verdict.py        step 6a: GREEN / AMBER / RED
    ├── scripts/scoreboard.py     one-command test against the answer key
    ├── requirements.txt
    └── .env.example              template for your Sarvam key
```

---

## Future improvements

Ideas we chose not to build yet:

- **AI column mapper for unfamiliar Excel files.** Today the Excel reader knows a fixed list of column names ("Building Value", "Bldg Limit", ...). When a broker uses names it doesn't know ("Bldg Value", "Yr Constructed"), send *only the header row* to Sarvam and ask "which column is which?", check the answer in Python, and keep Python reading all the numbers. If key columns still can't be found, flag AMBER ("please resend the building list"). Add a 9th test submission with odd column names to prove it. A `TODO (Step 2b)` comment in `excel_reader.py` marks where it plugs in.
- **Scanned PDFs.** `pypdf` can only read typed PDFs. For scanned or photographed documents, switch `pdf_reader.py` to Sarvam's Document AI, which reads the image itself. Only that one file would change.
- **Match buildings by address, not order.** Cross-checks compare building 1 with building 1, 2 with 2. A broker listing buildings in a different order would cause false alarms.
- **Broker name from the email signature.** When the "From:" line has only an address, let Sarvam find the first name in the signature (the address itself stays read by Python, because it must be exact).
- **Non-blocking Sarvam calls.** The Sarvam calls currently block the server while they run; fine for a demo, but many users at once would need async calls.
