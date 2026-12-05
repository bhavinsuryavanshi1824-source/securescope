import csv
import io
import unicodedata
from typing import Any

# Spreadsheet software runs a cell as a formula when its first character is one
# of these, after leading whitespace and control characters are ignored.
_FORMULA_TRIGGERS = frozenset("=+-@")


def _first_meaningful_character(value: str) -> str:
    """Return the first character a spreadsheet would act on, or ""."""
    for character in value:
        if character.isspace():
            continue
        # Cc covers tab, line feed, carriage return and NUL; Cf covers the
        # byte order mark and zero-width characters.
        if unicodedata.category(character) in ("Cc", "Cf"):
            continue
        return character
    return ""


def neutralise_formula(value: Any) -> Any:
    """Return a cell value that spreadsheet software will not run.

    A string whose first meaningful character is ``=``, ``+``, ``-`` or ``@``
    is prefixed with an apostrophe, which spreadsheets read as "this is text".
    Numbers and ordinary strings are returned unchanged, so the report keeps
    its normal contents.
    """
    if not isinstance(value, str):
        return value
    if _first_meaningful_character(value) in _FORMULA_TRIGGERS:
        return f"'{value}"
    return value


def generate_csv_report(
    target: str,
    findings: list[dict[str, Any]],
) -> str:
    """Generate a CSV report from assessed security findings."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)

    writer.writerow([
        "Target",
        "Port",
        "Service",
        "Risk Level",
        "Risk Score",
        "Reasons",
    ])

    for finding in findings:
        writer.writerow([
            neutralise_formula(target),
            finding.get("port", ""),
            neutralise_formula(finding.get("service", "unknown")),
            neutralise_formula(finding.get("risk_level", "INFO")),
            finding.get("risk_score", 0),
            neutralise_formula("; ".join(finding.get("reasons", []))),
        ])

    return output.getvalue()
