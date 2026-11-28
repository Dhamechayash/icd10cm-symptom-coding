"""Unit tests: code book, Index search, context rules, LLM record/replay."""
import json

import pytest

from symptom_coder.codebook import get_codebook
from symptom_coder.context import analyse
from symptom_coder.diagnoses import extract_diagnoses
from symptom_coder.llm import LLMJudge
from symptom_coder.sections import split_sections


@pytest.fixture(scope="module")
def cb():
    return get_codebook()


@pytest.mark.parametrize("text,code", [
    ("Community acquired pneumonia", "J18.9"), ("Urinary tract infection", "N39.0"), ("Angina", "I20.9"),
    ("Gastro-oesophageal reflux disease", "K21.9"), ("Acute bronchitis", "J20.9"), ("Acute pharyngitis", "J02.9"),
    ("UTI", "N39.0"), ("GERD", "K21.9"), ("Nausea and vomiting", "R11.2"), ("Acute otitis media, right ear", "H66.91"),
    ("Type 2 diabetes mellitus", "E11.9"), ("Iron deficiency anaemia", "D50.9"),
])
def test_diagnosis_coding(cb, text, code):
    dx = extract_diagnoses(f"Impression: {text}.", cb)
    assert dx[0].code == code


def test_excludes1_both_directions(cb):
    assert cb.excludes1("R07.0", "J02.9") and cb.excludes1("J02.9", "R07.0")
    assert not cb.excludes1("R55", "N39.0")


def test_incomplete_code_is_completed(cb):
    code, steps = cb.complete("M25.56-", {"right", "knee"})
    assert code == "M25.561" and cb.billable(code)


def ctx(note, word, dx=False):
    i = note.lower().index(word.lower())
    return analyse(note, i, i + len(word), split_sections(note), target_is_diagnosis=dx)


@pytest.mark.parametrize("note,word,status", [
    ("No fever.", "fever", "denied"),
    ("Denies chest pain or palpitations.", "palpitations", "denied"),
    ("No relief from pain with paracetamol.", "pain", "present"),
    ("Pain not relieved by rest.", "Pain", "present"),
    ("Fever subsided yesterday.", "Fever", "resolved"),
    ("Past history: asthma.", "asthma", "history"),
    ("Seizure 5 years ago, none since.", "Seizure", "history"),
    ("Father had chest pain.", "chest pain", "family"),
    ("Family history: diabetes.", "diabetes", "family"),
    ("Mother reports fever since 2 days.", "fever", "present"),
    ("Cough, no fever.", "Cough", "present"),
])
def test_context(note, word, status):
    assert ctx(note, word).status == status


@pytest.mark.parametrize("note,word,certainty", [
    ("Impression: ? Angina.", "Angina", "uncertain"),
    ("Impression: Pneumonia ruled out.", "Pneumonia", "ruled_out"),
    ("Impression: Pneumonia not ruled out.", "Pneumonia", "uncertain"),
    ("Impression: Pneumonia.", "Pneumonia", "established"),
    ("Impression: Consistent with migraine.", "migraine", "uncertain"),
])
def test_certainty(note, word, certainty):
    assert ctx(note, word, dx=True).certainty == certainty


# ---------------------------------------------------------------- LLM policy
class _Block:
    def __init__(self, text):
        self.type, self.text = "text", text


class _Resp:
    def __init__(self, text):
        self.content, self.stop_reason, self._request_id = [_Block(text)], "end_turn", "req_test"


class FakeClient:
    """Stands in for anthropic.Anthropic(); returns scripted answers."""
    def __init__(self, answers):
        self.answers = list(answers)
        self.messages = self
        self.beta = self

    def create(self, **kw):
        return _Resp(self.answers.pop(0))


YES = '{"routinely_associated": true, "rationale": "Usual feature."}'
NO = '{"routinely_associated": false, "rationale": "Not a usual feature."}'


def test_llm_answers_are_stored_and_replayed(tmp_path):
    j = LLMJudge(client=FakeClient([YES]), cache_dir=tmp_path)
    a = j.judge("burping", "GERD", "K21.9")
    assert a["routinely_associated"] is True and j.calls == 1
    stored = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert "prompt" in stored and stored["raw"] == YES
    j2 = LLMJudge(client=FakeClient([]), cache_dir=tmp_path)       # no answers left: must replay
    assert j2.judge("burping", "GERD", "K21.9")["routinely_associated"] is True and j2.calls == 0


def test_llm_disagreement_becomes_uncertain(tmp_path):
    LLMJudge(client=FakeClient([YES]), cache_dir=tmp_path).judge("burping", "GERD", "K21.9")
    again = LLMJudge(recheck=True, client=FakeClient([NO]), cache_dir=tmp_path).judge("burping", "GERD", "K21.9")
    assert again["disagreement"] is True and again["routinely_associated"] == "uncertain"
