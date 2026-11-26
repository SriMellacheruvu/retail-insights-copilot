"""Trace naming, tags and metadata, following the conventions in CLAUDE.md."""

import subprocess
from functools import lru_cache

import duckdb

from ric.models import provider_of
from ric.schemas import Arm, RunMetadata


@lru_cache
def git_sha() -> str:
    """Short commit SHA, with '-dirty' if there are uncommitted changes."""
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
    return sha.stdout.strip() + ("-dirty" if dirty.stdout.strip() else "")


def data_vintage(con: duckdb.DuckDBPyConnection) -> str:
    """e.g. 'bls:2026-10-01@50dc8509,census_mrts:2026-09-01@a56a014e'."""
    rows = con.execute(
        "SELECT source, latest_month, sha256 FROM data_vintage ORDER BY source"
    ).fetchall()
    return ",".join(f"{src}:{month}@{sha[:8]}" for src, month, sha in rows)


def run_config(
    arm: Arm,
    agent: str,
    agent_version: str,
    model_spec: str,
    tools: int,
    vintage: str,
    repeat_idx: int,
    cache_enabled: bool,
) -> dict:
    """RunnableConfig fields (run_name, tags, metadata) for one agent's run."""
    provider = provider_of(model_spec)
    model = model_spec.partition(":")[2]
    meta = RunMetadata(
        agent_name=agent,
        agent_version=agent_version,
        model=model,
        provider=provider,
        arm=arm,
        git_sha=git_sha(),
    )
    return {
        "run_name": f"arm{arm}.{agent}",
        "tags": [
            f"arm:{arm}",
            f"agent:{agent}",
            f"model:{model}",
            f"provider:{provider}",
            f"tools:{tools}",
        ],
        "metadata": meta.model_dump()
        | {"data_vintage": vintage, "repeat_idx": repeat_idx, "cache_enabled": cache_enabled},
    }


def experiment_prefix(arm: Arm, model_spec: str, tools: int, repeat_idx: int) -> str:
    """e.g. 'armA__gemini-flash-lite-latest__t1__r0' (slashes in model names become '-')."""
    model = model_spec.partition(":")[2].replace("/", "-")
    return f"arm{arm}__{model}__t{tools}__r{repeat_idx}"
