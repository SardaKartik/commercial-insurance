"""
Generates fake broker submissions for Tarnfield Commercial Insurance (fictional).

Each submission is a folder containing what a broker would email us:
    email.txt               - the broker's covering email
    application.pdf         - the business's insurance application form
    property_schedule.xlsx  - list of buildings and their values (SOV)
    loss_runs.pdf           - claims history from the previous insurer(s)

Some submissions are clean; others have mistakes planted on purpose.
The planted mistakes are recorded in answer_key.json so we can later
score whether our AI caught them. (Don't show answer_key.json to the AI!)

Run:  python generate_submissions.py
"""

import json
import shutil
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).parent / "submissions"
styles = getSampleStyleSheet()


# ---------------------------------------------------------------------------
# The fake businesses. Everything the documents show comes from here.
# "app_overrides" lets the application disagree with the property schedule
# (that's how we plant mismatches).
# ---------------------------------------------------------------------------

def loc(addr, city, state, zip_, occ, constr, year, stories, sqft, sprk, bldg, cont, bi):
    return dict(addr=addr, city=city, state=state, zip=zip_, occ=occ, constr=constr,
                year=year, stories=stories, sqft=sqft, sprk=sprk,
                bldg=bldg, cont=cont, bi=bi)


SUBMISSIONS = [
    {
        "id": "SUB-001",
        "slug": "joes_bakery",
        "business": "Joe's Family Bakery LLC",
        "dba": "Joe's Bakery",
        "description": "Retail bakery and cafe. Bread, pastries and coffee baked and sold on site. Seating for 30.",
        "class_code": "Bakery - retail with on-site baking",
        "years_in_business": 14,
        "employees": 22,
        "revenue": 2_100_000,
        "broker": ("Buckeye Risk Partners", "Megan Holt", "mholt@buckeyerisk.example"),
        "effective": "2027-03-01",
        "gl_limits": "$1,000,000 per occurrence / $2,000,000 aggregate",
        "prior_carrier": "Bluegate Mutual Insurance Co.",
        "locations": [
            loc("418 High Street", "Columbus", "OH", "43215", "Bakery / cafe", "Joisted masonry",
                1978, 2, 6_200, "Y", 1_450_000, 320_000, 400_000),
            loc("77 Commerce Park Dr", "Columbus", "OH", "43219", "Commercial kitchen / storage", "Non-combustible",
                2006, 1, 4_800, "Y", 980_000, 410_000, 150_000),
        ],
        "losses": {
            2022: [],
            2023: [("2023-08-14", "Property", "Oven fire, smoke damage to kitchen", 18_400, "Closed")],
            2024: [],
            2025: [("2025-01-09", "General Liability", "Customer slip on wet floor", 6_750, "Closed")],
            2026: [],
        },
        "signed": True,
        "email_body": "Please find attached the renewal submission for Joe's Family Bakery. "
                      "Application, SOV and 5 years of loss runs are attached. "
                      "Clean account, long-time client. Looking for a quote by end of month.",
        "answer_key": {"expected_verdict": "GREEN", "planted_issues": []},
    },
    {
        "id": "SUB-002",
        "slug": "lone_star_storage",
        "business": "Lone Star Storage & Distribution Inc.",
        "dba": "Lone Star Storage",
        "description": "Dry goods warehousing and distribution for regional grocery chains. No refrigerated storage. No hazardous materials.",
        "class_code": "Warehouse - general merchandise",
        "years_in_business": 9,
        "employees": 48,
        "revenue": 6_800_000,
        "broker": ("Pecos Insurance Brokers", "Ray Delgado", "rdelgado@pecosib.example"),
        "effective": "2027-02-15",
        "gl_limits": "$1,000,000 per occurrence / $2,000,000 aggregate",
        "prior_carrier": "Northline Casualty Company",
        "locations": [
            loc("2200 Irving Blvd", "Dallas", "TX", "75207", "Warehouse", "Non-combustible",
                1995, 1, 85_000, "Y", 3_400_000, 1_200_000, 300_000),
            loc("910 Industrial Ln", "Grand Prairie", "TX", "75050", "Warehouse", "Masonry non-combustible",
                2011, 1, 52_000, "Y", 1_750_000, 450_000, 150_000),
        ],
        # Application claims a total insured value of $5,000,000, but the SOV adds up to $7,250,000.
        "app_overrides": {"total_insured_value": 5_000_000},
        "losses": {
            2022: [],
            2023: [],
            2024: [("2024-05-22", "Property", "Hail damage to roof", 41_200, "Closed")],
            2025: [],
            2026: [],
        },
        "signed": True,
        "email_body": "New business submission for Lone Star Storage. They're unhappy with their "
                      "current carrier's renewal increase. App, SOV and loss runs attached.",
        "answer_key": {
            "expected_verdict": "AMBER",
            "planted_issues": [
                "VALUE_MISMATCH: application total insured value $5,000,000 vs property schedule total $7,250,000",
            ],
        },
    },
    {
        "id": "SUB-003",
        "slug": "neon_nights",
        "business": "Neon Nights Entertainment LLC",
        "dba": "Club Neon",
        "description": "Nightclub with live DJ, full bar and dance floor. Open Thursday to Sunday, 9pm to 3am. Capacity 450.",
        "class_code": "Nightclub / bar with entertainment",
        "years_in_business": 4,
        "employees": 35,
        "revenue": 3_900_000,
        "broker": ("Coastal Edge Insurance", "Tanya Brooks", "tbrooks@coastaledge.example"),
        "effective": "2027-01-20",
        "gl_limits": "$1,000,000 per occurrence / $2,000,000 aggregate",
        "prior_carrier": "Seaboard Specialty Insurance",
        "locations": [
            loc("1150 Washington Ave", "Miami Beach", "FL", "33139", "Nightclub", "Masonry non-combustible",
                1987, 2, 11_000, "Y", 2_800_000, 650_000, 900_000),
        ],
        "losses": {
            2022: [("2022-11-05", "General Liability", "Patron injured in altercation", 85_000, "Closed")],
            2023: [],
            2024: [("2024-03-17", "General Liability", "Patron fall on stairs", 22_500, "Closed")],
            2025: [],
            2026: [],
        },
        "signed": True,
        "email_body": "Submission for Club Neon, a popular venue in South Beach. Owner has been "
                      "in hospitality for 15 years. Docs attached, need terms quickly.",
        "answer_key": {
            "expected_verdict": "RED",
            "planted_issues": ["OUT_OF_APPETITE: nightclubs / bars are an excluded class"],
        },
    },
    {
        "id": "SUB-004",
        "slug": "maple_street_dental",
        "business": "Maple Street Dental Group PC",
        "dba": "Maple Street Dental",
        "description": "General and cosmetic dental practice. 6 treatment rooms, on-site X-ray.",
        "class_code": "Dental office",
        "years_in_business": 11,
        "employees": 17,
        "revenue": 3_200_000,
        "broker": ("Lakeshore Insurance Agency", "Paul Kowalski", "pkowalski@lakeshoreins.example"),
        "effective": "2027-04-01",
        "gl_limits": "$1,000,000 per occurrence / $2,000,000 aggregate",
        "prior_carrier": "Bluegate Mutual Insurance Co.",
        "locations": [
            loc("3300 Maple St SE", "Grand Rapids", "MI", "49508", "Medical / dental office", "Joisted masonry",
                2001, 1, 5_400, "N", 1_200_000, 650_000, 350_000),
        ],
        # Only 3 years of loss runs supplied (we require 5) and the application is not signed.
        "losses": {
            2024: [],
            2025: [("2025-06-30", "Property", "Water damage from burst pipe", 27_900, "Closed")],
            2026: [],
        },
        "signed": False,
        "email_body": "Hi, attached is a new submission for Maple Street Dental. Let me know if "
                      "you need anything else.",
        "answer_key": {
            "expected_verdict": "AMBER",
            "planted_issues": [
                "MISSING_INFO: loss runs cover only 3 years (2024-2026); 5 years required",
                "MISSING_INFO: application is not signed",
            ],
        },
    },
    {
        "id": "SUB-005",
        "slug": "ridgeview_furniture",
        "business": "Ridgeview Furniture Makers Inc.",
        "dba": "Ridgeview Furniture",
        "description": "Manufacturer of solid wood dining and bedroom furniture. Showroom at main plant. Dust collection system installed.",
        "class_code": "Furniture manufacturing - wood",
        "years_in_business": 27,
        "employees": 64,
        "revenue": 8_400_000,
        "broker": ("Blue Ridge Commercial Insurance", "Alicia Moore", "amoore@blueridgeci.example"),
        "effective": "2027-03-15",
        "gl_limits": "$1,000,000 per occurrence / $2,000,000 aggregate",
        "prior_carrier": "Northline Casualty Company",
        "locations": [
            loc("1400 Furniture Row", "Hickory", "NC", "28601", "Manufacturing / showroom", "Joisted masonry",
                1989, 2, 120_000, "Y", 4_600_000, 1_900_000, 800_000),
            loc("132 Catawba Valley Rd", "Hickory", "NC", "28602", "Finished goods warehouse", "Non-combustible",
                2008, 1, 40_000, "", 1_300_000, 1_100_000, 0),
        ],
        # The application disagrees with the SOV on location 1's year built and location 2's street number.
        "app_overrides": {
            "loc_year_built": {0: 1998},
            "loc_addr": {1: "123 Catawba Valley Rd"},
        },
        "losses": {
            2022: [("2022-02-11", "Property", "Dust collector fire, contained", 64_000, "Closed")],
            2023: [],
            2024: [("2024-09-03", "General Liability", "Delivery driver injured on premises", 15_200, "Closed")],
            2025: [],
            2026: [],
        },
        "signed": True,
        "email_body": "Renewal-to-market submission for Ridgeview Furniture. Great operator, "
                      "family owned for nearly 30 years. All docs attached.",
        "answer_key": {
            "expected_verdict": "AMBER",
            "planted_issues": [
                "DATA_CONFLICT: location 1 year built is 1998 on the application but 1989 on the property schedule",
                "DATA_CONFLICT: location 2 address is '123 Catawba Valley Rd' on the application but '132 Catawba Valley Rd' on the property schedule",
                "MISSING_INFO: sprinkler status blank for location 2 on the property schedule",
            ],
        },
    },
    {
        "id": "SUB-006",
        "slug": "harborview_hotels",
        "business": "Harborview Hotel Group LLC",
        "dba": "Harborview Inn & Suites",
        "description": "Owner-operator of 4 limited-service hotels. No restaurants or bars on site. Outdoor pools at 2 locations.",
        "class_code": "Hotel - limited service",
        "years_in_business": 18,
        "employees": 140,
        "revenue": 14_500_000,
        "broker": ("Lowcountry Insurance Group", "Darnell Price", "dprice@lowcountryig.example"),
        "effective": "2027-05-01",
        "gl_limits": "$1,000,000 per occurrence / $2,000,000 aggregate",
        "prior_carrier": "Seaboard Specialty Insurance",
        "locations": [
            loc("1 Riverfront Plaza", "Savannah", "GA", "31401", "Hotel", "Masonry non-combustible",
                2004, 6, 98_000, "Y", 9_200_000, 1_400_000, 1_600_000),
            loc("455 Abercorn St", "Savannah", "GA", "31405", "Hotel", "Masonry non-combustible",
                2009, 5, 82_000, "Y", 7_800_000, 1_100_000, 1_300_000),
            loc("80 Tybee Rd", "Pooler", "GA", "31322", "Hotel", "Joisted masonry",
                1999, 3, 54_000, "Y", 5_100_000, 700_000, 900_000),
            loc("2600 Peachtree Ind Blvd", "Duluth", "GA", "30097", "Hotel", "Masonry non-combustible",
                2015, 4, 61_000, "Y", 6_900_000, 900_000, 1_000_000),
        ],
        "losses": {
            2022: [],
            2023: [("2023-07-19", "General Liability", "Guest slip at pool deck", 12_300, "Closed")],
            2024: [],
            2025: [("2025-10-02", "Property", "Wind damage to signage", 9_800, "Closed")],
            2026: [],
        },
        "signed": True,
        "email_body": "Attached is the Harborview Hotel Group package. 4 hotels, well maintained, "
                      "excellent loss history. Hoping you can lead the property.",
        "answer_key": {
            "expected_verdict": "RED",
            "planted_issues": [
                "OUT_OF_APPETITE: total insured value $37,900,000 exceeds the $25,000,000 account maximum",
            ],
        },
    },
    {
        "id": "SUB-007",
        "slug": "golden_coast_bistro",
        "business": "Golden Coast Bistro Inc.",
        "dba": "Golden Coast Bistro",
        "description": "Full-service restaurant, Californian cuisine. Beer and wine only (under 30% of sales). Seats 90.",
        "class_code": "Restaurant - full service",
        "years_in_business": 7,
        "employees": 38,
        "revenue": 2_700_000,
        "broker": ("Pacific Crest Insurance Services", "Lena Park", "lpark@pacificcrest.example"),
        "effective": "2027-02-01",
        "gl_limits": "$1,000,000 per occurrence / $2,000,000 aggregate",
        "prior_carrier": "Northline Casualty Company",
        "locations": [
            loc("2140 Kettner Blvd", "San Diego", "CA", "92101", "Restaurant", "Joisted masonry",
                1972, 1, 4_600, "Y", 1_100_000, 260_000, 450_000),
        ],
        "losses": {
            2022: [],
            2023: [],
            2024: [("2024-12-01", "Property", "Kitchen grease fire, hood suppression activated", 22_000, "Closed")],
            2025: [],
            2026: [],
        },
        "signed": True,
        "email_body": "Quick one for you: Golden Coast Bistro in San Diego. Clean, well-run "
                      "restaurant. All docs attached.",
        "answer_key": {
            "expected_verdict": "RED",
            "planted_issues": ["OUT_OF_APPETITE: California is not an approved state"],
        },
    },
    {
        "id": "SUB-008",
        "slug": "prairie_auto_parts",
        "business": "Prairie Auto Parts & Supply Co.",
        "dba": "Prairie Auto Parts",
        "description": "Retail and wholesale auto parts store with attached storage. No repair or installation services.",
        "class_code": "Auto parts store - retail/wholesale",
        "years_in_business": 21,
        "employees": 26,
        "revenue": 5_100_000,
        "broker": ("Hoosier State Insurance", "Greg Lambert", "glambert@hoosierstate.example"),
        "effective": "2027-03-01",
        "gl_limits": "$1,000,000 per occurrence / $2,000,000 aggregate",
        "prior_carrier": "Bluegate Mutual Insurance Co.",
        "locations": [
            loc("6020 E Washington St", "Indianapolis", "IN", "46219", "Retail / storage", "Non-combustible",
                1983, 1, 28_000, "N", 2_300_000, 1_800_000, 400_000),
        ],
        # Email undersells the loss history; the loss runs tell a different story.
        "losses": {
            2022: [("2022-04-10", "Property", "Break-in and theft of inventory", 38_000, "Closed"),
                   ("2022-12-23", "Property", "Frozen pipe burst, water damage", 51_000, "Closed")],
            2023: [("2023-06-02", "General Liability", "Customer tripped over pallet", 19_500, "Closed")],
            2024: [("2024-02-18", "Property", "Electrical fire in storage area", 620_000, "Closed"),
                   ("2024-11-30", "Property", "Break-in and theft of inventory", 44_000, "Closed")],
            2025: [("2025-08-14", "Property", "Roof collapse under storm water", 133_000, "Open")],
            2026: [],
        },
        "signed": True,
        "email_body": "Submission for Prairie Auto Parts. They've had a bit of bad luck but have "
                      "made improvements. Loss runs attached.",
        "answer_key": {
            "expected_verdict": "RED",
            "planted_issues": [
                "OUT_OF_APPETITE: 6 claims in 5 years exceeds the maximum of 4",
                "OUT_OF_APPETITE: single claim of $620,000 exceeds the $250,000 large-loss limit",
            ],
        },
    },
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def money(n):
    return f"${n:,.0f}"


def loc_total(l):
    return l["bldg"] + l["cont"] + l["bi"]


def sov_total(sub):
    return sum(loc_total(l) for l in sub["locations"])


def section(title):
    return [Spacer(1, 10),
            Paragraph(f"<b>{title}</b>", styles["Heading3"])]


def kv_table(rows, col_widths=(2.2 * inch, 4.8 * inch)):
    t = Table([[Paragraph(f"<b>{k}</b>", styles["BodyText"]), Paragraph(str(v), styles["BodyText"])]
               for k, v in rows], colWidths=col_widths)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0f0f0")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def grid_table(data, col_widths=None):
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dde4ee")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


# ---------------------------------------------------------------------------
# Document builders
# ---------------------------------------------------------------------------

def build_application(sub, path):
    ov = sub.get("app_overrides", {})
    broker_firm, broker_name, broker_email = sub["broker"]
    story = [
        Paragraph("COMMERCIAL INSURANCE APPLICATION", styles["Title"]),
        Paragraph("Property and General Liability", styles["Heading2"]),
        *section("1. Agency / Broker"),
        kv_table([("Agency", broker_firm), ("Producer", broker_name), ("Email", broker_email)]),
        *section("2. Applicant"),
        kv_table([
            ("Named insured", sub["business"]),
            ("DBA", sub["dba"]),
            ("Mailing address", f'{sub["locations"][0]["addr"]}, {sub["locations"][0]["city"]}, '
                                f'{sub["locations"][0]["state"]} {sub["locations"][0]["zip"]}'),
            ("Years in business", sub["years_in_business"]),
            ("Full-time employees", sub["employees"]),
            ("Annual revenue", money(sub["revenue"])),
        ]),
        *section("3. Nature of Business"),
        kv_table([("Business class", sub["class_code"]), ("Description of operations", sub["description"])]),
        *section("4. Coverage Requested"),
        kv_table([
            ("Proposed effective date", sub["effective"]),
            ("Lines", "Commercial Property; Commercial General Liability"),
            ("General liability limits", sub["gl_limits"]),
            ("Property valuation", "Replacement cost"),
            ("Total insured value (all locations)", money(ov.get("total_insured_value", sov_total(sub)))),
        ]),
        *section("5. Premises Information"),
    ]

    loc_rows = [["Loc", "Address", "City / State", "Construction", "Year built", "Sprinklered"]]
    for i, l in enumerate(sub["locations"]):
        addr = ov.get("loc_addr", {}).get(i, l["addr"])
        year = ov.get("loc_year_built", {}).get(i, l["year"])
        loc_rows.append([str(i + 1), addr, f'{l["city"]}, {l["state"]}', l["constr"], str(year),
                         {"Y": "Yes", "N": "No"}.get(l["sprk"], "")])
    story.append(grid_table(loc_rows, [0.4 * inch, 1.9 * inch, 1.4 * inch, 1.5 * inch, 0.8 * inch, 0.9 * inch]))
    story.append(Paragraph("See attached Statement of Values for full property details.", styles["Italic"]))

    story += [
        *section("6. Prior Insurance"),
        kv_table([("Current / prior carrier", sub["prior_carrier"]),
                  ("Loss history", "See attached loss runs")]),
        *section("7. Applicant Declaration"),
        Paragraph("The undersigned declares that the information provided in this application is true "
                  "and complete to the best of their knowledge.", styles["BodyText"]),
        Spacer(1, 8),
    ]
    if sub["signed"]:
        sig, date = f'/s/ Owner, {sub["business"]}', "2026-12-10"
    else:
        sig, date = "", ""
    story.append(kv_table([("Applicant signature", sig), ("Date", date)]))

    SimpleDocTemplate(str(path), pagesize=letter, topMargin=0.6 * inch, bottomMargin=0.6 * inch,
                      title=f'Application - {sub["business"]}').build(story)


def build_sov(sub, path):
    wb = Workbook()
    ws = wb.active
    ws.title = "SOV"
    ws.append([f'Statement of Values - {sub["business"]}'])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([f'Prepared by {sub["broker"][0]}'])
    ws.append([])

    # Different brokers use slightly different column names, like in real life.
    alt = sub["id"] in ("SUB-002", "SUB-006")
    headers = (["Bldg #", "Street", "City", "St", "Zip", "Use", "Const Type", "Yr Blt", "# Floors",
                "Area (sf)", "Sprinklers", "Bldg Limit", "BPP Limit", "BI/EE Limit", "TIV"]
               if alt else
               ["Loc #", "Address", "City", "State", "ZIP", "Occupancy", "Construction", "Year Built",
                "Stories", "Sq Ft", "Sprinklered (Y/N)", "Building Value", "Contents Value",
                "Business Income", "Total Insured Value"])
    ws.append(headers)
    for c in ws[4]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDE4EE")

    for i, l in enumerate(sub["locations"], start=1):
        ws.append([i, l["addr"], l["city"], l["state"], l["zip"], l["occ"], l["constr"], l["year"],
                   l["stories"], l["sqft"], l["sprk"] or None, l["bldg"], l["cont"], l["bi"], loc_total(l)])

    ws.append([])
    ws.append(["TOTAL"] + [None] * 10 + [
        sum(l["bldg"] for l in sub["locations"]),
        sum(l["cont"] for l in sub["locations"]),
        sum(l["bi"] for l in sub["locations"]),
        sov_total(sub),
    ])
    ws.cell(ws.max_row, 1).font = Font(bold=True)

    for row in ws.iter_rows(min_row=5, min_col=12, max_col=15):
        for c in row:
            c.number_format = '"$"#,##0'
    widths = [7, 26, 16, 6, 8, 26, 24, 9, 8, 10, 12, 14, 14, 14, 16]
    for i, w in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = w
    wb.save(path)


def build_loss_runs(sub, path):
    carrier = sub["prior_carrier"]
    story = [
        Paragraph(carrier.upper(), styles["Title"]),
        Paragraph("Loss Run Report - Valued as of 2026-12-01", styles["Heading2"]),
        kv_table([("Insured", sub["business"]),
                  ("Lines", "Commercial Property; General Liability"),
                  ("Report requested by", sub["broker"][0])]),
        Spacer(1, 12),
    ]
    total_paid = 0
    for year in sorted(sub["losses"]):
        claims = sub["losses"][year]
        story.append(Paragraph(f"<b>Policy period {year}-01-01 to {year}-12-31</b>", styles["Heading4"]))
        if not claims:
            story.append(Paragraph("No losses reported for this policy period.", styles["BodyText"]))
        else:
            rows = [["Date of loss", "Line", "Description", "Total incurred", "Status"]]
            for d, line, desc, amt, status in claims:
                rows.append([d, line, Paragraph(desc, styles["BodyText"]), money(amt), status])
                total_paid += amt
            story.append(grid_table(rows, [1.0 * inch, 1.3 * inch, 2.8 * inch, 1.1 * inch, 0.8 * inch]))
        story.append(Spacer(1, 6))

    n_claims = sum(len(c) for c in sub["losses"].values())
    story += [Spacer(1, 10),
              kv_table([("Total claims", n_claims), ("Total incurred", money(total_paid))]),
              Spacer(1, 10),
              Paragraph("This report reflects claims information on file as of the valuation date.",
                        styles["Italic"])]
    SimpleDocTemplate(str(path), pagesize=letter, topMargin=0.6 * inch, bottomMargin=0.6 * inch,
                      title=f'Loss runs - {sub["business"]}').build(story)


def build_email(sub, path):
    firm, name, email = sub["broker"]
    text = (
        f"From: {name} <{email}>\n"
        f"To: submissions@tarnfield.example\n"
        f"Date: 2026-12-1{int(sub['id'][-1]) % 10} 09:{10 + int(sub['id'][-1]) * 3} \n"
        f"Subject: Submission - {sub['business']} - Eff. {sub['effective']}\n"
        f"Attachments: application.pdf, property_schedule.xlsx, loss_runs.pdf\n"
        f"\n"
        f"Hi Tarnfield team,\n\n"
        f"{sub['email_body']}\n\n"
        f"Thanks,\n{name}\n{firm}\n"
    )
    path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------

def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()

    answer_key = {}
    for sub in SUBMISSIONS:
        folder = OUT / f'{sub["id"]}_{sub["slug"]}'
        folder.mkdir()
        build_email(sub, folder / "email.txt")
        build_application(sub, folder / "application.pdf")
        build_sov(sub, folder / "property_schedule.xlsx")
        build_loss_runs(sub, folder / "loss_runs.pdf")
        answer_key[sub["id"]] = {"business": sub["business"], **sub["answer_key"]}
        print(f'  made {folder.name:35s} expected: {sub["answer_key"]["expected_verdict"]}')

    (Path(__file__).parent / "answer_key.json").write_text(json.dumps(answer_key, indent=2), encoding="utf-8")
    print(f"\nDone. {len(SUBMISSIONS)} submissions in {OUT}")


if __name__ == "__main__":
    main()
