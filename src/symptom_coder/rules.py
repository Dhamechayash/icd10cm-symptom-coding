"""Decide, for each symptom, whether it gets its own ICD-10-CM code.

Order of the tests (first that applies wins):
  1. not present today (denied / history / family / resolved)  -> not_a_symptom_today  IV.J
  2. not enough written to code it ('pain', no site)            -> query                I.B.18
  3. the impression *is* the symptom                            -> coded                I.B.4
  4. no established diagnosis
       a. only uncertain diagnoses ('? angina')                 -> coded                IV.H
       b. impression could not be coded                         -> query                I.B.18
       c. no impression at all                                  -> coded                I.B.4 / IV.D
  5. a source ties it to an established diagnosis
       a. Excludes1 between the two codes                       -> not_coded            I.A.12.a
       b. otherwise                                             -> not_coded            I.B.5 (I.C.18.b)
  6. no source ties it to any established diagnosis
       a. same body system, or a general symptom                -> query                I.B.6 / I.B.18
       b. other body system                                     -> coded                I.B.6 (I.C.18.a)
  7. two coded symptoms whose codes have an Excludes1 note      -> drop one             I.A.12.a
"""
from __future__ import annotations

import re

from .associate import Associator, Evidence
from .codebook import CodeBook
from .diagnoses import Diagnosis
from .extract import Mention

SYSTEM_NAMES = {"resp": "respiratory", "cardio": "circulatory", "gi": "digestive", "gu": "genitourinary",
                "msk": "musculoskeletal", "neuro": "nervous system", "ent": "ear/nose/throat", "skin": "skin",
                "eye": "eye", "endo": "endocrine", "heme": "blood/lymphatic", "psych": "mental health",
                "dental": "dental", "general": "general (whole-body)", "injury": "injury", "unknown": "unknown"}
INJURY = re.compile(r"\b(?:after|following) (?:a |the )?(?:fall|injury|trauma|accident|twist\w*)|\bfell\b|\binjur\w*",
                    re.I)


def _sys(systems: set[str]) -> str:
    return "/".join(sorted(SYSTEM_NAMES.get(s, s) for s in systems)) or "unknown"


def _dx_list(dxs: list[Diagnosis]) -> str:
    return " and ".join(f"{d.text} ({d.code})" for d in dxs)


def _short(ev: Evidence) -> str:
    return ev.source.split(", retrieved")[0]


