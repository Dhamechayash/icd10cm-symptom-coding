"""One test per row of 'Cases your solution must handle'."""
import pytest

from conftest import decision


def test_symptom_of_another_body_system(run):
    r = run("Complaint: heartburn after meals and pain in the left knee. Impression: GERD.")
    d = decision(r, "knee")
    assert (d["outcome"], d["code"], d["guideline"]) == ("coded", "M25.562", "I.B.6")


@pytest.mark.parametrize("impression", ["? Angina", "Angina?", "probable angina", "suspected angina",
                                        "to rule out angina", "r/o angina", "angina likely",
                                        "angina - not ruled out", "Working diagnosis: angina"])
def test_uncertain_diagnosis(run, impression):
    head = "" if impression.startswith("Working") else "Impression: "
    r = run(f"Complaint: chest pain on exertion. {head}{impression}.")
    assert r["diagnoses"][0]["certainty"] == "uncertain"
    assert "I20.9" not in r["codes_to_report"]
    d = decision(r, "chest pain")
    assert (d["outcome"], d["code"], d["guideline"]) == ("coded", "R07.9", "IV.H")


@pytest.mark.parametrize("note,symptom", [
    ("Complaint: cough for 2 days. No fever. Impression: Acute bronchitis.", "fever"),
    ("Complaint: palpitations, denies chest pain. Impression: Palpitations.", "chest pain"),
    ("Complaint: diarrhoea. No vomiting or fever. Impression: Acute gastroenteritis.", "vomiting"),
    ("Complaint: headache, negative for fever. Impression: Migraine.", "fever"),
])
def test_denied_symptom(run, note, symptom):
    d = decision(run(note), symptom)
    assert d["outcome"] == "not_a_symptom_today" and d["status"] == "denied"


def test_negation_scope_stops(run):
    r = run("Complaint: No fever, cough for 3 days. Impression: Acute bronchitis.")
    assert decision(r, "fever")["status"] == "denied"
    assert decision(r, "cough")["outcome"] == "not_coded"          # present, explained by bronchitis


def test_no_relief_is_not_a_denial(run):
    r = run("Complaint: no relief from abdominal pain after antacids. Impression: Acute gastritis.")
    d = decision(r, "abdominal pain")
    assert d["outcome"] == "not_coded" and d["explained_by"] == "K29.00"


def test_past_history(run):
    r = run("Complaint: sore throat. H/o seizure 5 years back, not on medication. Impression: Acute pharyngitis.")
    d = decision(r, "seizure")
    assert d["outcome"] == "not_a_symptom_today" and d["status"] == "history"


def test_ho_with_current_duration_is_presenting_history(run):
    r = run("H/o fever since 3 days. Impression: Urinary tract infection.")
    assert decision(r, "fever")["outcome"] == "not_coded"


def test_family_member(run):
    r = run("Complaint: cough for 2 days. Mother has diabetes. Impression: Acute bronchitis.")
    d = decision(r, "diabetes")
    assert d["outcome"] == "not_a_symptom_today" and d["status"] == "family"
    assert not any(c.startswith("E11") for c in r["codes_to_report"])


def test_informant_is_not_the_experiencer(run):
    r = run("Complaint: Mother says the child had vomiting since morning.")
    d = decision(r, "vomiting")
    assert d["outcome"] == "coded" and d["code"] == "R11.10"


def test_no_diagnosis_at_all(run):
    r = run("Complaint: headache and dizziness for 2 days.")
    assert r["diagnoses"] == []
    for s, code in (("headache", "R51.9"), ("dizziness", "R42")):
        d = decision(r, s)
        assert (d["outcome"], d["code"], d["guideline"]) == ("coded", code, "I.B.4")


def test_two_diagnoses_could_explain(run):
    r = run("Complaint: abdominal pain for 1 week. Impression: Gastritis and constipation.")
    assert [d["code"] for d in r["diagnoses"]] == ["K29.70", "K59.00"]
    d = decision(r, "abdominal pain")
    assert d["outcome"] == "not_coded"
    assert d["explained_by"] in ("K29.70", "K59.00")
    assert d["other_explaining_diagnoses"] and d["why_this_diagnosis"]


def test_symptom_only_partly_explained(run):
    r = run("Complaint: cough for 3 weeks, swelling of both feet. Impression: Acute bronchitis.")
    assert decision(r, "cough")["outcome"] == "not_coded"
    assert decision(r, "swelling")["outcome"] in ("coded", "query")


def test_not_enough_written(run):
    r = run("Complaint: pain for 2 days. Impression: Urinary tract infection.")
    d = decision(r, "pain")
    assert d["outcome"] == "query" and "site" in d["question"]
    assert "R52" not in r["codes_to_report"]


def test_excludes1_pair_not_reported_together(run):
    r = run("Complaint: sore throat for 2 days. Impression: Acute pharyngitis.")
    d = decision(r, "sore throat")
    assert d["outcome"] == "not_coded" and d["guideline"] == "I.A.12.a"
    assert "R07.0" not in r["codes_to_report"]


def test_excludes1_between_two_symptoms(run):
    r = run("Complaint: fever with chills for 3 days. Impression: probable malaria.")
    assert decision(r, "fever")["code"] == "R50.9"
    d = decision(r, "chills")
    assert d["outcome"] == "not_coded" and d["guideline"] == "I.A.12.a"
    assert "R68.83" not in r["codes_to_report"]


def test_same_system_without_source_is_queried(run):
    # wheeze is not in the MedlinePlus pneumonia text we hold, and it is respiratory: ask, don't guess
    r = run("Complaint: wheezing. Impression: Community acquired pneumonia.")
    d = decision(r, "wheez")
    assert d["outcome"] in ("query", "not_coded")
    assert d["outcome"] != "coded"
