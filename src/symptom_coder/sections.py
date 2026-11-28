"""Split a note into its parts (complaint, history, examination, impression, plan).

Headers may appear on one line ("Complaint: ... Examination: ... Impression: ...") or on
separate lines. Offsets into the original text are preserved.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

HEADERS = {
    "complaint": r"chief complaints?|presenting complaints?|complaints?|c/c|cc|presenting with|hpi|"
                 r"history of present(?:ing)? illness|subjective|symptoms",
    "family": r"family history|f/h|fh",
    "history": r"past (?:medical )?history|pmh|past h/o|social history|medical history|"
               r"history|allergies|medications?|drug history",
    "exam": r"on examination|examination|exam|o/e|findings|vitals?|objective|signs",
    "impression": r"impressions?|provisional diagnosis|final diagnosis|diagnosis|diagnoses|assessment|a/p|dx|"
                  r"clinical impression|working diagnosis",
    "plan": r"plan|advice|advised|rx|treatment|investigations?|management|follow[- ]?up|tests?",
}
_ALT = "|".join(f"(?P<{k}>{v})" for k, v in HEADERS.items())
HEADER_RE = re.compile(rf"(?:^|(?<=[\n.;]))\s*(?:{_ALT})\s*[:\-]\s*", re.I)


@dataclass
class Section:
    kind: str
    label: str
    start: int   # offset of the section body in the note
    end: int
    text: str


def split_sections(note: str) -> list[Section]:
    matches = list(HEADER_RE.finditer(note))
    sections: list[Section] = []
    if not matches or note[: matches[0].start()].strip():
        end = matches[0].start() if matches else len(note)
        sections.append(Section("complaint", "", 0, end, note[:end]))
    for i, m in enumerate(matches):
        kind = next(k for k, v in m.groupdict().items() if v)
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(note)
        label = m.group(0).strip().rstrip(":-").strip()
        sections.append(Section(kind, label, m.end(), body_end, note[m.end():body_end]))
    return sections


def section_at(sections: list[Section], offset: int) -> Section | None:
    for s in sections:
        if s.start <= offset < s.end:
            return s
    return None
