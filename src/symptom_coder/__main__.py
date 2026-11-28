"""Command line: python -m symptom_coder [notes...] (see run.py for the one-command entry point)."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

from .batch import SUMMARY_FIELDS, Case, check, load_cases, summary_rows
from .pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Link symptoms to diagnoses and decide ICD-10-CM symptom coding.")
    ap.add_argument("notes", nargs="*", type=Path,
                    help="note files or folders; a .jsonl/.json/.csv file (or a .txt with '---' between "
                         "notes) holds many notes, optionally with expected answers; default: data/notes/")
    ap.add_argument("--out", type=Path, default=ROOT / "output", help="output folder (default: output/)")
    ap.add_argument("--offline", action="store_true",
                    help="never fetch MedlinePlus pages; use only the committed cache")
    ap.add_argument("--llm", action="store_true",
                    help="use Claude as a last-resort source (needs the anthropic package and credentials)")
    ap.add_argument("--llm-recheck", action="store_true",
                    help="ask the model again even if an answer is stored; disagreements become queries")
    ap.add_argument("--stdout", action="store_true", help="print JSON instead of writing files")
    ap.add_argument("-i", "--interactive", action="store_true",
                    help="type or paste notes in the terminal and see the decisions immediately")
    ap.add_argument("--ui", action="store_true", help="open a local web page to upload files and see results")
    ap.add_argument("--port", type=int, default=8765, help="port for --ui (default 8765)")
    args = ap.parse_args(argv)

    if args.ui:
        from .web import serve
        return serve(args.port)
    if args.interactive:
        return interactive(args)

    paths: list[Path] = []
    for p in args.notes or [ROOT / "data" / "notes"]:
        paths += sorted(p.glob("*.txt")) if p.is_dir() else [p]
    if not paths:
        print("no notes found", file=sys.stderr)
        return 1
    cases: list[Case] = []
    for p in paths:
        try:
            cases += load_cases(p)
        except (ValueError, json.JSONDecodeError, OSError) as exc:
            print(f"{p}: cannot read cases: {exc}", file=sys.stderr)
            return 1
    seen: dict[str, int] = {}
    for c in cases:                                   # unique file names for repeated ids
        seen[c.id] = seen.get(c.id, 0) + 1
        if seen[c.id] > 1:
            c.id = f"{c.id}_{seen[c.id]}"

    llm = None
    if args.llm or args.llm_recheck:
        from .llm import LLMJudge
        llm = LLMJudge(recheck=args.llm_recheck)

    pipe = Pipeline(online=not args.offline, llm=llm)
    results, rows, failures, checked = [], [], [], 0
    for c in cases:
        res = pipe.run(c.note, c.id)
        results.append(res)
        rows += summary_rows(res)
        if not args.stdout:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / f"{_safe(c.id)}.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
        summary = ", ".join(f"{d['symptom']} -> {d['outcome']}" + (f" {d['code']}" if d.get("code") else "")
                            for d in res["decisions"])
        mark = ""
        if c.expected or c.codes is not None:
            checked += 1
            problems = check(c, res)
            mark = "PASS  " if not problems else "FAIL  "
            if problems:
                failures.append((c, problems))
        print(f"{mark}{c.id}: report {res['codes_to_report']} | {summary}", file=sys.stderr)

    if args.stdout:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2, ensure_ascii=False))
    else:
        (args.out / "all_notes.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
        with open(args.out / "summary.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
            w.writeheader()
            w.writerows(rows)
        print(f"wrote {len(results)} notes to {args.out}/ (one JSON per note, all_notes.json, summary.csv)",
              file=sys.stderr)
    if checked:
        print(f"\nCHECKED {checked} cases with expected answers: {checked - len(failures)} passed, "
              f"{len(failures)} failed", file=sys.stderr)
        for c, problems in failures:
            print(f"  {c.id}: {c.note[:90]}{'...' if len(c.note) > 90 else ''}", file=sys.stderr)
            for pr in problems:
                print(f"     - {pr}", file=sys.stderr)
        return 1 if failures else 0
    return 0


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name)[:80] or "case"


def show(res: dict) -> None:
    """Readable summary of one result."""
    print("\nDIAGNOSES")
    if not res["diagnoses"]:
        print("  (none in the note)")
    for d in res["diagnoses"]:
        rep = "reported" if d["reportable"] else "NOT reported"
        print(f"  {d['text']!r} -> {d['code']} {d['description'] or ''} [{d['certainty']}, {rep}]")
    print("\nDECISIONS")
    if not res["decisions"]:
        print("  (no symptoms found)")
    for d in res["decisions"]:
        what = d.get("code") or d.get("explained_by") or ""
        if d.get("additional_codes"):
            what += " + " + ", ".join(d["additional_codes"])
        print(f"  • {d['symptom']}  ->  {d['outcome'].upper()} {what}   [{d['guideline']}]")
        print(f"      quote : \"{d['evidence']}\"")
        print(f"      reason: {d['reason']}")
        if d.get("question"):
            print(f"      query : {d['question']}")
        ev = (d.get("association_evidence") or [None])[0]
        if ev:
            print(f"      source: {ev['source']}")
            print(f"              \"{ev['quote']}\"")
    print(f"\nCODES TO REPORT: {', '.join(res['codes_to_report']) or '(none)'}\n")


def interactive(args) -> int:
    llm = None
    if args.llm or args.llm_recheck:
        from .llm import LLMJudge
        llm = LLMJudge(recheck=args.llm_recheck)
    pipe = Pipeline(online=not args.offline, llm=llm)
    print("Interactive mode. Paste or type a note, then press Enter on an empty line.\n"
          "Commands: 'json' = full JSON of the last note, 'q' = quit.\n"
          "Example: Complaint: fever and cough for 3 days. No vomiting. Impression: Acute bronchitis.\n")
    last, n = None, 0
    while True:
        lines = []
        try:
            while True:
                line = input("note> " if not lines else "...   ")
                if not lines and line.strip().lower() in ("q", "quit", "exit"):
                    return 0
                if not lines and line.strip().lower() == "json":
                    print(json.dumps(last, indent=2, ensure_ascii=False) if last else "(no note yet)")
                    break
                if not line.strip():
                    break
                lines.append(line)
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if lines:
            n += 1
            last = pipe.run("\n".join(lines).strip(), f"interactive_{n}")
            show(last)


if __name__ == "__main__":
    raise SystemExit(main())
