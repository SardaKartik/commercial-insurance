"""
Step 1 - Check the uploaded files.

Before the agent does any work, we make sure the user uploaded
all 4 documents a broker submission needs, and that each one is
the right type of file.

    email              -> .txt   (broker's covering email)
    application        -> .pdf   (application form)
    property_schedule  -> .xlsx  (list of buildings and values)
    loss_runs          -> .pdf   (claims history)

If anything is missing, empty or the wrong type, we return a list of
problems so the API can tell the user exactly what to fix.
"""

from fastapi import UploadFile


# ---------------------------------------------------------------------------
# The 4 files we need
# Left side  = name of the upload box
# Right side = the file type (extension) we accept for it
# ---------------------------------------------------------------------------
REQUIRED_FILES = {
    "email": ".txt",
    "application": ".pdf",
    "property_schedule": ".xlsx",
    "loss_runs": ".pdf",
}


def check_uploads(uploads: dict[str, UploadFile | None]) -> list[str]:
    """Check every upload box and return a list of problems.

    `uploads` looks like:
        {"email": <file or None>, "application": <file or None>, ...}

    Returns:
        []                                  -> all good, the agent can start
        ["loss_runs (.pdf) is missing", ...] -> something to fix
    """
    problems = []

    for box_name, extension in REQUIRED_FILES.items():
        file = uploads.get(box_name)

        # 1. Nothing uploaded in this box
        if file is None or not file.filename:
            problems.append(f"{box_name} ({extension}) is missing")
            continue

        # 2. Wrong file type, e.g. a .docx uploaded where a .pdf is needed
        if not file.filename.lower().endswith(extension):
            problems.append(f"{box_name} must be a {extension} file (got '{file.filename}')")
            continue

        # 3. File is there but empty (0 bytes)
        if file.size == 0:
            problems.append(f"{box_name} ('{file.filename}') is empty")

    return problems
