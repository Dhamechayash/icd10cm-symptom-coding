"""Is a symptom 'routinely associated' with a diagnosis?  (ICD-10-CM I.B.5 / I.B.6 / I.C.18.b)

The guidelines do not list which symptoms belong to which disease, so every answer here
has to point at a source. In order of strength:

  5  code book   - an Excludes1 note between the symptom code and the diagnosis code
                   (I.A.12.a), or the diagnosis code's own inclusion terms naming the symptom
                   (e.g. J02 'includes: acute sore throat').
  4  reference   - the NLM MedlinePlus page / encyclopedia article for the diagnosis lists
                   the symptom (Summary or 'Symptoms' section).
  3  reference   - the diagnosis article's 'Exams and Tests' section names the sign
                   (e.g. 'listen for crackles' for pneumonia), or the symptom's own article
                   names the diagnosis as a cause ('Abnormal belching may be due to: GERD').
  2  model       - an LLM answer, stored with its prompt (optional; see llm.py).

The exact sentence found is returned as the quote.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .codebook import CodeBook
from .diagnoses import Diagnosis
from .extract import Mention
from .sources import Doc, documents_for
from .textutil import normalise, phrase_in

DX_SECTIONS = {"Summary", "Symptoms", "Exams and Tests"}
SYMPTOM_SECTIONS = {"Summary", "Causes"}


@dataclass
class Evidence:
    diagnosis_code: str
    strength: int
    kind: str          # codebook_excludes1 | codebook_inclusion | reference_diagnosis | reference_symptom | llm
    source: str
    quote: str
    url: str = ""
    matched: str = ""

    def as_json(self) -> dict:
        d = {"type": self.kind, "source": self.source, "quote": self.quote}
        if self.url:
            d["url"] = self.url
        if self.matched:
            d["matched_term"] = self.matched
        return d


SYMPTOM_CONTEXT = re.compile(r"symptom|signs?\b|you may (?:have|notice|feel)|can (?:also )?cause|causes? (?:a|an)\b|"
                             r"may be due to|caused by|listen for|common|include", re.I)


def _lead(idx: int, sents: list[str]) -> str | None:
    """For a list item, the line that introduces the list ('The most common symptoms ... are:')."""
    if sents[idx].rstrip().endswith("."):
        return None
    for back in range(idx - 1, max(-1, idx - 10), -1):
        line = sents[back].rstrip()
        if line.endswith(":"):
            return line
        if line.endswith("."):          # a full sentence ends the list: no heading
            return None
    return None


def _search_docs(docs: list[Doc], sections: set[str], terms: list[str]) -> list[tuple[Doc, str, str]]:
    """Best matching sentence per document, best documents first."""
    scored = []
    for doc in docs:
        if doc.section not in sections:
            continue
        sents = doc.sentences()
        best = None
        for i, s in enumerate(sents):
            ns = normalise(s)
            t = next((t for t in terms if len(normalise(t)) >= 3 and phrase_in(t, ns)), None)
            if not t:
                continue
            lead = _lead(i, sents)
            quote = f"{lead} ... {s}" if lead else s
            quality = (3 if doc.section in ("Symptoms", "Causes") else 0) + \
                      (2 if SYMPTOM_CONTEXT.search(lead or s) else 0)
            if best is None or quality > best[0]:
                best = (quality, quote if len(quote) <= 300 else quote[:297] + "...", t)
        if best:
            scored.append((best[0], doc, best[1], best[2]))
    scored.sort(key=lambda x: -x[0])
    return [(doc, quote, t) for _, doc, quote, t in scored]


class Associator:
    def __init__(self, cb: CodeBook, online: bool = True, llm=None):
        self.cb = cb
        self.online = online
        self.llm = llm
        self.consulted: dict[str, str] = {}       # code -> cache status, for the run log

    def _docs(self, code: str | None, keywords: list[str]) -> list[Doc]:
        docs, status = documents_for(code, keywords, online=self.online)
        if code:
            self.consulted[code] = status
        return docs

    def evidence(self, m: Mention, d: Diagnosis) -> list[Evidence]:
        ev: list[Evidence] = []
        if not d.code:
            return ev
        # ---- 1. code book
        if m.code:
            for note in self.cb.excludes1(m.code, d.code):
                ev.append(Evidence(d.code, 5, "codebook_excludes1", "ICD-10-CM FY2026 Tabular List", note))
        terms = [m.label, m.text] + m.synonyms
        for owner, inc in self.cb.inclusion_terms(d.code):
            t = next((t for t in terms if len(normalise(t)) >= 4 and phrase_in(t, normalise(inc))), None)
            if t:
                ev.append(Evidence(d.code, 5, "codebook_inclusion", "ICD-10-CM FY2026 Tabular List",
                                   f"{owner} includes: {inc}", matched=t))
        # ---- 2. the diagnosis's reference pages list the symptom
        dx_docs = self._docs(d.code, d.names)
        for doc, quote, t in _search_docs(dx_docs, DX_SECTIONS, m.synonyms or [m.label]):
            strength = 3 if doc.section == "Exams and Tests" else 4
            ev.append(Evidence(d.code, strength, "reference_diagnosis",
                               f"{doc.publisher}: '{doc.title}' ({doc.section}), retrieved {doc.retrieved}",
                               quote, doc.url, t))
        # ---- 3. the symptom's reference pages name the diagnosis as a cause
        if m.code:
            sym_docs = self._docs(m.code, [m.label] + m.synonyms)
            names = [n for n in d.names if len(normalise(n)) >= 4]
            for doc, quote, t in _search_docs(sym_docs, SYMPTOM_SECTIONS, names):
                ev.append(Evidence(d.code, 3, "reference_symptom",
                                   f"{doc.publisher}: '{doc.title}' ({doc.section}), retrieved {doc.retrieved}",
                                   quote, doc.url, t))
        # ---- 4. optional language model, only when no other source answered
        if not ev and self.llm is not None:
            ans = self.llm.judge(m.label, d.text, d.code)
            if ans and ans.get("routinely_associated") is True:
                ev.append(Evidence(d.code, 2, "llm", f"{ans['model']} (stored: {ans['cache_file']})",
                                   ans.get("rationale", "")))
            elif ans and ans.get("disagreement"):
                ev.append(Evidence(d.code, 0, "llm_disagreement", f"{ans['model']} (stored: {ans['cache_file']})",
                                   "Repeated model answers disagreed."))
        ev.sort(key=lambda e: -e.strength)
        return ev
