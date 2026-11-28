# Linking symptoms to diagnoses with the ICD-10-CM Guidelines

**Read [LIMITATIONS.md](LIMITATIONS.md) first.** It lists what this program gets wrong, with one example each.

```bash
python3 run.py        # six sample notes -> output/note_1.json … note_6.json (+ all_notes.json)
python3 -m pytest     # tests (pip install pytest)
python3 run.py -i     # interactive: paste a note, see the decisions at once
python3 run.py --ui   # local web page (127.0.0.1:8765): upload a file or paste a note
python3 run.py data/examples/cases.jsonl --out results/   # many notes in one file, answers checked
```
**Batch files.** A batch file holds many notes: `.jsonl`, `.json`, `.csv`, or a `.txt` with `---` between notes. A case can add `"expected": {"fever": "not_a_symptom_today", "knee": "coded M25.562"}` and `"codes_to_report"`. Those cases are marked PASS or FAIL, mismatches are listed with the reason, and the exit code is 1 if any case fails. Every run also writes `summary.csv`, one row per decision. See `data/examples/` for one file of each format.
The program uses only the Python ≥ 3.10 standard library. It needs no API key and runs offline. `python3 run.py note.txt` runs any note. Other flags: `--offline`, `--stdout`, `--llm`.

**Releases.** Codes: **ICD-10-CM FY2026** (CDC/NCHS, 1 Oct 2025 – 30 Sep 2026), built from the code file, Tabular XML and Index XML (`scripts/build_icd_data.py`). Rules: **Official Guidelines FY2026**. Each cited paragraph is quoted word for word in `guidelines.py` and in every output's `meta.guidelines_cited`. A test checks that every reported code exists and is complete (billable).

## How symptoms are found — `extract.py`, `lexicon.py`, `context.py`
1. The note is split into complaint / history / exam / impression / plan. Symptoms come from complaint, history and exam. Diagnoses come only from the impression.
2. `lexicon.py` lists about 60 symptoms and signs and how notes write them ("burning micturition", "loose motions", "creps"). Each entry also has its **Alphabetic Index path** (*Pain → joint → knee*). A pain grammar covers 25 sites ("pain in the right knee", "pain abdomen"). A bare "pain" with no site is kept so the rules can query it.
3. The code is read from the FY2026 Index, never typed by hand. A dash code (`M25.56-`) is completed from its Tabular children using words in the note ("right" gives `M25.561`). If the note gives no detail, the *unspecified* child is used. Bilateral pain with no bilateral code gives right and left codes. Cough duration picks R05.1, R05.2 or R05.3.
4. **Context** uses ConText-style triggers with a direction and a scope, and terminators end the scope. *Pseudo-triggers* stop false hits: "no relief from pain" and "not relieved" do not deny the pain, "not ruled out" means uncertain, and "Mother says he vomited" is an informant, not the experiencer. The results are denied, history ("H/o … 5 years back"), family or resolved. A current-duration cue ("H/o fever since 3 days") overrides "H/o".
5. **Evidence** is the clause holding the symptom, cut from the note by character offsets, so it is an exact quote (`span`).

## How diagnoses are read — `diagnoses.py`, `codebook.py`
The impression is split at commas, full stops, "vs" and "and". "And" is split only when the Index has no single entry for the pair, so "nausea and vomiting" gets R11.2. Abbreviations are expanded (UTI, GERD, URTI …). Each item is looked up in the **Alphabetic Index** the way a coder reads it: the main term is the condition noun, and every subterm must be a word in the note. Entries more specific than the note are rejected as over-coding, and *see* references are followed. Certainty uses the IV.H wording: `?`, probable, suspected, likely, r/o, rule out, consistent with, working diagnosis, vs. "Ruled out" means the diagnosis is excluded.

## How a symptom is tied to a diagnosis — `associate.py`, `sources.py`
Every association names its source and quotes the sentence it relied on (`association_evidence`). Sources, strongest first:

