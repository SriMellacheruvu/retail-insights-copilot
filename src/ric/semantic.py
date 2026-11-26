"""Render semantic/metrics.yaml into the data-description text every agent prompt includes."""

from functools import lru_cache
from pathlib import Path

import yaml


def render(spec: dict) -> str:
    """Turn the parsed YAML into compact Markdown-style text for a prompt."""
    lines = ["## Tables"]
    for table, info in spec["tables"].items():
        lines.append(f"### {table}\n{info['description']}")
        lines += [f"- {col}: {desc}" for col, desc in info.get("columns", {}).items()]
    lines.append("\n## Metrics")
    for name, info in spec["metrics"].items():
        lines.append(f"- {name}: {info['description']} Formula: {info['formula']}")
    lines.append("\n## Rules")
    lines += [f"- {rule}" for rule in spec["rules"]]
    lines.append("\n## Glossary")
    lines += [f"- {term}: {meaning}" for term, meaning in spec["glossary"].items()]
    return "\n".join(lines)


@lru_cache
def load_semantic_text(path: Path = Path("semantic/metrics.yaml")) -> str:
    """Read and render the semantic layer once per process."""
    return render(yaml.safe_load(path.read_text()))
