"""Census Monthly Retail Trade (MRTS): download the published workbook and flatten it.

We read the public Excel workbook instead of the Census API because the API now requires a
key, and the workbook holds the same estimates (one sheet per year, 1992 to present).
"""

import re
from datetime import date
from pathlib import Path

import openpyxl

MRTS_URL = "https://www.census.gov/retail/mrts/www/mrtssales92-present.xlsx"
SUPPRESSION_FLAGS = {"(S)", "(NA)"}  # (S) = did not meet publication standards, (NA) = n/a

# Header cells look like "Jan. 2026", "May 2026" or "Sep. 2026(p)" (p = preliminary).
_MONTH_HEADER = re.compile(r"^([A-Za-z]{3})[a-z]*\.?\s+(\d{4})\s*(\(p\))?$")
_MONTHS = {
    m: i
    for i, m in enumerate(
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1
    )
}
_FOOTNOTE_MARK = re.compile(r"\(\d+\)$")  # e.g. "GAFO(1)", "ADJUSTED(2)"

# (naics_code, kind_of_business, seasonally_adjusted, month, sales_musd, flag, is_preliminary)
MrtsRow = tuple[str | None, str, bool, date, float | None, str | None, bool]


def parse_month_header(cell: object) -> tuple[date, bool] | None:
    """Return (first day of month, is_preliminary) for a month header cell, else None."""
    if not isinstance(cell, str):
        return None
    match = _MONTH_HEADER.match(cell.strip())
    if not match or match.group(1).title() not in _MONTHS:
        return None
    month = date(int(match.group(2)), _MONTHS[match.group(1).title()], 1)
    return month, match.group(3) is not None


def parse_value(cell: object) -> tuple[float | None, str | None]:
    """Return (value, flag). Unknown text raises, so a format change fails loudly."""
    if isinstance(cell, int | float):
        return float(cell), None
    if isinstance(cell, str) and cell.strip() in SUPPRESSION_FLAGS:
        return None, cell.strip()
    raise ValueError(f"unexpected MRTS cell value: {cell!r}")


def _clean_label(cell: object) -> str:
    """Strip whitespace and trailing footnote markers from a label cell."""
    return _FOOTNOTE_MARK.sub("", str(cell or "")).strip()


def _clean_naics(cell: object) -> str | None:
    """NAICS codes arrive as ints, comma lists or blanks; store them as text.

    Spaces are removed because the workbook writes the same list as "4411,4412" in one place
    and "722513, 722514, 722515" in another, and agents filter on this column.
    """
    text = str(cell).replace(" ", "") if cell is not None else ""
    return text or None


def _find_month_columns(rows: list[tuple]) -> tuple[int, dict[int, tuple[date, bool]]]:
    """Find the header row and map column index -> (month, is_preliminary)."""
    for idx, row in enumerate(rows):
        months = {i: parsed for i, c in enumerate(row) if (parsed := parse_month_header(c))}
        if months:
            return idx, months
    raise ValueError("no month header row found in MRTS sheet")


def _is_data_row(row: tuple, month_cols: dict[int, tuple[date, bool]]) -> bool:
    """A data row has a label and at least one number or suppression flag in month columns.

    This skips section headers, blank rows and footnotes without listing them by hand.
    """
    cells = [row[i] for i in month_cols if i < len(row)]
    has_value = any(
        isinstance(c, int | float) or (isinstance(c, str) and c.strip() in SUPPRESSION_FLAGS)
        for c in cells
    )
    return bool(_clean_label(row[1])) and has_value


def parse_sheet(rows: list[tuple]) -> list[MrtsRow]:
    """Flatten one year's sheet into one row per (kind of business, adjustment, month)."""
    header_idx, month_cols = _find_month_columns(rows)
    adjusted: bool | None = None
    out: list[MrtsRow] = []
    for row in rows[header_idx + 1 :]:
        label = _clean_label(row[1] if len(row) > 1 else None)
        if label in ("NOT ADJUSTED", "ADJUSTED"):
            adjusted = label == "ADJUSTED"
            continue
        if adjusted is None or not _is_data_row(row, month_cols):
            continue
        naics = _clean_naics(row[0])
        for col, (month, preliminary) in month_cols.items():
            value, flag = parse_value(row[col])
            out.append((naics, label, adjusted, month, value, flag, preliminary))
    return out


def parse_workbook(path: Path) -> list[MrtsRow]:
    """Parse every year sheet in the MRTS workbook."""
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        rows: list[MrtsRow] = []
        for sheet in workbook.worksheets:
            rows.extend(parse_sheet(list(sheet.iter_rows(values_only=True))))
        return rows
    finally:
        workbook.close()
