"""Batch input files (.jsonl / .json / .csv / '---' .txt) and expected-answer checking."""
import json

import pytest

from conftest import ROOT
from symptom_coder.__main__ import main
from symptom_coder.batch import Case, check, load_cases

EXAMPLES = ROOT / "data" / "examples"


def test_load_all_formats():
    assert len(load_cases(EXAMPLES / "cases.jsonl")) == 16
    csv_cases = load_cases(EXAMPLES / "cases.csv")
    assert [c.id for c in csv_cases][:2] == ["uti_fainting", "rash_with_uti"]
    assert csv_cases[0].expected == {"burning micturition": "not_coded N39.0", "fainting": "coded R55"}
    assert csv_cases[0].codes == ["N39.0", "R55"]
    assert csv_cases[3].expected == {} and csv_cases[3].codes is None      # empty cells = no expectation
    txt = load_cases(EXAMPLES / "cases.txt")
    assert len(txt) == 3 and txt[0].note.startswith("Complaint: fever")


def test_single_note_txt_is_one_case():
    cases = load_cases(ROOT / "data" / "notes" / "note_1.txt")
    assert len(cases) == 1 and cases[0].id == "note_1"


def test_bad_outcome_is_rejected(tmp_path):
    f = tmp_path / "bad.jsonl"
    f.write_text(json.dumps({"note": "Complaint: fever.", "expected": {"fever": "maybe"}}) + "\n")
    with pytest.raises(ValueError):
        load_cases(f)


def test_check_reports_mismatches(run):
    res = run("Complaint: fever. Impression: Urinary tract infection.")
    assert check(Case("a", "", {"fever": "not_coded N39.0"}, ["N39.0"]), res) == []
    problems = check(Case("b", "", {"fever": "coded R50.9", "cough": "coded"}, ["N39.0", "R50.9"]), res)
    assert len(problems) == 3
    assert any("not found" in p for p in problems)


def test_cli_batch_writes_outputs_and_exit_code(tmp_path):
    f = tmp_path / "two.jsonl"
    f.write_text("\n".join(json.dumps(o) for o in [
        {"id": "ok", "note": "Complaint: sore throat. Impression: Acute pharyngitis.",
         "expected": {"sore throat": "not_coded J02.9"}},
        {"id": "wrong", "note": "Complaint: sore throat. Impression: Acute pharyngitis.",
         "expected": {"sore throat": "coded R07.0"}},
    ]) + "\n")
    out = tmp_path / "out"
    assert main([str(f), "--offline", "--out", str(out)]) == 1          # one expected answer is wrong
    assert {p.name for p in out.iterdir()} == {"ok.json", "wrong.json", "all_notes.json", "summary.csv"}
    assert "sore throat" in (out / "summary.csv").read_text()


def test_web_app_runs_uploaded_file():
    from symptom_coder.batch import parse_cases
    from symptom_coder.web import App
    cases = parse_cases((EXAMPLES / "cases.csv").read_text(), ".csv")
    out = App().run(cases, online=False)
    assert out["totals"] == {"cases": 4, "checked": 3, "passed": 3, "failed": 0}
    assert out["summary_csv"].startswith("case_id,symptom")
