"""Many notes in one file, with optional expected answers that are checked.

Accepted input files
  .jsonl  one JSON object per line
  .json   a list of such objects
  .csv    columns: id, note, and optionally expected, codes_to_report
  .txt    one note; or several notes separated by a line containing only '---'

Object fields
  id                optional, defaults to case_1, case_2 ...
  note              the note text (alias: text)
  expected          optional {symptom: "outcome" | "outcome CODE"}; symptom is matched as a
                    case-insensitive substring of the decision's symptom text, e.g.
                    {"fever": "not_a_symptom_today", "chest pain": "coded R07.9", "cough": "not_coded J20.9"}
                    For not_coded the code is the explaining diagnosis.
  codes_to_report   optional list, compared as a set with the output's codes_to_report

In CSV, `expected` uses 'symptom=outcome CODE; symptom=outcome' and `codes_to_report`
uses 'J18.9; R55'.
"""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

OUTCOMES = {"coded", "not_coded", "query", "not_a_symptom_today"}


@dataclass
class Case:
    id: str
    note: str
    expected: dict[str, str] = field(default_factory=dict)
    codes: list[str] | None = None


def _split_list(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[;,|]", s or "") if x.strip()]


def _case(obj: dict, n: int) -> Case:
    note = obj.get("note") or obj.get("text") or ""
    if not note.strip():
        raise ValueError(f"case {n}: no 'note' text")
    exp = obj.get("expected") or {}
    if isinstance(exp, str):                         # CSV form
        exp = dict(part.split("=", 1) for part in exp.split(";") if "=" in part)
    exp = {k.strip(): v.strip() for k, v in exp.items()}
    for k, v in exp.items():
        if v.split()[0] not in OUTCOMES:
            raise ValueError(f"case {n}: expected outcome for {k!r} must be one of {sorted(OUTCOMES)}, got {v!r}")
    codes = obj.get("codes_to_report")
    if isinstance(codes, str):                      # empty CSV cell = no expectation
        codes = _split_list(codes) or None
    return Case(str(obj.get("id") or f"case_{n}"), note.strip(), exp, codes)


def load_cases(path: Path) -> list[Case]:
    return parse_cases(path.read_text(encoding="utf-8"), path.suffix, path.stem)


def parse_cases(text: str, suffix: str, name: str = "note") -> list[Case]:
    """Parse cases from file content; `suffix` picks the format ('.jsonl', '.json', '.csv', '.txt')."""
    suffix = suffix.lower()
    text = text.lstrip("﻿")                     # Excel adds a BOM to CSV exports
    if suffix == ".jsonl":
        objs = [json.loads(line) for line in text.splitlines() if line.strip() and not line.lstrip().startswith("//")]
    elif suffix == ".json":
        data = json.loads(text)
        objs = data if isinstance(data, list) else [data]
    elif suffix == ".csv":
        objs = list(csv.DictReader(text.splitlines()))
    else:                                            # .txt (or anything else): '---' separated notes
        parts = [p.strip() for p in re.split(r"(?m)^\s*-{3,}\s*$", text) if p.strip()]
        if not parts:
            raise ValueError("the file is empty")
        if len(parts) == 1:
            return [Case(name, parts[0])]
        objs = [{"note": p} for p in parts]
    return [_case(o, i) for i, o in enumerate(objs, 1)]


def check(case: Case, result: dict) -> list[str]:
    """Mismatches between expected answers and the result (empty list = pass)."""
    problems = []
    for sym, want in case.expected.items():
        hits = [d for d in result["decisions"] if sym.lower() in d["symptom"].lower()]
        if not hits:
            found = ", ".join(d["symptom"] for d in result["decisions"]) or "none"
            problems.append(f"{sym!r}: expected {want}, but the symptom was not found (found: {found})")
            continue
        d = hits[0]
        parts = want.split()
        got_code = d.get("code") or d.get("explained_by") or ""
        got = f"{d['outcome']} {got_code}".strip()
        if d["outcome"] != parts[0] or (len(parts) > 1 and parts[1] != got_code):
            problems.append(f"{sym!r}: expected {want}, got {got} [{d['guideline']}] - {d['reason']}")
    if case.codes is not None and set(case.codes) != set(result["codes_to_report"]):
        problems.append(f"codes_to_report: expected {sorted(case.codes)}, got {sorted(result['codes_to_report'])}")
    return problems


SUMMARY_FIELDS = ["case_id", "symptom", "status", "outcome", "code", "explained_by", "guideline", "reason",
                  "question", "evidence", "source_quote", "codes_to_report", "diagnoses"]


def summary_rows(result: dict) -> list[dict]:
    """One row per decision, for review in a spreadsheet."""
    dx = "; ".join(f"{d['text']} = {d['code']} ({d['certainty']})" for d in result["diagnoses"])
    status = {s["text"]: s["status"] for s in result["symptoms"]}
    rows = []
    for d in result["decisions"] or [{}]:
        ev = (d.get("association_evidence") or [{}])[0]
        rows.append({
            "case_id": result["note_id"], "symptom": d.get("symptom", "(no symptoms found)"),
            "status": status.get(d.get("symptom"), ""), "outcome": d.get("outcome", ""),
            "code": " + ".join([d["code"]] + d.get("additional_codes", [])) if d.get("code") else "",
            "explained_by": d.get("explained_by", ""), "guideline": d.get("guideline", ""),
            "reason": d.get("reason", ""), "question": d.get("question", ""), "evidence": d.get("evidence", ""),
            "source_quote": ev.get("quote", ""), "codes_to_report": "; ".join(result["codes_to_report"]),
            "diagnoses": dx,
        })
    return rows
