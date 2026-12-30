# SUB-005: Ridgeview Furniture Makers Inc.

**Verdict:** 🟡 **AMBER**, In appetite, but 3 paperwork issue(s) need fixing before quoting.  
**Expected (answer key):** AMBER ✅ match

## Summary for the underwriter

Ridgeview Furniture Makers Inc. is a wood furniture manufacturing business located in NC with two buildings and a total insured value of $9,700,000. The submission is in appetite, but the triage verdict is AMBER due to three paperwork discrepancies that must be resolved before quoting.

## Problems found (3)

| Type | Problem | Source document(s) |
|---|---|---|
| `DATA_CONFLICT` | Building 1 (1400 Furniture Row) year built differs: application says 1998 but the property schedule says 1989. | application.pdf, property_schedule.xlsx |
| `DATA_CONFLICT` | Building 2 address differs: application says '123 Catawba Valley Rd' but the property schedule says '132 Catawba Valley Rd'. | application.pdf, property_schedule.xlsx |
| `MISSING_INFO` | Sprinkler status is blank for building 2 (132 Catawba Valley Rd) on the property schedule. | property_schedule.xlsx |

## Draft email to the broker (written by: sarvam)

**To:** Alicia Moore <amoore@blueridgeci.example>  
**Subject:** Submission Review: Ridgeview Furniture Makers Inc.

```text
Hi Alicia,

Thank you for submitting this proposal on behalf of Ridgeview Furniture Makers Inc. We have received the documents and identified a few items that need to be addressed before we can proceed.

Please review and reply with the following:
- Building 1 (1400 Furniture Row) year built: the application states 1998, but the property schedule states 1989. Please confirm the correct year.
- Building 2 address: the application states '123 Catawba Valley Rd', but the property schedule states '132 Catawba Valley Rd'. Please confirm the correct address.
- Sprinkler status for Building 2 (132 Catawba Valley Rd): this is blank on the property schedule. Please provide the sprinkler status.

We look forward to receiving your response.

Tarnfield Underwriting Team
```

## What the agent read

- **Business type:** Furniture manufacturing - wood
- **Description:** Manufacturer of solid wood dining and bedroom furniture. Showroom at main plant. Dust collection system installed.
- **State:** NC
- **Application signed:** Yes
- **Total insured value:** application $9,700,000, property schedule $9,700,000
- **Claims history:** 5 year(s) (2022, 2023, 2024, 2025, 2026), 2 claim(s)

### Buildings (property schedule)

| # | Address | City, State | Year built | Sprinklered | Total value |
|---|---|---|---|---|---|
| 1 | 1400 Furniture Row | Hickory, NC | 1989 | Y | $7,300,000 |
| 2 | 132 Catawba Valley Rd | Hickory, NC | 2008 | (blank) | $2,400,000 |

### Claims (loss runs)

| Date | Type | Description | Amount | Status |
|---|---|---|---|---|
| 2022-02-11 | Property | Dust collector fire, contained | $64,000 | Closed |
| 2024-09-03 | General Liability | Delivery driver injured on premises | $15,200 | Closed |

Full raw response: [`SUB-005_ridgeview_furniture.json`](SUB-005_ridgeview_furniture.json)
