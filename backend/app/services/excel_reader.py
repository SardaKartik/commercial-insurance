"""
Step 2a - Read the Excel building list (property schedule).

The broker's Excel sheet has one row per building. This file opens it and
turns each row into a neat dictionary that later steps can check.

A typical sheet:

    Row 1:  Statement of Values - Joe's Family Bakery LLC   <- title (skip)
    Row 2:  Prepared by Buckeye Risk Partners               <- subtitle (skip)
    Row 3:  (blank)
    Row 4:  Loc # | Address | City | ...                    <- HEADER ROW
    Row 5:  1 | 418 High Street | Columbus | ...            <- building 1
    Row 6:  2 | 77 Commerce Park Dr | ...                   <- building 2
    Row 7:  (blank)
    Row 8:  TOTAL | ...                                     <- totals row (stop here)

No AI here: Excel is already a neat table, so plain Python reads it exactly.
(Step 2b will add Sarvam to handle column names we don't recognise.)
"""

from io import BytesIO
from openpyxl import load_workbook

# ---------------------------------------------------------------------------
# Column name translations
#
# Different brokers use different names for the same column.
# Left side  = the name WE use in our code
# Right side = every name a broker might use (all lowercase)
# ---------------------------------------------------------------------------
COLUMN_NAMES = {
    "address":         ["address", "street"],
    "city":            ["city"],
    "state":           ["state", "st"],
    "construction":    ["construction", "const type"],
    "year_built":      ["year built", "yr blt"],
    "sprinklered":     ["sprinklered (y/n)", "sprinklers"],
    "building_value":  ["building value", "bldg limit"],
    "contents_value":  ["contents value", "bpp limit"],
    "business_income": ["business income", "bi/ee limit"],
}


class ExcelReadError(Exception):
    """Raised when the Excel file can't be opened or has no building list."""


def find_header_row(rows: list) -> int:
    """Find the row number of the header row.

    We look for the first row that has an "Address" (or "Street") column.
    """
    for row_number, row in enumerate(rows):
        # Turn the row into clean lowercase text, ignoring empty cells
        # e.g. ("Loc #", "Address", None) -> ["loc #", "address"]
        cells = [str(cell).strip().lower() for cell in row if cell is not None]
        if "address" in cells or "street" in cells:
            return row_number
    raise ExcelReadError("Could not find the header row (no 'Address' column)")


def map_columns(header_row: tuple) -> dict:
    """Work out which column number holds which field.

    Example:
        header row:  ("Loc #", "Address", "City", ..., "Bldg Limit")
        result:      {"address": 1, "city": 2, ..., "building_value": 11}
    """
    positions = {}
    for column_number, header in enumerate(header_row):
        # Clean the header so " Bldg Limit " and "bldg limit" compare as equal
        header_text = str(header).strip().lower() if header else ""
        # Check it against every entry in our translation list
        for our_name, broker_names in COLUMN_NAMES.items():
            if header_text in broker_names:
                positions[our_name] = column_number
    return positions


def read_property_schedule(file_bytes: bytes) -> dict:
    """Read the uploaded Excel file and return the list of buildings + total."""

    # 1. Open the Excel file straight from memory (it's never saved to disk).
    #    If someone uploads a fake .xlsx, show a friendly error instead of crashing.
    #    data_only=True -> for formula cells like "=A1+B1", give us the answer, not the formula.
    try:
        workbook = load_workbook(BytesIO(file_bytes), data_only=True)
    except Exception:
        raise ExcelReadError("The file could not be opened as an Excel file")

    sheet = workbook.worksheets[0]                     # first sheet
    rows = list(sheet.iter_rows(values_only=True))     # every row as a tuple of values
    # Now rows[4] looks like: (1, "418 High Street", "Columbus", "OH", ..., 1450000, ...)
    # (Python counts from 0, so the 5th row in Excel is rows[4])

    # 2. Find the header row ("which row says Address?") and label the columns
    #    e.g. columns = {"address": 1, "city": 2, ..., "building_value": 11}
    header_row_number = find_header_row(rows)
    columns = map_columns(rows[header_row_number])

    # TODO (Step 2b - Sarvam column mapper, postponed; see "Future improvements" in README.md):
    #   If the translation list didn't find "address" or "building_value"
    #   (broker used names we've never seen, e.g. "Bldg Value", "Yr Constructed"),
    #   send ONLY the header row to Sarvam and ask "which column is which?".
    #   Python must check Sarvam's answer (only our field names, columns really exist)
    #   before using it, and Python still reads all the numbers.
    #   If still not found -> flag "please resend the building list" (AMBER).

    def get(row, field):
        """Value of `field` in this row, or None if that column doesn't exist.

        Lets us write get(row, "address") instead of remembering "address is column 1".
        Works for every broker, because the column numbers come from `columns`.
        """
        column_number = columns.get(field)
        return row[column_number] if column_number is not None else None

    # 3. Go down every row below the header and make one "card" per building
    locations = []
    for row in rows[header_row_number + 1:]:   # +1 = start from the row AFTER the header

        # Reached the broker's "TOTAL" row -> no more buildings, stop the loop.
        # .upper() means "Total", "total" and "TOTAL" all count.
        if str(row[0]).strip().upper() == "TOTAL":
            break

        # No address = an empty row, not a building -> skip it and go to the next row.
        # (continue = skip this row; break = stop the whole loop)
        if not get(row, "address"):
            continue

        # Read the 3 money values. "or 0" turns a blank cell into 0
        # so the adding-up below never breaks.
        building = get(row, "building_value") or 0
        contents = get(row, "contents_value") or 0
        income = get(row, "business_income") or 0

        # Write this building's details on a "card" and add it to the pile
        locations.append({
            "address": get(row, "address"),
            "city": get(row, "city"),
            "state": get(row, "state"),
            "construction": get(row, "construction"),
            "year_built": get(row, "year_built"),
            "sprinklered": get(row, "sprinklered"),   # None means the broker left it blank
            "building_value": building,
            "contents_value": contents,
            "business_income": income,
            "total_value": building + contents + income,  # we add it up ourselves
        })

    # Safety check: an empty pile means something is wrong with the file
    if not locations:
        raise ExcelReadError("No buildings found in the file")

    # 4. Count the cards and add up all their totals ourselves.
    #    We don't trust the broker's TOTAL row; catching wrong numbers is the point.
    return {
        "location_count": len(locations),
        "total_insured_value": sum(loc["total_value"] for loc in locations),
        "locations": locations,
    }
