"""Read the doctor's impression: each stated diagnosis, its ICD-10-CM code, and its certainty."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .codebook import CodeBook
from .context import Context, analyse
from .lexicon import ABBREVIATIONS
from .sections import Section, split_sections
from .textutil import STOPWORDS, WORD, normalise, stem

# words that carry certainty, not the condition: removed before Index lookup
CUE_WORDS = re.compile(
    r"\?|\b(?:not (?:been )?ruled out|not excluded|cannot be (?:ruled out|excluded)|query|probable|probably|possible|possibly|suspected|suspect|suspicion of|likely|r/o|to rule out|rule out|"
    r"ruled out|questionable|doubtful|consider|compatible with|consistent with|suggestive of|working diagnosis|"
    r"presumed|presumptive|differential|impression of|not excluded|cannot be excluded|to be ruled out|vs\.?|versus|"
    r"unlikely|under evaluation|unconfirmed|diagnosis of|dx of|known case of|k/c/o)\b", re.I)
ITEM_SPLIT = re.compile(r"[,;\n]|\.(?:\s|$)|\b\d+[.)]\s|\s(?:&|\+|/)\s|\s+-\s+|\s+(?:vs\.?|versus)\s+", re.I)
QUALIFIER = re.compile(r"^(?:right|left|bilateral|both|rt|lt)\b|^(?:on the )?(?:right|left) side\b|"
                       r"^(?:not )?(?:ruled out|excluded|suspected|likely|unlikely|probable|possible)\b", re.I)
GENERIC_HEADS = {"infection", "disease", "disorder", "syndrome", "pain", "condition", "problem", "acute", "chronic"}

# ICD-10-CM chapter/block -> body system (for the 'same system?' fallback only)
_SYSTEM_RANGES = [
    ("A00", "A09", "gi"), ("A15", "A19", "resp"), ("A30", "A49", "general"), ("A50", "A64", "gu"),
    ("A80", "B34", "general"), ("B35", "B49", "skin"), ("B85", "B89", "skin"),
    ("C00", "D49", "general"), ("D50", "D89", "heme"), ("E00", "E89", "endo"), ("F01", "F99", "psych"),
    ("G00", "G99", "neuro"), ("H00", "H59", "eye"), ("H60", "H95", "ent"), ("I00", "I99", "cardio"),
    ("J00", "J06", "ent"), ("J00", "J99", "resp"), ("K00", "K14", "dental"), ("K00", "K95", "gi"),
    ("L00", "L99", "skin"), ("M00", "M99", "msk"), ("N00", "N99", "gu"), ("O00", "O9A", "gu"),
    ("R00", "R03", "cardio"), ("R04", "R09", "resp"), ("R10", "R19", "gi"), ("R20", "R23", "skin"),
    ("R25", "R29", "neuro"), ("R30", "R39", "gu"), ("R40", "R46", "neuro"), ("R47", "R49", "ent"),
    ("R50", "R69", "general"), ("S00", "T88", "injury"),
]


def code_systems(code: str | None) -> set[str]:
    if not code:
        return set()
    c3 = code[:3]
    out = {s for lo, hi, s in _SYSTEM_RANGES if lo <= c3 <= hi}
    if "ent" in out and c3.startswith("J0"):
        out.add("resp")
    return out


@dataclass
class Diagnosis:
    text: str
    start: int
    end: int
    lookup_text: str
    code: str | None = None
    code_desc: str = ""
    certainty: str = "established"
    context: Context = field(default_factory=Context)
    code_trace: list[str] = field(default_factory=list)
    instructional_notes: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)       # wordings used to find it in reference texts
    systems: set[str] = field(default_factory=set)

    @property
    def reportable(self) -> bool:
        return self.certainty == "established" and self.code is not None


def _expand_abbrev(text: str) -> tuple[str, list[str]]:
    used = []

    def rep(m):
        w = m.group(0)
        exp = ABBREVIATIONS.get(w.lower())
        if exp:
            used.append(w.lower())
            return exp
        return w
    return re.sub(r"\b[A-Za-z][A-Za-z0-9]{1,4}\b", rep, text), used


def _content(text: str) -> set[str]:
    return {stem(w) for w in WORD.findall(normalise(text)) if w not in STOPWORDS}


def _code_item(text: str, cb: CodeBook) -> tuple[str | None, list[str]]:
    hit = cb.search(text)
    if hit is None or not hit.code:
        return None, [f"no Alphabetic Index entry matched '{text}'"]
    trace = hit.trail + [hit.label]
    code = hit.code
    if not cb.billable(code.rstrip("-")):
        full, steps = cb.complete(code, _content(text))
        trace += steps
        code = full
    return code, trace


def _items(sec: Section, note: str) -> list[tuple[int, int]]:
    """Character spans of the items in an impression section."""
    spans, pos = [], sec.start
    for m in ITEM_SPLIT.finditer(note, sec.start, sec.end):
        spans.append((pos, m.start()))
        pos = m.end()
    spans.append((pos, sec.end))
    out = []
    for a, b in spans:
        seg = note[a:b]
        lead = len(seg) - len(seg.lstrip(" .\t"))
        seg = seg.strip(" .\t")
        if seg:
            out.append((a + lead, a + lead + len(seg)))
    return out


def _core_span(note: str, a: int, b: int) -> tuple[int, int]:
    """Span of the condition words inside an item, i.e. without '?', 'probable', 'r/o' ..."""
    text = note[a:b]
    covered = [False] * len(text)
    for m in CUE_WORDS.finditer(text):
        for i in range(m.start(), m.end()):
            covered[i] = True
    idx = [i for i, ch in enumerate(text) if not covered[i] and ch.isalnum()]
    if not idx:
        return a, b
    return a + idx[0], a + idx[-1] + 1


def _merged_items(sec: Section, note: str) -> list[tuple[int, int]]:
    """Re-attach fragments like 'right ear' or 'not ruled out' to the diagnosis they qualify."""
    out: list[tuple[int, int]] = []
    for a, b in _items(sec, note):
        if out and QUALIFIER.search(note[a:b].strip()):
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def extract_diagnoses(note: str, cb: CodeBook, sections: list[Section] | None = None) -> list[Diagnosis]:
    sections = sections or split_sections(note)
    out: list[Diagnosis] = []
    for sec in (s for s in sections if s.kind == "impression"):
        for a, b in _merged_items(sec, note):
            raw = note[a:b]
            pieces = [(a, b)]
            # 'gastritis and constipation' -> two diagnoses, unless the Index has the pair
            # as one entry ('nausea and vomiting' is one combination code).
            if re.search(r"\band\b", raw, re.I):
                whole = cb.search(_expand_abbrev(CUE_WORDS.sub(" ", raw))[0])
                if not (whole and whole.covered >= len(_content(CUE_WORDS.sub(" ", raw))) - 0):
                    pieces = []
                    pos = a
                    for m in re.finditer(r"\s+and\s+", raw, re.I):
                        pieces.append((pos, a + m.start()))
                        pos = a + m.end()
                    pieces.append((pos, b))
            for pa, pb in pieces:
                text = note[pa:pb].strip()
                if not text:
                    continue
                clean = re.sub(r"\s+", " ", CUE_WORDS.sub(" ", text)).strip(" .-")
                if not clean:
                    continue
                expanded, abbrevs = _expand_abbrev(clean)
                d = Diagnosis(text=text, start=pa, end=pa + len(text), lookup_text=expanded)
                core_a, core_b = _core_span(note, d.start, d.end)
                d.context = analyse(note, core_a, core_b, sections, target_is_diagnosis=True)
                d.certainty = d.context.certainty
                d.code, d.code_trace = _code_item(expanded, cb)
                if d.code:
                    d.code_desc = cb.desc(d.code)
                    d.instructional_notes = cb.instructional_notes(d.code)
                    if not cb.billable(d.code):
                        d.code_trace.append(f"{d.code} is not a complete (billable) code")
                        d.code = None
                d.systems = code_systems(d.code)
                d.names = _names(clean, expanded, abbrevs, d, cb)
                out.append(d)
    return out


def _names(clean: str, expanded: str, abbrevs: list[str], d: Diagnosis, cb: CodeBook) -> list[str]:
    names = [clean, expanded] + abbrevs
    for abbr, full in ABBREVIATIONS.items():
        if normalise(full) == normalise(expanded) or normalise(full) in normalise(expanded):
            names.append(abbr.upper())
    if d.code:
        desc = re.split(r",| without | with | due to ", cb.desc(d.code))[0]
        names.append(desc)
        index_lines = [t for t in d.code_trace if t.startswith("Index: ")]
        if index_lines:
            head = index_lines[-1][len("Index: "):].split(" -> ")[0].split(",")[0].strip()
            if head.lower() not in GENERIC_HEADS:
                names.append(head)              # Index main term, e.g. 'Bronchitis'
    seen, out = set(), []
    for n in names:
        k = normalise(n)
        # a name must be specific enough to search for: drop one generic word like 'disease'
        if k and k not in seen and not (len(k.split()) == 1 and k in GENERIC_HEADS):
            seen.add(k)
            out.append(n)
    return out
