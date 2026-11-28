import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from symptom_coder.pipeline import Pipeline  # noqa: E402


@pytest.fixture(scope="session")
def pipe():
    # offline: tests use only the committed code book and MedlinePlus cache
    return Pipeline(online=os.environ.get("SYMPTOM_CODER_ONLINE") == "1")


@pytest.fixture(scope="session")
def run(pipe):
    def _run(note: str) -> dict:
        return pipe.run(note, "test")
    return _run


def decision(result: dict, symptom_substring: str) -> dict:
    hits = [d for d in result["decisions"] if symptom_substring.lower() in d["symptom"].lower()]
    assert hits, f"no decision for {symptom_substring!r}; got {[d['symptom'] for d in result['decisions']]}"
    return hits[0]
