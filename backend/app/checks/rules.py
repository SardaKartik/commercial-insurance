"""
Step 5 - Check Tarnfield's rules (the "appetite" rulebook).

Step 4 asked: "Is the paperwork correct and complete?"
Step 5 asks:  "Even if the paperwork is perfect, will Tarnfield insure this business?"

The rules come from tarnfield_appetite_guide.md:
    1. Approved states only                      -> Python
    2. Total value at most $25,000,000           -> Python
    3. At most 4 claims in 5 years               -> Python
    4. No single claim over $250,000             -> Python
    5. Not a banned (excluded) type of business  -> Sarvam (needs judgment), checked by Python

Every broken rule becomes an OUT_OF_APPETITE flag, in the same shape as Step 4's flags.
Any OUT_OF_APPETITE flag will mean RED in Step 6 (we won't insure it).
"""

from app.checks.crosscheck import APPLICATION, LOSS_RUNS, PROPERTY_SCHEDULE, make_flag, money
from app.services import sarvam

# ---------------------------------------------------------------------------
# The rulebook (copied from tarnfield_appetite_guide.md)
# If Tarnfield changes a rule, change it here.
# ---------------------------------------------------------------------------
APPROVED_STATES = {"OH", "TX", "FL", "MI", "NC", "GA", "IN", "PA", "IL", "TN", "WI", "VA"}
MAX_TOTAL_INSURED_VALUE = 25_000_000   # biggest account we'll take, all buildings combined
MAX_CLAIMS = 4                         # most claims allowed in the last 5 years
LARGE_CLAIM_LIMIT = 250_000            # any single claim above this = decline

# Business types Tarnfield does NOT insure.
# Left side  = the category name (Sarvam must reply with one of these EXACTLY)
# Right side = a short explanation that helps Sarvam decide
EXCLUDED_CLASSES = {
    "Nightclubs, bars and taverns": "any business where alcohol is more than 50% of sales, or with late-night entertainment",
    "Cannabis": "growing, processing or selling cannabis",
    "Fireworks or explosives": "manufacturing or storing fireworks or explosives",
    "Demolition contractors": "businesses that demolish buildings or structures",
    "Vacant or unoccupied buildings": "buildings with no business operating in them",
    "Adult entertainment": "adult clubs, adult shows or similar",
}

# The one exception written in the rulebook
EXCLUSION_EXCEPTION = "Restaurants serving beer and wine as a minor part of sales are ACCEPTABLE (not excluded)."

class RuleCheckError(Exception):
    """Sarvam couldn't answer the business-type question, or gave an answer we can't trust."""

# ---------------------------------------------------------------------------
# Rules 1-4: plain Python checks
# ---------------------------------------------------------------------------

def check_states(schedule: dict) -> list:
    """Rule 1: every building is in a state where Tarnfield writes business.

    In plain words: "Is each building in one of our 12 approved states?"
    Example caught: Golden Coast Bistro's restaurant is in California (CA).
    """
    flags = []
    for number, loc in enumerate(schedule.get("locations") or [], start=1):
        state = str(loc.get("state") or "").strip().upper()   # " ca " -> "CA"
        if state and state not in APPROVED_STATES:
            flags.append(make_flag("OUT_OF_APPETITE",
                                   f"Building {number} ({loc.get('address')}) is in {state}, "
                                   f"which is not an approved state.",
                                   [PROPERTY_SCHEDULE]))
    return flags

def check_size(schedule: dict) -> list:
    """Rule 2: total value of all buildings is at most $25,000,000.

    In plain words: "Is this account too big for Tarnfield?"
    We use the Excel total that WE added up in Step 2 (not the broker's number).
    Example caught: Harborview's 4 hotels add up to $37,900,000.
    """
    total = schedule.get("total_insured_value") or 0
    if total > MAX_TOTAL_INSURED_VALUE:
        return [make_flag("OUT_OF_APPETITE",
                          f"Total insured value {money(total)} is above Tarnfield's "
                          f"maximum of {money(MAX_TOTAL_INSURED_VALUE)}.",
                          [PROPERTY_SCHEDULE])]
    return []

def check_claim_count(loss_runs: dict) -> list:
    """Rule 3: at most 4 claims in the claims history.

    In plain words: "Has this business claimed too often?"
    Lots of claims usually means more claims to come.
    Example caught: Prairie Auto Parts made 6 claims.
    """
    count = loss_runs.get("claim_count") or 0
    if count > MAX_CLAIMS:
        return [make_flag("OUT_OF_APPETITE",
                          f"{count} claims in the claims history; the maximum allowed is {MAX_CLAIMS}.",
                          [LOSS_RUNS])]
    return []