| | source | example |
|---|---|---|
| 5 | **Code book**: an Excludes1 note between the two codes, or the diagnosis's inclusion terms | R07.0 *Excludes1: sore throat (acute) NOS (J02.9)* |
| 4 | **NLM MedlinePlus**: the diagnosis's topic summary or encyclopedia *Symptoms* section | UTI: *"Pain or burning with urination"* |
| 3 | MedlinePlus: the diagnosis's *Exams and Tests* section, or the symptom's article naming the diagnosis as a cause | *"…listen for crackles…"*; *"Abnormal belching may be due to: … GERD"* |
| 2 | Optional LLM answer, stored with its prompt (`--llm`) | — |

Pages are found automatically. The ICD-10-CM code goes to **MedlinePlus Connect** (NLM's code-to-page service), then to the health-topic page, then to the encyclopedia articles whose titles name the condition. Fetched text is **cached with URL and retrieval date** in `data/sources/medlineplus/`. The cache (common outpatient codes) is committed, so results repeat and work offline. With network access, new codes are fetched and saved. The lexicon's synonyms ("pain or burning when you urinate" ↔ *burning micturition*) are only wording. No file lists symptoms per disease.

## Where each rule lives — `rules.py` (`DecisionEngine._one`)
| outcome | when | guideline |
|---|---|---|
| `not_a_symptom_today` | denied / history / family / resolved | IV.J |
| `query` | "pain" with no site; symptom or impression cannot be coded | I.B.18 |
| `coded` | only uncertain diagnoses ("? angina") | **IV.H** |
| `coded` | no impression | **I.B.4** (IV.D, I.C.18.a) |
| `not_coded` | an Excludes1 note joins the symptom and diagnosis codes | **I.A.12.a** |
| `not_coded` | a source ties the symptom to a stated diagnosis | **I.B.5** (I.C.18.b) |
| `query` | no source, but the same body system or a whole-body symptom | I.B.6 / I.B.18 |
| `coded` | no source, different body system | **I.B.6** (I.C.18.a) |
| `not_coded` | two coded symptoms with an Excludes1 note between them (fever + chills) | I.A.12.a |

**Two possible diagnoses.** The diagnosis with the stronger source wins, then the first-listed one. `why_this_diagnosis` says why the other was not needed. **A wrong code costs more than a query**, so when no source settles the case the rules ask the provider (`question`) rather than guess. *Code first* and *use additional code* notes go into `instructional_notes`. Symptoms linked to an injury ("after a fall") get a `coder_note`.

## Output
Each note gets one JSON object. `diagnoses[]` holds text, code, certainty, `reportable`, quote and Index trace. `symptoms[]` holds text, `evidence` quote, span, status with its cue, and code with its trace. `decisions[]` has one entry per symptom: `outcome`, `code` / `explained_by` / `question`, `guideline`, a one-sentence `reason`, and `association_evidence` (or `sources_searched` when nothing was found). The object also has `codes_to_report` and `meta` (releases, guideline text, input hash). Denied, past and family items stay in `symptoms[]`, marked by `status`.

## Language model (optional) — `llm.py`
The model (`claude-opus-5-5`) is used only when the code book and MedlinePlus are both silent. The prompt holds only the symptom and diagnosis names, never note text. **Every prompt and answer** is saved to `data/llm_cache/<sha256>.json`, and later runs replay the saved answer, so runs repeat. `--llm-recheck` asks again. If the answer changed, both answers are kept, the pair is marked `disagreement`, and the decision becomes a **query**. A model answer can only explain a symptom. It can never add a code. The sample outputs were made **without** the model. Its code path is tested with a stub client.

# Linking symptoms to diagnoses with the ICD-10-CM Guidelines

**▶ Demo video (4 min):** [https://drive.google.com/…your-link…](https://drive.google.com/file/d/1ryk8ykBNTcz1b8iPWC3iHOUfTilSF-6B/view?usp=sharing)

**Read [LIMITATIONS.md](LIMITATIONS.md) first.** …
