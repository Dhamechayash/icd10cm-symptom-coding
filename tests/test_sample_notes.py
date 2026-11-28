"""The six sample notes, including the worked answers given in the assignment."""
from pathlib import Path

import pytest

from conftest import ROOT, decision

NOTES = {p.stem: p.read_text().strip() for p in sorted((ROOT / "data" / "notes").glob("*.txt"))}


@pytest.fixture(scope="module")
def out(run):
    return {k: run(v) for k, v in NOTES.items()}


def test_note1_pneumonia(out):
    r = out["note_1"]
    assert [(d["code"], d["certainty"]) for d in r["diagnoses"]] == [("J18.9", "established")]
    for s in ("fever", "cough with sputum", "crepitations"):
        d = decision(r, s)
        assert (d["outcome"], d["explained_by"], d["guideline"]) == ("not_coded", "J18.9", "I.B.5")
    assert r["codes_to_report"] == ["J18.9"]


def test_note2_uti_worked_example(out):
    r = out["note_2"]
    assert r["diagnoses"][0]["code"] == "N39.0"
    d = decision(r, "burning micturition")
    assert (d["outcome"], d["explained_by"], d["guideline"]) == ("not_coded", "N39.0", "I.B.5")
    d = decision(r, "fainting")
    assert (d["outcome"], d["code"], d["guideline"]) == ("coded", "R55", "I.B.6")
    ev = [s for s in r["symptoms"] if s["text"] == "fainting"][0]["evidence"]
    assert ev == "one episode of fainting this morning"


def test_note3_uncertain_angina(out):
    r = out["note_3"]
    dx = r["diagnoses"][0]
    assert dx["certainty"] == "uncertain" and dx["reportable"] is False
    d = decision(r, "chest pain")
    assert (d["outcome"], d["code"], d["guideline"]) == ("coded", "R07.9", "IV.H")
    assert r["codes_to_report"] == ["R07.9"]          # angina is NOT reported


def test_note4_gerd_and_knee(out):
    r = out["note_4"]
    assert r["diagnoses"][0]["code"] == "K21.9"
    assert decision(r, "burning in the upper abdomen")["outcome"] == "not_coded"
    assert decision(r, "burping")["outcome"] == "not_coded"
    d = decision(r, "knee")
    assert (d["outcome"], d["code"], d["guideline"]) == ("coded", "M25.561", "I.B.6")   # right knee


def test_note5_partly_explained(out):
    r = out["note_5"]
    assert decision(r, "cough")["outcome"] == "not_coded"
    assert decision(r, "breathlessness")["outcome"] == "not_coded"
    d = decision(r, "swelling of both feet")
    assert d["outcome"] in ("coded", "query")
    assert d.get("code") == "R60.0"


def test_note6_pharyngitis_denied_history(out):
    r = out["note_6"]
    assert r["diagnoses"][0]["code"] == "J02.9"
    d = decision(r, "sore throat")
    assert d["outcome"] == "not_coded" and d["explained_by"] == "J02.9"
    assert d["guideline"] == "I.A.12.a"            # R07.0 Excludes1 J02.9
    assert decision(r, "fever")["outcome"] == "not_a_symptom_today"
    assert decision(r, "fever")["status"] == "denied"
    assert decision(r, "seizure")["status"] == "history"
    assert r["codes_to_report"] == ["J02.9"]
