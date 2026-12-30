"""
Step 6a - Decide the verdict (GREEN / AMBER / RED).

Python only, never AI: the verdict is the most important decision, so it must be
the same every time, easy to explain, and never "creative".

The rule (from tarnfield_appetite_guide.md):
    Any OUT_OF_APPETITE flag     -> RED    (we won't insure this business)
    Otherwise, any other flag    -> AMBER  (good business, paperwork needs fixing)
    No flags at all              -> GREEN  (all clear, send to an underwriter)

RED beats AMBER: if we'd decline anyway, there's no point chasing missing paperwork.
"""

def decide_verdict(flags: list) -> dict:
    """Look at all the flags and return the verdict, the reason, and the flags that matter.

    In plain words: "Did any rule break? -> RED. Otherwise, any paperwork problem? -> AMBER.
    Otherwise -> GREEN."

    "key_flags" are the flags the broker needs to hear about:
        RED   -> only the broken rules (the reasons we're declining)
        AMBER -> the paperwork problems (the things to fix)
        GREEN -> nothing
    """
    # Split the flags into "broken rules" and "paperwork problems"
    broken_rules = [f for f in flags if f["type"] == "OUT_OF_APPETITE"]
    paperwork = [f for f in flags if f["type"] != "OUT_OF_APPETITE"]

    if broken_rules:
        return {
            "verdict": "RED",
            "reason": f"Outside Tarnfield's appetite: {len(broken_rules)} rule(s) broken.",
            "key_flags": broken_rules,
        }
    if paperwork:
        return {
            "verdict": "AMBER",
            "reason": f"In appetite, but {len(paperwork)} paperwork issue(s) need fixing before quoting.",
            "key_flags": paperwork,
        }
    return {
        "verdict": "GREEN",
        "reason": "In appetite, complete and consistent. Ready for an underwriter to price.",
        "key_flags": [],
    }