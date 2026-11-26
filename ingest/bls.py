"""BLS CPI and average prices via the public timeseries API.

Works without a key (API v1: 25 series and 10 years per request, 25 requests per day). With
BLS_API_KEY set it uses v2, which has higher limits; the request shape is the same.
"""

import json
from datetime import date
from pathlib import Path

import httpx

API_URL = "https://api.bls.gov/publicAPI/{version}/timeseries/data/"
START_YEAR = 2010
WINDOW_YEARS = 10  # v1 limit per request

# series_id -> (title, measure, unit, seasonally_adjusted). U.S. city average, CPI-U.
SERIES: dict[str, tuple[str, str, str, bool]] = {
    "CUUR0000SA0": ("All items", "cpi", "index 1982-84=100", False),
    "CUSR0000SA0": ("All items", "cpi", "index 1982-84=100", True),
    "CUUR0000SAF1": ("Food", "cpi", "index 1982-84=100", False),
    "CUUR0000SAF11": ("Food at home", "cpi", "index 1982-84=100", False),
    "CUSR0000SAF11": ("Food at home", "cpi", "index 1982-84=100", True),
    "CUUR0000SEFV": ("Food away from home", "cpi", "index 1982-84=100", False),
    "CUUR0000SAF111": ("Cereals and bakery products", "cpi", "index 1982-84=100", False),
    "CUUR0000SAF112": ("Meats, poultry, fish, and eggs", "cpi", "index 1982-84=100", False),
    "CUUR0000SEFJ": ("Dairy and related products", "cpi", "index 1982-84=100", False),
    "CUUR0000SAF113": ("Fruits and vegetables", "cpi", "index 1982-84=100", False),
    "CUUR0000SAF114": ("Nonalcoholic beverages", "cpi", "index 1982-84=100", False),
    "CUUR0000SAF115": ("Other food at home", "cpi", "index 1982-84=100", False),
    "APU0000708111": ("Eggs, grade A, large", "avg_price", "dollars per dozen", False),
    "APU0000709112": ("Milk, fresh, whole, fortified", "avg_price", "dollars per gallon", False),
    "APU0000702111": ("Bread, white, pan", "avg_price", "dollars per pound", False),
    "APU0000703112": ("Ground beef, 100% beef", "avg_price", "dollars per pound", False),
    "APU0000711211": ("Bananas", "avg_price", "dollars per pound", False),
    "APU0000706111": ("Chicken, fresh, whole", "avg_price", "dollars per pound", False),
    "APU0000717311": ("Coffee, 100%, ground roast", "avg_price", "dollars per pound", False),
    "APU000074714": ("Gasoline, unleaded regular", "avg_price", "dollars per gallon", False),
}

# (series_id, month, value)
BlsRow = tuple[str, date, float]


def year_windows(start: int, end: int, size: int = WINDOW_YEARS) -> list[tuple[int, int]]:
    """Split [start, end] into inclusive windows of at most `size` years."""
    return [(y, min(y + size - 1, end)) for y in range(start, end + 1, size)]


def fetch_window(start: int, end: int, api_key: str | None) -> dict:
    """POST one request for all series in a year window and return the JSON payload."""
    body: dict = {"seriesid": list(SERIES), "startyear": str(start), "endyear": str(end)}
    if api_key:
        body["registrationkey"] = api_key
    url = API_URL.format(version="v2" if api_key else "v1")
    response = httpx.post(url, json=body, timeout=60.0)
    response.raise_for_status()
    payload = response.json()
    if payload.get("status") != "REQUEST_SUCCEEDED":
        raise RuntimeError(f"BLS request failed: {payload.get('status')} {payload.get('message')}")
    return payload


def download(raw_dir: Path, end_year: int, api_key: str | None, refresh: bool) -> list[Path]:
    """Save one JSON file per year window; reuse saved files unless `refresh`."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for start, end in year_windows(START_YEAR, end_year):
        path = raw_dir / f"bls_{start}_{end}.json"
        if refresh or not path.exists():
            path.write_text(json.dumps(fetch_window(start, end, api_key)))
        paths.append(path)
    return paths


def parse_payload(payload: dict) -> list[BlsRow]:
    """Monthly observations only. M13 (annual average) and '-' (not available) are skipped."""
    rows: list[BlsRow] = []
    for series in payload["Results"]["series"]:
        for obs in series["data"]:
            period, value = obs["period"], obs["value"].strip()
            if period == "M13" or value == "-":
                continue
            month = date(int(obs["year"]), int(period.removeprefix("M")), 1)
            rows.append((series["seriesID"], month, float(value)))
    return rows


def read_rows(paths: list[Path]) -> list[BlsRow]:
    """Parse every saved response file."""
    return [row for path in paths for row in parse_payload(json.loads(path.read_text()))]
