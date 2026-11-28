"""Warm the MedlinePlus cache (data/sources/medlineplus/) so runs work offline.

Fetches reference documents for
  * every symptom code the lexicon can produce, and
  * a list of common outpatient diagnoses (coded through the FY2026 Alphabetic Index).
The list below only names diagnoses to pre-download; it holds no symptom associations.

Usage: python scripts/prefetch_sources.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from symptom_coder.codebook import get_codebook  # noqa: E402
from symptom_coder.diagnoses import extract_diagnoses  # noqa: E402
from symptom_coder.lexicon import CONCEPTS, PAIN_SITES  # noqa: E402
from symptom_coder.sources import cache_path, documents_for  # noqa: E402

COMMON_DIAGNOSES = [
    "community acquired pneumonia", "urinary tract infection", "acute cystitis", "pyelonephritis", "angina",
    "gastroesophageal reflux disease", "acute bronchitis", "acute pharyngitis", "acute tonsillitis",
    "streptococcal pharyngitis", "acute upper respiratory infection", "common cold", "influenza", "acute sinusitis",
    "allergic rhinitis", "acute otitis media", "otitis externa", "bronchial asthma", "chronic obstructive pulmonary disease",
    "covid-19", "gastritis", "acute gastritis", "constipation", "acute gastroenteritis", "irritable bowel syndrome",
    "peptic ulcer", "dyspepsia", "hemorrhoids", "appendicitis", "cholelithiasis", "hepatitis", "migraine",
    "tension headache", "vertigo", "hypertension", "type 2 diabetes mellitus", "hypothyroidism", "iron deficiency anemia",
    "heart failure", "atrial fibrillation", "deep vein thrombosis", "osteoarthritis knee", "low back pain",
    "sciatica", "gout", "rheumatoid arthritis", "plantar fasciitis", "sprain of ankle", "cellulitis", "scabies",
    "urticaria", "atopic dermatitis", "tinea corporis", "acne", "conjunctivitis", "dengue fever", "malaria",
    "typhoid fever", "tuberculosis", "viral infection", "kidney stone", "renal colic", "anxiety", "depression",
    "insomnia", "vaginitis", "dysmenorrhea", "benign prostatic hyperplasia", "chickenpox", "herpes zoster",
]


def main() -> None:
    cb = get_codebook()
    codes: dict[str, list[str]] = {}
    for c in CONCEPTS:
        hit = cb.lookup(c.index)
        if hit and hit.code:
            code, _ = cb.complete(hit.code, set()) if not cb.billable(hit.code.rstrip("-")) else (hit.code, [])
            if code:
                codes.setdefault(code, [c.label] + c.synonyms)
    for key, (path, _, syn) in PAIN_SITES.items():
        if path[0].startswith("Tabular:"):
            code = path[0].split(":", 1)[1]
        else:
            hit = cb.lookup(path)
            code = hit.code if hit else None
        if code:
            full, _ = cb.complete(code, set()) if not cb.billable(code.rstrip("-")) else (code, [])
            if full:
                codes.setdefault(full, [f"{key} pain"] + syn)
    for dx in COMMON_DIAGNOSES:
        for d in extract_diagnoses(f"Impression: {dx}.", cb):
            if d.code:
                codes.setdefault(d.code, d.names)
    todo = [c for c in codes if not cache_path(c).exists()]
    print(f"{len(codes)} codes, {len(todo)} to fetch")
    for i, code in enumerate(todo, 1):
        docs, status = documents_for(code, codes[code], online=True)
        print(f"[{i}/{len(todo)}] {code}: {status}, {len(docs)} documents", flush=True)
        time.sleep(0.7)        # stay well under MedlinePlus Connect's 100 requests/minute


if __name__ == "__main__":
    main()
