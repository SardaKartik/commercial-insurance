"""
Step 4 - Cross-check the documents.

The agent has READ all 4 documents (Steps 2 and 3). Now it compares them
against each other and checks nothing required is missing.

Every problem found becomes a "flag":
    {
        "type": "VALUE_MISMATCH",
        "message": "Total insured value differs: ...",
        "sources": ["application.pdf", "property_schedule.xlsx"]
    }

Flag types:
    VALUE_MISMATCH -> money figures don't agree between documents
    DATA_CONFLICT  -> facts don't agree (number of buildings, address, year built)
    MISSING_INFO   -> something required isn't there

No AI here: every check is a simple yes/no comparison, so Python is exact,
instant and gives the same answer every time.
"""


#-----------------------------------------------------------------------------
# Settings (from tarnfield_appetite_guide.md)
# ---------------------------------------------------------------------------
VALUE_TOLERANCE = 0.02   # totals may differ by up to 2% (small rounding is fine)
REQUIRED_YEARS = 5       # we need 5 full years of claims history

# Document names, used in every flag's "sources" so the underwriter knows where to look
APPLICATION = "application.pdf"
PROPERTY_SCHEDULE = "property_schedule.xlsx"
LOSS_RUNS = "loss_runs.pdf"

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def make_flag(flag_type: str, message: str, sources: list) -> dict:
    """Build one flag in our standard shape."""
    return {"type": flag_type, "message": message, "sources": sources}

def money(amount) -> str:
    """Format a number as money: 7250000 -> "$7,250,000"."""
    return f"${amount:,.0f}"

def clean_address(address) -> str:
    """Make addresses easy to compare.

    Ignores capitals, full stops, commas and extra spaces:
        "418 High Street."  ->  "418 high street"
    But "123 Catawba Valley Rd" and "132 Catawba Valley Rd" stay different.
    """
    text = str(address or "").lower().replace(".", "").replace(",", "")
    return " ".join(text.split())   # split + join squashes extra spaces

# ---------------------------------------------------------------------------
# Group A: do the documents agree with each other?
# ---------------------------------------------------------------------------
def check_total_value(application: dict, schedule: dict) -> list:
    """Check 1: application total vs building-list total (2% leeway).

    In plain words: "Does the total value on the application form match the
    total of all buildings in the Excel?" Small rounding gaps (up to 2%) are OK.
    Example caught: Lone Star says $5,000,000 on the form, but the buildings add up to $7,250,000.
    """
    app_total = application.get("total_insured_value")
    sov_total = schedule.get("total_insured_value")

    # Application doesn't state a total at all -> that's missing information
    if not app_total:
        return [make_flag("MISSING_INFO",
                          "Total insured value is missing from the application.",
                          [APPLICATION])]

    # How far apart are they, as a share of the building-list total?
    # e.g. 5,000,000 vs 7,250,000 -> 2,250,000 / 7,250,000 = 0.31 (31%)
    difference = abs(app_total - sov_total) / sov_total
    if difference > VALUE_TOLERANCE:
        return [make_flag("VALUE_MISMATCH",
                          f"Total insured value differs: application says {money(app_total)} "
                          f"but the property schedule adds up to {money(sov_total)} "
                          f"({difference:.0%} difference).",
                          [APPLICATION, PROPERTY_SCHEDULE])]
    return []

def check_building_count(application: dict, schedule: dict) -> list:
    """Check 2: same number of buildings on the application and in the Excel.

    In plain words: "Does the form list the same number of buildings as the Excel?"
    Example: form says 2 buildings, Excel lists 3 -> one building is missing somewhere.
    """
    app_count = len(application.get("locations") or [])
    sov_count = schedule.get("location_count", 0)
    if app_count != sov_count:
        return [make_flag("DATA_CONFLICT",
                          f"Number of buildings differs: application lists {app_count} "
                          f"but the property schedule lists {sov_count}.",
                          [APPLICATION, PROPERTY_SCHEDULE])]
    return []

