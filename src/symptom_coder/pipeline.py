"""Note text -> JSON object with diagnoses, symptoms and decisions."""
from __future__ import annotations

import hashlib

from . import __version__
from .associate import Associator
from .codebook import RELEASE, CodeBook, get_codebook
from .diagnoses import extract_diagnoses
from .extract import extract
from .guidelines import EDITION, GUIDELINES
from .rules import DecisionEngine
from .sections import split_sections


class Pipeline:
    def __init__(self, online: bool = True, llm=None, cb: CodeBook | None = None):
        self.cb = cb or get_codebook()
        self.llm = llm
        self.assoc = Associator(self.cb, online=online, llm=llm)
        self.engine = DecisionEngine(self.cb, self.assoc)

    def run(self, note: str, note_id: str = "note") -> dict:
        sections = split_sections(note)
        dxs = extract_diagnoses(note, self.cb, sections)
        mentions = extract(note, self.cb, sections)
        decisions = self.engine.decide(mentions, dxs)

        diagnoses = []
        for d in dxs:
            entry = {"text": d.text, "code": d.code, "description": d.code_desc or None, "certainty": d.certainty,
                     "reportable": d.reportable, "evidence": note[d.start:d.end], "span": [d.start, d.end]}
            if d.context.cues:
                entry["certainty_cue"] = d.context.cues[0]
            if d.certainty == "uncertain":
                entry["not_reported_because"] = "IV.H: uncertain diagnoses are not coded for outpatient visits."
            if d.certainty == "ruled_out":
                entry["not_reported_because"] = "The note rules this diagnosis out."
            entry["code_source"] = d.code_trace
            if d.instructional_notes:
                entry["instructional_notes"] = d.instructional_notes
            diagnoses.append(entry)

        symptoms = []
        for m in mentions:
            s = {"text": m.text, "evidence": m.evidence, "span": [m.start, m.end], "section": m.section,
                 "type": m.kind, "status": m.context.status}
            if m.context.cues:
                s["status_cue"] = m.context.cues[0]
            if m.duration_days is not None:
                s["duration_days"] = m.duration_days
            if m.laterality:
                s["laterality"] = m.laterality
            s["symptom_code"] = m.code
            s["code_source"] = m.code_trace
            if m.other_mentions:
                s["also_mentioned"] = m.other_mentions
            symptoms.append(s)

        reported = [d.code for d in dxs if d.reportable]
        reported += [c for dec in decisions if dec["outcome"] == "coded"
                     for c in [dec["code"]] + dec.get("additional_codes", []) if c not in reported]
        cited = sorted({dec["guideline"] for dec in decisions} | {g for dec in decisions for g in dec["also_cites"]})
        return {
            "note_id": note_id,
            "diagnoses": diagnoses,
            "symptoms": symptoms,
            "decisions": decisions,
            "codes_to_report": reported,
            "meta": {
                "icd10cm_release": RELEASE,
                "guidelines_edition": EDITION,
                "guidelines_cited": {g: GUIDELINES[g] for g in cited if g in GUIDELINES},
                "pipeline_version": __version__,
                "input_sha256": hashlib.sha256(note.encode()).hexdigest(),
                "llm": self.llm.describe() if self.llm else "not used",
            },
        }
