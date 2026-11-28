"""Find symptoms and signs in a note and give each one an exact quote and an ICD-10-CM code."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .codebook import CodeBook
from .context import Context, analyse, _bounds
from .lexicon import (BARE_PAIN, BY_ID, CONCEPTS, PAIN_PATTERNS, PAIN_SITES, Concept, site_key)
from .sections import Section, section_at, split_sections
from .textutil import WORD, normalise, stem

SYMPTOM_SECTIONS = {"complaint", "exam", "history", "family"}

_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
        "eight": 8, "nine": 9, "ten": 10, "few": 3, "several": 5}
_UNIT = {"hour": 1 / 24, "hr": 1 / 24, "day": 1, "week": 7, "wk": 7, "month": 30, "mo": 30, "year": 365, "yr": 365}
DURATION = re.compile(r"\b(?:for|since|x|×|past|last|over)\s+(?:the\s+)?(?:past\s+|last\s+)?"
                      r"(?P<n>\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|few|several)\s*"
                      r"(?P<u>hours?|hrs?|days?|weeks?|wks?|months?|mos?|years?|yrs?)\b", re.I)
CONDITION_TRIGGER = re.compile(
    r"\b(?:h/o|hx of|history of|known case of|k/c/o|family history of|f/h of|fh of|no h/o|no history of|"
    r"(?:mother|father|brother|sister|son|daughter|wife|husband|parents?|grand(?:mother|father))\s+"
    r"(?:has|had|have|is|was|with|suffers? from|suffered from|died of|diagnosed with))\s+"
    r"(?P<phrase>[a-z][a-z \-']{2,40}?)(?=\s*(?:[,.;]|$|\d|\bsince\b|\bfor\b|\bnot\b|\bon\b|\band\b|\bbut\b))", re.I)


@dataclass
class Mention:
    concept: str
    label: str
    text: str
    start: int
    end: int
    evidence: str
    ev_start: int
    section: str
    index_path: list[str]
    systems: set[str]
    synonyms: list[str]
    kind: str
    priority: int
    laterality: str | None = None
    duration_days: float | None = None
    context: Context = field(default_factory=Context)
    code: str | None = None
    additional_codes: list[str] = field(default_factory=list)
    code_trace: list[str] = field(default_factory=list)
    other_mentions: list[str] = field(default_factory=list)

    @property
    def present(self) -> bool:
        return self.context.status == "present"


def _laterality(text: str) -> str | None:
    t = text.lower()
    if re.search(r"\b(?:both|bilateral(?:ly)?)\b", t):
        return "bilateral"
    if re.search(r"\b(?:right|rt\.?)\b", t):
        return "right"
    if re.search(r"\b(?:left|lt\.?)\b", t):
        return "left"
    return None


def _duration(clause: str) -> float | None:
    m = DURATION.search(clause)
    if m:
        n = m.group("n").lower()
        n = _NUM.get(n, None) if not n.isdigit() else int(n)
        unit = re.sub(r"s$", "", m.group("u").lower())
        return n * _UNIT.get(unit, 1) if n is not None else None
    if re.search(r"\bsince (?:yesterday|last night|morning|today)\b|\bthis morning\b|\btoday\b", clause, re.I):
        return 1
    return None


def _candidates(note: str, sections: list[Section], cb: CodeBook) -> list[Mention]:
    cands: list[Mention] = []

    def add(concept_id, label, m_start, m_end, index_path, systems, synonyms, kind, priority, lat=None):
        sec = section_at(sections, m_start)
        if sec is None or sec.kind not in SYMPTOM_SECTIONS:
            return
        ev_lo, ev_hi = _bounds(note, m_start, m_end, sec, ".;\n,")
        evidence = note[ev_lo:ev_hi]
        lead = len(evidence) - len(evidence.lstrip())
        cands.append(Mention(concept_id, label, note[m_start:m_end], m_start, m_end, evidence.strip(),
                             ev_lo + lead, sec.kind, index_path, set(systems), list(synonyms), kind, priority,
                             laterality=lat))

    for c in CONCEPTS:
        for rx in c.compiled:
            for m in rx.finditer(note):
                add(c.id, c.label, m.start(), m.end(), c.index, c.systems, c.synonyms, c.kind, c.priority)

    for rx in PAIN_PATTERNS:
        for m in rx.finditer(note):
            key = site_key(m.group("site"))
            if key is None:
                continue
            path, systems, syn = PAIN_SITES[key]
            lat = None
            if "lat" in m.groupdict() and m.group("lat"):
                lat = _laterality(m.group("lat"))
            label = f"{key} pain" if key not in ("chest",) else "chest pain"
            add(f"pain_{key.replace(' ', '_')}", label, m.start(), m.end(), path, systems, syn, "symptom", 3, lat)

    for m in BARE_PAIN.finditer(note):
        add("pain_unspecified", "pain (site not stated)", m.start(), m.end(), ["Pain"], {"unknown"},
            [], "symptom", 1)

    for m in CONDITION_TRIGGER.finditer(note):
        phrase = m.group("phrase").strip()
        hit = cb.search(phrase)
        if hit and hit.code:
            p0 = m.start("phrase")
            add("condition:" + normalise(phrase).replace(" ", "_"), phrase, p0, p0 + len(phrase),
                hit.path, {"unknown"}, [phrase], "condition", 0)
    return cands


def _resolve_overlaps(cands: list[Mention]) -> list[Mention]:
    chosen: list[Mention] = []
    for c in sorted(cands, key=lambda c: (-c.priority, -(c.end - c.start), c.start)):
        if any(c.start < o.end and o.start < c.end for o in chosen):
            continue
        chosen.append(c)
    return sorted(chosen, key=lambda c: c.start)


def resolve_code(m: Mention, cb: CodeBook) -> None:
    """Index path -> code, completed to a billable code. Records every step."""
    path = list(m.index_path)
    if m.concept == "cough":
        days = m.duration_days
        chronic_word = re.search(r"\b(?:chronic|persistent)\b", m.text + " " + m.evidence, re.I)
        sub = None
        if chronic_word or (days is not None and days > 56):
            sub = "chronic"
        elif days is not None and days >= 21:
            sub = "subacute"
        elif days is not None:
            sub = "acute"
        if sub:
            path = ["Cough", sub]
            m.code_trace.append(f"duration {days:g} days -> '{sub}' (CHEST guideline: acute <3 wk, subacute 3-8 wk, "
                                f"chronic >8 wk)" if days is not None else f"documented as '{sub}'")
    if m.concept == "joint_swelling":
        site = re.search(r"\b(knee|ankle|elbow|wrist|hip|shoulder)s?\b", m.text, re.I)
        if site:
            path = path + [site.group(1).lower()]
    if path and path[0].startswith("Tabular:"):
        code, label = path[0].split(":", 1)[1], f"Tabular: {path[0].split(':', 1)[1].rstrip('-')} {cb.desc(path[0].split(':', 1)[1].rstrip('-'))}"
        m.code_trace.append(label)
    else:
        hit = cb.lookup(path)
        if hit is None or not hit.code:
            m.code_trace.append(f"Index path {', '.join(path)} not found")
            return
        m.code_trace.extend(hit.trail + [hit.label])
        code = hit.code
    words = {stem(w) for w in WORD.findall(normalise(m.text + " " + m.evidence))}
    lat_word = {"right": "right", "left": "left", "bilateral": "bilateral"}.get(m.laterality or "")
    if lat_word:
        words.add(lat_word)
    if not cb.billable(code.rstrip("-")):
        full, steps = cb.complete(code, words)
        m.code_trace.extend(steps)
        if full is None:
            return
        if m.laterality == "bilateral" and "bilateral" not in cb.desc(full).lower():
            right, _ = cb.complete(code, words - {"bilateral"} | {"right"})
            left, _ = cb.complete(code, words - {"bilateral"} | {"left"})
            if right and left and right != left:
                full = right
                m.additional_codes = [left]
                m.code_trace.append(f"no bilateral code: report right ({right}) and left ({left})")
        code = full
    m.code = code


def extract(note: str, cb: CodeBook, sections: list[Section] | None = None) -> list[Mention]:
    sections = sections or split_sections(note)
    mentions = _resolve_overlaps(_candidates(note, sections, cb))
    for m in mentions:
        m.context = analyse(note, m.start, m.end, sections)
        if m.laterality is None:
            sided = m.concept.startswith("pain_") or m.concept == "joint_swelling"
            m.laterality = _laterality(note[m.ev_start:m.ev_start + len(m.evidence)]) if sided else None
        m.duration_days = _duration(m.evidence)
        resolve_code(m, cb)
    # one entry per symptom: merge repeats, preferring a mention that is present today
    merged: dict[tuple, Mention] = {}
    for m in mentions:
        key = (m.concept, m.laterality)
        if key not in merged:
            merged[key] = m
        else:
            keep = merged[key]
            if not keep.present and m.present:
                m.other_mentions.append(keep.evidence)
                merged[key] = m
            else:
                keep.other_mentions.append(m.evidence)
    return sorted(merged.values(), key=lambda m: m.start)
