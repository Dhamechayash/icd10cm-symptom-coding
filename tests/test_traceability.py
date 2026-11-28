"""Evidence is quoted exactly, every code is complete, every decision cites a guideline,
and two runs give the same output."""
import json

import pytest

from conftest import ROOT
from symptom_coder.codebook import get_codebook
from symptom_coder.guidelines import GUIDELINES

NOTES = {p.stem: p.read_text().strip() for p in sorted((ROOT / "data" / "notes").glob("*.txt"))}
OUTCOMES = {"not_coded", "coded", "query", "not_a_symptom_today"}


@pytest.fixture(scope="module")
def results(run):
    return {k: (v, run(v)) for k, v in NOTES.items()}


def test_evidence_is_exact_quote(results):
    for note, r in results.values():
        for s in r["symptoms"]:
            assert s["evidence"] in note
            a, b = s["span"]
            assert note[a:b] == s["text"]
        for d in r["diagnoses"]:
            assert d["evidence"] in note


def test_codes_exist_and_are_complete(results):
    cb = get_codebook()
    for _, r in results.values():
        for c in r["codes_to_report"]:
            assert cb.exists(c) and cb.billable(c), c
        for d in r["decisions"]:
            for c in [d.get("code")] + d.get("additional_codes", []):
                if c:
                    assert cb.billable(c), c


def test_every_decision_is_reasoned(results):
    for _, r in results.values():
        assert len(r["decisions"]) == len(r["symptoms"])
        for d in r["decisions"]:
            assert d["outcome"] in OUTCOMES
            assert d["guideline"] in GUIDELINES
            assert d["reason"] and d["reason"].count(". ") == 0          # one sentence
            if d["outcome"] == "not_coded":
                assert d["explained_by"]
            if d["outcome"] == "coded":
                assert d["code"]
            if d["outcome"] == "query":
                assert d["question"].endswith("?") or d["question"].endswith(".")


def test_not_coded_decisions_cite_a_source(results):
    for _, r in results.values():
        for d in r["decisions"]:
            if d["outcome"] == "not_coded" and d["guideline"] in ("I.B.5", "I.A.12.a"):
                assert d.get("association_evidence") or "stated diagnosis itself" in d["reason"] \
                       or "Excludes1" in d["reason"]


def test_repeatable(pipe):
    for note in NOTES.values():
        a = json.dumps(pipe.run(note, "x"), sort_keys=True)
        b = json.dumps(pipe.run(note, "x"), sort_keys=True)
        assert a == b


def test_committed_outputs_match_current_code(results):
    for name, (_, r) in results.items():
        stored = json.loads((ROOT / "output" / f"{name}.json").read_text())
        r = dict(r, note_id=name)
        assert stored["decisions"] == r["decisions"], f"output/{name}.json is stale: rerun python3 run.py"
