"""Render semantic/metrics.yaml and semantic/examples.yaml into the text every agent prompt
includes. One function builds it, so every arm sees exactly the same data description."""

import json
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


def render_examples(spec: dict) -> str:
    """Worked examples: question, each query with its real result, then the final output."""
    lines = [
        "## Worked examples",
        "These are different questions from the ones you will get. Follow the workflow and "
        "output shape, not the numbers.",
    ]
    for i, ex in enumerate(spec["examples"], start=1):
        lines.append(f"\n### Example {i}: {ex['name']}\nQuestion: {ex['question']}")
        for step in ex["steps"]:
            lines.append(f"Query: {step['sql']}\nResult rows: {json.dumps(step['result'])}")
        lines.append(f"Final output: {json.dumps(ex['output'])}")
    return "\n".join(lines)


@lru_cache
def load_semantic_text(
    path: Path = Path("semantic/metrics.yaml"),
    examples_path: Path = Path("semantic/examples.yaml"),
) -> str:
    """Read and render the semantic layer and worked examples once per process."""
    examples = render_examples(yaml.safe_load(examples_path.read_text()))
    return render(yaml.safe_load(path.read_text())) + "\n\n" + examples
