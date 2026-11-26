"""Entry point for `make ingest`: download (or reuse) raw files, load DuckDB, run checks.

Raw files are cached in `data/raw/`, so reruns are offline and produce the same database.
Pass --refresh to download the latest published data.
"""

import argparse
import hashlib
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import httpx

from ingest import bls, census_mrts
from ingest.checks import run_checks
from ingest.load import VintageRow, write_all
from ric.settings import get_settings


def download_file(url: str, path: Path, refresh: bool) -> Path:
    """Download `url` to `path` unless it is already there."""
    if path.exists() and not refresh:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    response = httpx.get(url, follow_redirects=True, timeout=120.0)
    response.raise_for_status()
    path.write_bytes(response.content)
    return path


def vintage_row(source: str, url: str, paths: list[Path], latest: date) -> VintageRow:
    """Describe which raw files a table was built from, for trace metadata."""
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.read_bytes())
    mtime = max(p.stat().st_mtime for p in paths)
    retrieved = datetime.fromtimestamp(mtime, tz=UTC).replace(tzinfo=None).isoformat()
    return (source, url, retrieved, digest.hexdigest(), latest.isoformat())


def main() -> None:
    """Build data/retail.duckdb from public Census and BLS data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="re-download raw files")
    args = parser.parse_args()
    settings = get_settings()

    mrts_path = download_file(census_mrts.MRTS_URL, settings.raw_dir / "mrts.xlsx", args.refresh)
    mrts_rows = census_mrts.parse_workbook(mrts_path)

    bls_paths = bls.download(
        settings.raw_dir, date.today().year, settings.bls_api_key or None, args.refresh
    )
    bls_rows = bls.read_rows(bls_paths)

    vintage = [
        vintage_row("census_mrts", census_mrts.MRTS_URL, [mrts_path], max(r[3] for r in mrts_rows)),
        vintage_row("bls", bls.API_URL, bls_paths, max(r[1] for r in bls_rows)),
    ]
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(settings.db_path)) as con:
        write_all(con, mrts_rows, bls_rows, vintage)
        failures = run_checks(con)
    if failures:
        raise SystemExit("Data-quality checks failed:\n  " + "\n  ".join(failures))
    print(f"Loaded {len(mrts_rows):,} MRTS rows and {len(bls_rows):,} BLS rows.")
    for source, _, retrieved, _, latest in vintage:
        print(f"  {source}: latest month {latest}, retrieved {retrieved}")


if __name__ == "__main__":
    main()