class DecisionEngine:
    def __init__(self, cb: CodeBook, assoc: Associator):
        self.cb = cb
        self.assoc = assoc

    # ------------------------------------------------------------------ helpers
    def _base(self, m: Mention) -> dict:
        return {"symptom": m.text, "evidence": m.evidence}

    def _coded(self, m: Mention, guideline: str, also: list[str], reason: str) -> dict:
        d = self._base(m) | {"outcome": "coded", "code": m.code}
        if m.additional_codes:
            d["additional_codes"] = m.additional_codes
        d |= {"code_description": self.cb.desc(m.code), "guideline": guideline, "also_cites": also, "reason": reason}
        notes = self.cb.instructional_notes(m.code)
        if notes:
            d["instructional_notes"] = notes
        if INJURY.search(m.evidence):
            d["coder_note"] = ("The note links this symptom to an injury; if the provider documents a specific injury "
                               "(Chapter 19), that injury code replaces the symptom code.")
        return d

    def _query(self, m: Mention, guideline: str, also: list[str], question: str, reason: str) -> dict:
        return self._base(m) | {"outcome": "query", "question": question, "guideline": guideline,
                                "also_cites": also, "reason": reason}

    # --------------------------------------------------------------------- main
    def decide(self, mentions: list[Mention], dxs: list[Diagnosis]) -> list[dict]:
        out = [self._one(m, dxs) for m in mentions]
        self._symptom_pairs(out, mentions)
        return out

    def _one(self, m: Mention, dxs: list[Diagnosis]) -> dict:
        established = [d for d in dxs if d.certainty == "established" and d.code]
        uncertain = [d for d in dxs if d.certainty == "uncertain"]
        uncoded = [d for d in dxs if d.certainty == "established" and not d.code]

        # 1. not the patient's problem today
        if not m.present:
            q = f'"{m.evidence}"'
            reason = {
                "denied": f"The note denies it ({q}), so it is not a condition present at this visit.",
                "history": f"It is past history ({q}), not a current problem, and conditions that no longer exist "
                           f"are not coded.",
                "family": f"It belongs to a family member ({q}), not to the patient.",
                "resolved": f"It has resolved ({q}) and is not present at this visit.",
            }[m.context.status]
            return self._base(m) | {"outcome": "not_a_symptom_today", "status": m.context.status,
                                    "guideline": "IV.J", "also_cites": [], "reason": reason}

        # 2. not enough written
        if m.concept == "pain_unspecified" or not m.code:
            about = f" and whether it is caused by {_dx_list(established)}" if established else ""
            what = "the site (and side) of the pain" if m.concept == "pain_unspecified" else "this symptom more specifically"
            return self._query(
                m, "I.B.18", ["I.B.5", "I.B.6"],
                f"Please document {what}{about}.",
                f"'{m.text}' is written without enough detail to choose a code or to tell whether a stated diagnosis "
                f"explains it, and a guessed code is worse than a query.")

        # 3. the symptom is the stated diagnosis itself (impression 'Chest pain', or 'hard stools' ->
        #    'Constipation'): its code is already reported as the diagnosis, so nothing is added.
        for d in established:
            if d.code == m.code:
                return self._base(m) | {
                    "outcome": "not_coded", "explained_by": d.code, "explained_by_text": d.text,
                    "guideline": "I.B.5", "also_cites": ["I.B.4"],
                    "reason": f"The symptom codes to the stated diagnosis itself ('{d.text}', {d.code}), which is "
                              f"already reported, so no separate code is added."}

        # 4. no established diagnosis
        if not established:
            if uncoded:
                d = uncoded[0]
                return self._query(m, "I.B.18", ["I.B.4"],
                                   f"Please clarify the diagnosis '{d.text}' so it can be coded, and whether it explains "
                                   f"the {m.text}.",
                                   f"The impression '{d.text}' could not be matched to a complete ICD-10-CM code, so it "
                                   f"cannot be decided whether it explains the {m.text}.")
            if uncertain:
                d = uncertain[0]
                res = self._coded(m, "IV.H", ["I.B.4", "I.C.18.a"],
                                  f"The diagnosis is written as uncertain ('{d.text}'), so for an outpatient visit it is "
                                  f"not coded and the {m.text} is coded instead.")
                ev = self.assoc.evidence(m, d) if d.code else []
                if ev:
                    res["note"] = f"Had {d.text} been confirmed, this symptom would be part of it: {ev[0].quote}"
                    res["association_evidence"] = [e.as_json() for e in ev[:2]]
                return res
            return self._coded(m, "I.B.4", ["IV.D", "I.C.18.a"],
                               "No diagnosis is documented for this visit, so the symptom itself is coded.")

        # 5. a source ties the symptom to a stated diagnosis
        found: list[tuple[Diagnosis, list[Evidence]]] = []
        disagreement = False
        for d in established:
            ev = self.assoc.evidence(m, d)
            disagreement |= any(e.kind == "llm_disagreement" for e in ev)
            ev = [e for e in ev if e.strength > 0]
            if ev:
                found.append((d, ev))
        if found:
            order = {id(d): i for i, d in enumerate(dxs)}
            best_d, best_ev = max(found, key=lambda f: (f[1][0].strength, len(f[1]), -order[id(f[0])]))
            e = best_ev[0]
            if e.kind == "codebook_excludes1":
                guideline, also = "I.A.12.a", ["I.B.5", "I.C.18.b"]
                reason = (f"The code book forbids reporting {m.code} with {best_d.code} ({e.quote}): the {m.text} is "
                          f"part of {best_d.text}.")
            elif e.kind == "codebook_inclusion":
                guideline, also = "I.B.5", ["I.C.18.b"]
                reason = f"{best_d.code} itself covers it ({e.quote}), so the {m.text} is part of {best_d.text}."
            elif e.kind == "reference_diagnosis":
                guideline, also = "I.B.5", ["I.C.18.b"]
                where = ("describes it as an examination finding" if "Exams" in e.source
                         else "lists it among the symptoms")
                reason = (f"{m.text[0].upper() + m.text[1:]} is routinely part of {best_d.text}: "
                          f"{_short(e).split(': ', 1)[-1]} {where}.")
            elif e.kind == "reference_symptom":
                guideline, also = "I.B.5", ["I.C.18.b"]
                reason = (f"{_short(e).split(': ', 1)[-1]} names {best_d.text} as a cause of {m.label}, so the "
                          f"{m.text} is explained by the diagnosis.")
            else:
                guideline, also = "I.B.5", ["I.C.18.b"]
                reason = f"A language model judged the {m.text} routinely part of {best_d.text} (answer stored)."
            res = self._base(m) | {"outcome": "not_coded", "explained_by": best_d.code,
                                   "explained_by_text": best_d.text, "guideline": guideline, "also_cites": also,
                                   "reason": reason, "association_evidence": [x.as_json() for x in best_ev[:3]]}
            others = [d for d, _ in found if d is not best_d]
            if others:
                why = ("its source is stronger (code book or the disease's own symptom list)"
                       if e.strength > max(ev[0].strength for d, ev in found if d is not best_d)
                       else "it is listed first in the impression")
                res["other_explaining_diagnoses"] = [d.code for d in others]
                res["why_this_diagnosis"] = (
                    f"{_dx_list(others)} could also explain the {m.text}; one explaining diagnosis is enough to leave "
                    f"the symptom uncoded, and {best_d.code} was named because {why}.")
            return res

        searched = self._searched(m, established)
        if disagreement:
            return self._query(m, "I.B.5", ["I.B.6"],
                               f"Is the {m.text} part of {_dx_list(established)}, or a separate problem?",
                               "No reference settled the link and repeated language-model answers disagreed, so the "
                               "provider is asked.") | {"sources_searched": searched}

        # 6. nothing ties it to a stated diagnosis
        dx_sys = set().union(*(d.systems for d in established))
        overlap = m.systems & dx_sys
        if overlap or m.systems & {"general", "unknown"}:
            why = (f"it is in the same body system ({_sys(overlap)})" if overlap
                   else "it is a whole-body symptom that many conditions cause")
            return self._query(
                m, "I.B.6", ["I.B.5", "I.B.18"],
                f"Is the {m.text} due to {_dx_list(established)}, or a separate problem? If separate, please document "
                f"its cause or diagnosis.",
                f"No consulted source lists it as part of {_dx_list(established)}, but {why}, so whether it is integral "
                f"(I.B.5) or separate (I.B.6) cannot be settled from the note.") | {"sources_searched": searched}
        return self._coded(
            m, "I.B.6", ["I.C.18.a"],
            f"{m.text[0].upper() + m.text[1:]} ({_sys(m.systems)}) is not routinely part of {_dx_list(established)} "
            f"({_sys(dx_sys)}); no consulted source links them, so it is coded separately.") | {"sources_searched": searched}

    def _searched(self, m: Mention, dxs: list[Diagnosis]) -> list[str]:
        out = ["ICD-10-CM FY2026 Tabular List (Excludes1 notes and inclusion terms)"]
        for code in [d.code for d in dxs] + [m.code]:
            status = self.assoc.consulted.get(code)
            if status:
                out.append(f"MedlinePlus documents for {code} ({status})")
        return out

    # ------------------------------------------------- 7. symptom vs symptom
    def _symptom_pairs(self, decisions: list[dict], mentions: list[Mention]) -> None:
        coded = [(dec, m) for dec, m in zip(decisions, mentions) if dec["outcome"] == "coded"]
        for i, (da, ma) in enumerate(coded):
            for db, mb in coded[i + 1:]:
                if da["outcome"] != "coded" or db["outcome"] != "coded":
                    continue
                notes_ab = [n for n in self.cb.excludes1(ma.code, mb.code)]
                if not notes_ab:
                    continue
                # keep the code that the Excludes1 note says the combination belongs to
                # ('R68.83 Excludes1: chills with fever (R50.9)' -> keep R50.9, drop R68.83)
                drop, keep = (da, db)
                for n in notes_ab:
                    owner = n.split()[0]
                    if " with " in n and ma.code.startswith(owner.rstrip(".")):
                        drop, keep = da, db
                        break
                    if " with " in n and mb.code.startswith(owner.rstrip(".")):
                        drop, keep = db, da
                        break
                code_dropped = drop["code"]
                drop.update({"outcome": "not_coded", "explained_by": keep["code"],
                             "explained_by_text": keep["symptom"], "guideline": "I.A.12.a", "also_cites": ["I.B.5"],
                             "reason": f"Excludes1 forbids {code_dropped} with {keep['code']} ({notes_ab[0]}), so only "
                                       f"{keep['code']} is reported."})
                for k in ("code", "additional_codes", "code_description", "instructional_notes", "coder_note",
                          "note", "association_evidence", "sources_searched"):
                    drop.pop(k, None)
