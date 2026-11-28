"""ICD-10-CM FY2026 code book: codes, Tabular instructional notes and the Alphabetic Index.

Everything here is read from the CDC/NCHS release files (see scripts/build_icd_data.py).
Nothing about symptoms or diseases is hand-entered in this module.
"""
from __future__ import annotations

import gzip
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .textutil import WORD, normalise, stem

DATA = Path(__file__).resolve().parents[2] / "data" / "icd10cm_2026"
RELEASE = "ICD-10-CM FY2026 (CDC/NCHS, effective 2025-10-01 to 2026-09-30)"

_CODE_TOKEN = r"[A-Z]\d[0-9A-Z](?:\.[0-9A-Z]{0,4})?-?"
_REF = re.compile(rf"({_CODE_TOKEN})(?:\s*-\s*({_CODE_TOKEN}))?")


def undot(code: str) -> str:
    return code.replace(".", "").rstrip("-")


@dataclass
class IndexHit:
    path: list[str]
    code: str | None
    see: str | None
    covered: int = 0
    extra: int = 0
    trail: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return "Index: " + ", ".join(self.path) + (f" -> {self.code}" if self.code else "")


class CodeBook:
    def __init__(self, data_dir: Path = DATA):
        self.codes: dict[str, tuple[bool, str]] = {}
        with gzip.open(data_dir / "codes.tsv.gz", "rt", encoding="utf-8") as f:
            for line in f:
                code, billable, desc = line.rstrip("\n").split("\t")
                self.codes[code] = (billable == "1", desc)
        with gzip.open(data_dir / "tabular_notes.json.gz", "rt", encoding="utf-8") as f:
            self.notes: dict[str, dict[str, list[str]]] = json.load(f)
        with gzip.open(data_dir / "index.json.gz", "rt", encoding="utf-8") as f:
            self.index: list[dict] = json.load(f)
        # index lookup structures
        self._by_path: dict[tuple[str, ...], dict] = {}
        self._by_main: dict[str, list[dict]] = {}       # full main-term alternative -> entries
        self._by_word: dict[str, list[dict]] = {}       # first word of an alternative -> entries
        for e in self.index:
            key = tuple(normalise(p) for p in e["path"])
            self._by_path.setdefault(key, e)
            for alt in self._alternatives(e["path"][0]):
                self._by_main.setdefault(alt, []).append(e)
                self._by_word.setdefault(alt.split()[0], []).append(e)
        self.vocab = {w for e in self.index for p in e["path"] for w in WORD.findall(normalise(p))}

    # ---------------------------------------------------------------- codes
    def exists(self, code: str) -> bool:
        return code in self.codes

    def billable(self, code: str) -> bool:
        return self.codes.get(code, (False, ""))[0]

    def desc(self, code: str) -> str:
        return self.codes.get(code, (False, ""))[1]

    def ancestors(self, code: str) -> list[str]:
        """'M25.561' -> ['M25.561', 'M25.56', 'M25.5', 'M25'] (only existing codes)."""
        out, c = [], code
        while c:
            if c in self.codes:
                out.append(c)
            if len(c) <= 3:
                break
            c = c[:-1].rstrip(".")
        return out

    def children(self, code: str) -> list[str]:
        base = code.rstrip("-").rstrip(".")
        n = len(undot(base)) + 1
        return [c for c in self.codes if undot(c).startswith(undot(base)) and len(undot(c)) == n]

    def complete(self, code: str, context_words: set[str]) -> tuple[str | None, list[str]]:
        """Complete a code shown with a dash in the Index (e.g. 'M25.56-') to a billable code.

        Child chosen by overlap of its Tabular description with the note's words
        (e.g. 'right'); otherwise the 'unspecified' child. Returns (code, steps).
        """
        steps: list[str] = []
        cur = code.rstrip("-").rstrip(".")
        if cur not in self.codes:
            return None, [f"{code} not in code file"]
        while not self.billable(cur):
            kids = self.children(cur)
            if not kids:
                return None, steps + [f"{cur} is not billable and has no children"]

            def score(k: str) -> tuple[int, int]:
                words = {stem(w) for w in WORD.findall(normalise(self.desc(k)))}
                return (len(words & context_words), "unspecified" in self.desc(k).lower())

            best = max(kids, key=score)
            s = score(best)
            why = "matches note words" if s[0] else ("unspecified child" if s[1] else "first child")
            steps.append(f"{cur} -> {best} ({self.desc(best)}; {why})")
            cur = best
        return cur, steps

    # ------------------------------------------------------- tabular notes
    def notes_for(self, code: str, tag: str) -> list[tuple[str, str]]:
        """Notes of one type that apply to `code`, inherited from its category. [(owner, note)]."""
        out = []
        for anc in self.ancestors(code):
            for n in self.notes.get(anc, {}).get(tag, []):
                out.append((anc, n))
        return out

    @staticmethod
    def _refs(note: str) -> list[tuple[str, str | None]]:
        return [(a, b) for a, b in _REF.findall(note)]

    @staticmethod
    def _matches_ref(code: str, start: str, end: str | None) -> bool:
        c = undot(code)
        s = undot(start)
        if not end:
            return c.startswith(s)
        e = undot(end)
        return s <= c[: len(s)] and c[: len(e)] <= e

    def excludes1(self, a: str, b: str) -> list[str]:
        """Excludes1 notes forbidding codes a and b together (checked both directions)."""
        hits = []
        for x, y in ((a, b), (b, a)):
            for owner, note in self.notes_for(x, "excludes1"):
                if any(self._matches_ref(y, s, e) for s, e in self._refs(note)):
                    hits.append(f"{owner} Excludes1: {note}")
        return hits

    def instructional_notes(self, code: str) -> list[str]:
        out = []
        for tag, label in (("codeFirst", "Code first"), ("useAdditionalCode", "Use additional code"),
                           ("codeAlso", "Code also")):
            for owner, note in self.notes_for(code, tag):
                out.append(f"{owner} {label}: {note.lstrip(', ')}")
        return out

    def inclusion_terms(self, code: str) -> list[tuple[str, str]]:
        return self.notes_for(code, "includes") + self.notes_for(code, "inclusionTerm")

    # ---------------------------------------------------- alphabetic index
    @staticmethod
    def _alternatives(title: str) -> list[str]:
        """'Infection, infected, infective' -> ['infection', 'infected', 'infective'].

        Comma parts are spelling variants only when they share a stem with the first part;
        'Enanthema, viral' is one two-word main term, not two alternatives.
        """
        parts = [normalise(p) for p in title.split(",") if normalise(p)]
        if len(parts) > 1 and not all(p[:4] == parts[0][:4] for p in parts):
            return [normalise(title)]
        return parts

    def lookup(self, path: list[str], _depth: int = 0) -> IndexHit | None:
        """Exact Index path lookup, following 'see' cross references."""
        key = tuple(normalise(p) for p in path)
        e = self._by_path.get(key)
        if e is None:
            # allow a path whose main term is one of a comma list ('Edema' -> 'Edema, edematous')
            for cand in self._by_main.get(key[0], []):
                ck = tuple(normalise(p) for p in cand["path"])
                if len(ck) == len(key) and ck[1:] == key[1:]:
                    e = cand
                    break
        if e is None:
            return None
        hit = IndexHit(path=e["path"], code=e.get("code"), see=e.get("see") or e.get("seeAlso"))
        return self._follow(hit, _depth)

    def _follow(self, hit: IndexHit, depth: int = 0) -> IndexHit:
        if hit.code or not hit.see or depth > 3:
            return hit
        target = [p.strip() for p in hit.see.split(",")]
        nxt = self.lookup(target, depth + 1)
        if nxt is None:
            return hit
        nxt.trail = hit.trail + [f"Index: {', '.join(hit.path)} - see {hit.see}"] + nxt.trail
        return nxt

    @lru_cache(maxsize=4096)
    def search(self, text: str) -> IndexHit | None:
        """Find the Index entry that best covers the words of a diagnosis/symptom phrase.

        Main term must be one of the phrase's words; each subterm must be covered by the
        phrase. Score = phrase words covered (titles + nonessential modifiers), then fewer
        uncovered subterm words, then shallower. This mirrors how a coder reads the Index:
        main term = the condition noun, subterms = the modifiers written in the note.
        """
        words = [stem(w) for w in WORD.findall(normalise(text))]
        wset = set(words)
        cands: list[tuple[tuple, IndexHit]] = []
        seen_mains = set()
        for w_raw in WORD.findall(normalise(text)):
            for key in {w_raw, stem(w_raw)}:
                for e in self._by_word.get(key, []):
                    if id(e) in seen_mains:
                        continue
                    seen_mains.add(id(e))
                    if not (e.get("code") or e.get("see") or e.get("seeAlso")):
                        continue
                    sub_ok, covered, extra, title_cov = True, set(), 0, 0
                    for i, (title, nemod) in enumerate(zip(e["path"], e["nemod"])):
                        tw = {stem(x) for x in WORD.findall(normalise(title))} - {"nos", "with", "of", "and", "or", "in", "the"}
                        # nonessential modifiers: '(without vomiting)' must not count as covering 'vomiting'
                        nw = {stem(x) for part in re.findall(r"\(([^)]*)\)", nemod) or [nemod]
                              if not re.match(r"\s*(?:without|except|not)\b", part)
                              for x in WORD.findall(normalise(part))}
                        if i == 0:
                            alts = [{stem(x) for x in WORD.findall(a)} for a in self._alternatives(title)]
                            hit_alt = [a for a in alts if a and a <= wset]
                            if not hit_alt:
                                sub_ok = False
                                break
                            covered |= hit_alt[0]
                            title_cov += len(hit_alt[0])
                        else:
                            # 'acute or subacute' -> either alternative is enough
                            alts = [{stem(x) for x in WORD.findall(alt)} - {"nos"}
                                    for part in re.split(r"\bor\b", title)
                                    for alt in self._alternatives(part)]
                            alts = [a for a in alts if a]
                            matched = [a for a in alts if a <= wset]
                            if matched:
                                covered |= matched[0]
                                title_cov += len(matched[0])
                            elif tw & wset:
                                covered |= tw & wset
                                title_cov += len(tw & wset)
                                extra += len(tw - wset)
                            else:
                                sub_ok = False
                                break
                        covered |= nw & wset
                    # An entry more specific than the note (uncovered subterm words) would be
                    # over-coding: reject it.
                    if not sub_ok or extra:
                        continue
                    k = (len(covered), title_cov, -len(e["path"]))
                    cands.append((k, IndexHit(path=e["path"], code=e.get("code"),
                                              see=e.get("see") or e.get("seeAlso"),
                                              covered=len(covered), extra=extra)))
        for _, hit in sorted(cands, key=lambda c: c[0], reverse=True):
            hit = self._follow(hit)
            if hit.code:
                return hit
        return None


@lru_cache(maxsize=1)
def get_codebook() -> CodeBook:
    return CodeBook()
