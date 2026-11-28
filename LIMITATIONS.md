# Known limitations and failure cases

Every example below was run through the current code (`python3 run.py note.txt`). The output shown is what the program actually gives.

1. **Symptoms the lexicon does not know are missed without warning.** Symptom finding uses a list of about 60 symptoms plus pain sites, so anything outside it never reaches a decision.
   *Example:* "headache on one side with nausea and **sensitivity to light**. Impression: Migraine." Photophobia gets no entry in `symptoms[]` and no decision.

2. **A source that names a symptom is read as "routinely associated", even when the source is about a different group of patients.** Encyclopedia articles are chosen by title, so a children's article can explain an adult's symptom.
   *Example:* "wheezing … Impression: Community acquired pneumonia." Wheezing is marked `not_coded` (I.B.5). The quote comes from *"Common symptoms of pneumonia in children include: … Wheezing"*. Burping with GERD is likewise backed by the children's GERD article.

3. **Reverse evidence ("X may be due to Y") is weaker than "routinely associated", and diagnosis names are matched as plain text.**
   *Example:* "frequency of urination … Impression: Acute cystitis." The frequency is explained by the sentence *"Less common causes include: … Interstitial cystitis"*, which is a different disease that shares the word "cystitis". The outcome (not coded) is right, but the evidence is wrong.

4. **Diagnosis coding uses the Index default and nothing more specific.** Organism, "with" combination codes and "use additional code" instructions are reported in `instructional_notes`, but they are never acted on. Commas inside a disease name break the item apart.
   *Example:* "Impression: Hand, foot and mouth disease." This gives an uncodable diagnosis "Hand" and **B08.8**. The correct code is B08.4. *Example:* "Viral fever" is coded **R50.9** (Index: Fever). Many coders would use B34.9.

5. **A diagnosis the Index search cannot match turns every symptom into a query.**
   *Example:* "fever and joint pain. Impression: Chikungunya." The program finds no code for Chikungunya (the Index has it under *Fever, chikungunya*, A92.0), so both symptoms become queries. That is safe, but it is not useful.

6. **The body-system fallback is coarse.** When no source links a symptom to the diagnosis, the symptom is coded if it belongs to a different body system. That does not catch a cause the doctor did not write down.
   *Example:* Note 5: "swelling of both feet" with acute bronchitis is coded **R60.0** (I.B.6). Bilateral pedal oedema with exertional breathlessness may point to heart failure, and a coder might query that. *Example:* "dizziness on standing. Impression: Hypertension" is coded **R42**, with no question about medication-related hypotension.

7. **Resolved-today wording is only partly understood.** Words like "subsided" and "resolved" are detected. Adjective forms like "afebrile", and an onset in days ("fever 2 days ago, now afebrile"), are not.
   *Example:* "fever 2 days ago, now afebrile, cough. Impression: Acute bronchitis." Fever is treated as present today. Here it is harmlessly not coded, but with no impression it would be coded R50.9.

8. **The "Provisional diagnosis" header is treated as uncertain (IV.H "working diagnosis").** Clinics that use this header for a firm diagnosis will see it left uncoded.
   *Example:* "burning micturition. Provisional diagnosis: Urinary tract infection." This reports **R30.0** and not N39.0.

9. **Reference coverage depends on the cache when offline.** 148 common codes are cached. A new diagnosis is fetched from MedlinePlus only if the network is up. Offline, its symptoms fall back to the body-system rule and more queries.
   *Example:* with `--offline`, a diagnosis outside the cache gets `sources_searched: […(not cached (offline))]`, and any same-system symptom becomes a query.

10. **The LLM fallback was never run against the live API for this submission.** The record/replay and disagreement-to-query logic is tested only with a stub client. All submitted outputs were produced without a model.

11. **Only English notes and a short abbreviation list are handled.** Spelling variants are limited to common British forms (oesophageal, oedema, diarrhoea, anaemia). Unknown abbreviations are left unexpanded and usually fail the Index lookup (see 5).