def check_buildings_match(application: dict, schedule: dict) -> list:
    """Checks 3 and 4: each building's address and year built match.

    In plain words: "For each building, does the form and the Excel agree on
    WHERE it is (address) and HOW OLD it is (year built)?"
    Examples caught (Ridgeview): form says "123 Catawba Valley Rd", Excel says "132";
    form says built in 1998, Excel says 1989.

    Buildings are matched by their ORDER: building 1 on the application
    against building 1 in the Excel, building 2 against building 2, etc.
    (Simplification for the demo; a smarter version could match by address.)
    """
    flags = []
    app_locations = application.get("locations") or []
    sov_locations = schedule.get("locations") or []

    # zip() pairs them up: (app building 1, Excel building 1), (app 2, Excel 2), ...
    # enumerate(..., start=1) also gives us the building number for the message
    for number, (app_loc, sov_loc) in enumerate(zip(app_locations, sov_locations), start=1):

        # Check 3: address
        if clean_address(app_loc.get("address")) != clean_address(sov_loc.get("address")):
            flags.append(make_flag("DATA_CONFLICT",
                                   f"Building {number} address differs: application says "
                                   f"'{app_loc.get('address')}' but the property schedule says "
                                   f"'{sov_loc.get('address')}'.",
                                   [APPLICATION, PROPERTY_SCHEDULE]))

        # Check 4: year built (only compare if BOTH documents give a year)
        app_year, sov_year = app_loc.get("year_built"), sov_loc.get("year_built")
        if app_year and sov_year and int(app_year) != int(sov_year):
            flags.append(make_flag("DATA_CONFLICT",
                                   f"Building {number} ({sov_loc.get('address')}) year built differs: "
                                   f"application says {app_year} but the property schedule says {sov_year}.",
                                   [APPLICATION, PROPERTY_SCHEDULE]))
    return flags


# ---------------------------------------------------------------------------
# Group B: is anything missing?
# ---------------------------------------------------------------------------
def check_claims_years(loss_runs: dict) -> list:
    """Check 5: the claims history covers at least 5 years.

    In plain words: "Did the broker send claims history for the last 5 years?"
    Tarnfield needs 5 years to judge how risky the business is.
    Example caught: Maple Street Dental sent only 3 years (2024-2026).
    """
    years = loss_runs.get("years_covered") or []
    if len(years) < REQUIRED_YEARS:
        covered = f"{min(years)}-{max(years)}" if years else "no years"
        return [make_flag("MISSING_INFO",
                          f"Claims history covers only {len(years)} year(s) ({covered}); "
                          f"{REQUIRED_YEARS} years are required.",
                          [LOSS_RUNS])]
    return []

def check_signed(application: dict) -> list:
    """Check 6: the application is signed.

    In plain words: "Did the business owner sign the application form?"
    An unsigned form isn't valid, so we must ask for a signed copy.
    Example caught: Maple Street Dental's signature box is empty.
    """
    if not application.get("signed"):
        return [make_flag("MISSING_INFO",
                          "The application is not signed.",
                          [APPLICATION])]
    return []


def check_sprinklers(schedule: dict) -> list:
    """Check 7: sprinkler status (Y/N) is filled in for every building in the Excel.

    In plain words: "For every building, did the broker say whether it has
    fire sprinklers (Yes or No)?" Sprinklers matter a lot for fire risk, so a
    blank box means we must ask. ("No" is fine here; only BLANK is a problem.)
    Example caught: Ridgeview's building 2 has the sprinkler box left empty.
    """
    flags = []
    for number, loc in enumerate(schedule.get("locations") or [], start=1):
        if not loc.get("sprinklered"):   # None / blank = the broker didn't fill it in
            flags.append(make_flag("MISSING_INFO",
                                   f"Sprinkler status is blank for building {number} "
                                   f"({loc.get('address')}) on the property schedule.",
                                   [PROPERTY_SCHEDULE]))
    return flags


# ---------------------------------------------------------------------------
# Main function
# ---------------------------------------------------------------------------

def run_crosschecks(application: dict, schedule: dict, loss_runs: dict) -> list:
    """Run all 7 checks and return every flag found (empty list = all good).

    In plain words: go through the checklist below, one by one, and collect
    every problem found into one list:
        1. Total value matches?         (form vs Excel)
        2. Same number of buildings?    (form vs Excel)
        3. Addresses match?             (form vs Excel)
        4. Years built match?           (form vs Excel)
        5. 5 years of claims history?   (loss runs)
        6. Application signed?          (form)
        7. Sprinkler info filled in?    (Excel)
    Each check returns [] if fine, or a list of flags; "+=" adds them all together.
    """
    flags = []
    # Group A: do the documents agree?
    flags += check_total_value(application, schedule)
    flags += check_building_count(application, schedule)
    flags += check_buildings_match(application, schedule)
    # Group B: is anything missing?
    flags += check_claims_years(loss_runs)
    flags += check_signed(application)
    flags += check_sprinklers(schedule)
    return flags