def check_large_claims(loss_runs: dict) -> list:
    """Rule 4: no single claim over $250,000.

    In plain words: "Has this business ever had one really big claim?"
    One big loss (like a major fire) is a serious warning sign.
    Example caught: Prairie Auto Parts had a $620,000 electrical fire.
    """
    flags = []
    for claim in loss_runs.get("claims") or []:
        amount = claim.get("amount") or 0
        if amount > LARGE_CLAIM_LIMIT:
            flags.append(make_flag("OUT_OF_APPETITE",
                                   f"Claim of {money(amount)} on {claim.get('date')} "
                                   f"({claim.get('description')}) is above the "
                                   f"{money(LARGE_CLAIM_LIMIT)} large-loss limit.",
                                   [LOSS_RUNS]))
    return flags

# ---------------------------------------------------------------------------
# Rule 5: Sarvam judges the business type, Python checks Sarvam's answer
# ---------------------------------------------------------------------------
def build_business_type_instructions() -> str:
    """Write the instructions for Sarvam, using the EXCLUDED_CLASSES list above.

    Building them from the list means changing the list automatically
    changes what Sarvam is told; nothing to keep in sync by hand.
    """
    categories = "\n".join(f"- {name}: {meaning}" for name, meaning in EXCLUDED_CLASSES.items())
    # Note: the text inside """ ... """ starts at the left edge on purpose.
    # Any spaces at the start of these lines would be sent to Sarvam as part of the text.
    return f"""You check whether a business is a type that an insurance company does NOT insure.

Excluded business types:
{categories}

Exception: {EXCLUSION_EXCEPTION}

Reply with ONLY a JSON object, no other text, in exactly this shape:
{{"excluded": true or false, "category": string or null, "reason": string}}

Rules:
- "category" must be one of the excluded type names above, copied exactly, or null if not excluded.
- "reason" is one short sentence explaining your decision.
- Judge what the business really does, not just the words it uses."""

def check_business_type(application: dict) -> list:
    """Rule 5: the business is not one of the banned types.

    In plain words: "Is this a kind of business Tarnfield never insures,
    like a nightclub, cannabis shop or fireworks maker?"
    This needs judgment ("Lounge with DJ nights until 2am" is really a nightclub),
    so we ask Sarvam. Then Python checks the answer before trusting it.
    Example caught: Club Neon is a nightclub.
    Example NOT caught (correctly): Golden Coast Bistro serves beer and wine,
    but it's a restaurant, which the rulebook allows.
    """
    business = (f"Business type: {application.get('business_type')}\n"
                f"Description: {application.get('description')}")

    # Ask Sarvam. If it fails, stop with a clear error.
    # We NEVER treat "AI failed" as "business is fine".
    try:
        answer = sarvam.chat_json(build_business_type_instructions(), business)
    except Exception as e:
        raise RuleCheckError(f"Sarvam could not check the business type: {e}")

    # Not excluded -> no flag
    if answer.get("excluded") is not True:
        return []

    # Excluded -> the category MUST be one of our real ones, otherwise don't trust it
    category = answer.get("category")
    if category not in EXCLUDED_CLASSES:
        raise RuleCheckError(f"Sarvam gave an unknown excluded category: {category!r}")

    return [make_flag("OUT_OF_APPETITE",
                      f"Business type is excluded ({category}): {answer.get('reason')}",
                      [APPLICATION])]


# ---------------------------------------------------------------------------
# Main function
# ---------------------------------------------------------------------------

def run_rule_checks(application: dict, schedule: dict, loss_runs: dict) -> list:
    """Run all 5 rules and return a flag for every rule broken (empty list = all rules passed).

    In plain words: go through Tarnfield's rulebook, one rule at a time:
        1. Building in an approved state?     (Excel)
        2. Total value $25M or less?          (Excel)
        3. 4 claims or fewer?                 (claims history)
        4. No single claim over $250K?        (claims history)
        5. Not a banned type of business?     (application, judged by Sarvam)
    """
    flags = []
    flags += check_states(schedule)
    flags += check_size(schedule)
    flags += check_claim_count(loss_runs)
    flags += check_large_claims(loss_runs)
    flags += check_business_type(application)
    return flags


