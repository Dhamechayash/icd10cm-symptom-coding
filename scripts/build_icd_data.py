"""Build the compact ICD-10-CM FY2026 lookup files used at runtime.

Source: CDC/NCHS ICD-10-CM FY2026 release (effective 1 Oct 2025 - 30 Sep 2026)
  https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2026/
    icd10cm-Code Descriptions-2026.zip   -> icd10cm-order-2026.txt
    icd10cm-table and index-2026.zip     -> icd10cm-tabular-2026.xml, icd10cm-index-2026.xml

Outputs (committed, so the pipeline runs offline):
  data/icd10cm_2026/codes.tsv.gz          code, billable flag (1 = complete/reportable), description
  data/icd10cm_2026/tabular_notes.json.gz instructional notes per Tabular code (Excludes1/2, includes, ...)
  data/icd10cm_2026/index.json.gz         Alphabetic Index flattened to paths -> code / see

Usage:
  python scripts/build_icd_data.py                # downloads into a temp dir
  python scripts/build_icd_data.py --raw DIR      # DIR already holds the unzipped files
"""
from __future__ import annotations

import argparse
import gzip
import json
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

BASE = "https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2026/"
ZIPS = ["icd10cm-Code Descriptions-2026.zip", "icd10cm-table and index-2026.zip"]
OUT = Path(__file__).resolve().parent.parent / "data" / "icd10cm_2026"
NOTE_TAGS = ["includes", "inclusionTerm", "excludes1", "excludes2", "codeFirst",
             "useAdditionalCode", "codeAlso", "notes"]


def download(raw: Path) -> None:
    for name in ZIPS:
        dest = raw / name
        if not dest.exists():
            print("downloading", name)
            urllib.request.urlretrieve(BASE + urllib.parse.quote(name), dest)
        with zipfile.ZipFile(dest) as z:
            z.extractall(raw)


def find(raw: Path, name: str) -> Path:
    hits = list(raw.rglob(name))
    if not hits:
        raise SystemExit(f"{name} not found under {raw}")
    return hits[0]


def dotted(code: str) -> str:
    return code if len(code) <= 3 else code[:3] + "." + code[3:]


def build_codes(raw: Path) -> None:
    rows = []
    for line in find(raw, "icd10cm-order-2026.txt").read_text(encoding="latin-1").splitlines():
        code, billable, desc = line[6:13].strip(), line[14:15], line[77:].strip()
        rows.append(f"{dotted(code)}\t{billable}\t{desc}")
    with gzip.open(OUT / "codes.tsv.gz", "wt", encoding="utf-8") as f:
        f.write("\n".join(rows) + "\n")
    print("codes:", len(rows))


def build_tabular(raw: Path) -> None:
    root = ET.parse(find(raw, "icd10cm-tabular-2026.xml")).getroot()
    notes: dict[str, dict[str, list[str]]] = {}
    for diag in root.iter("diag"):
        code = diag.findtext("name")
        entry = {}
        for tag in NOTE_TAGS:
            items = [n.text.strip() for el in diag.findall(tag) for n in el.findall("note") if n.text]
            if items:
                entry[tag] = items
        if entry:
            notes[code] = entry
    with gzip.open(OUT / "tabular_notes.json.gz", "wt", encoding="utf-8") as f:
        json.dump(notes, f, separators=(",", ":"), sort_keys=True)
    print("tabular codes with notes:", len(notes))


def _title(term: ET.Element) -> tuple[str, str]:
    t = term.find("title")
    if t is None:
        return "", ""
    main = (t.text or "").strip()
    nemod = " ".join("".join(n.itertext()) for n in t.findall("nemod"))
    return main, nemod.strip()


def build_index(raw: Path) -> None:
    root = ET.parse(find(raw, "icd10cm-index-2026.xml")).getroot()
    entries = []

    def walk(term: ET.Element, path: list[str], nemods: list[str]) -> None:
        title, nemod = _title(term)
        path, nemods = path + [title], nemods + [nemod]
        rec = {"path": path, "nemod": nemods}
        if term.findtext("code"):
            rec["code"] = term.findtext("code").strip()
        if term.find("see") is not None:
            rec["see"] = "".join(term.find("see").itertext()).strip()
        if term.find("seeAlso") is not None:
            rec["seeAlso"] = "".join(term.find("seeAlso").itertext()).strip()
        if len(rec) > 2:
            entries.append(rec)
        for child in term.findall("term"):
            walk(child, path, nemods)

    for letter in root.findall("letter"):
        for main in letter.findall("mainTerm"):
            walk(main, [], [])
    with gzip.open(OUT / "index.json.gz", "wt", encoding="utf-8") as f:
        json.dump(entries, f, separators=(",", ":"))
    print("index entries:", len(entries))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, help="directory with the unzipped CDC files")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.raw:
        raw = args.raw
    else:
        raw = Path(tempfile.mkdtemp(prefix="icd10cm2026_"))
        download(raw)
    build_codes(raw)
    build_tabular(raw)
    build_index(raw)


if __name__ == "__main__":
    main()
