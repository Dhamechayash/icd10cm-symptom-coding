"""Clinical reference texts from the U.S. National Library of Medicine (MedlinePlus).

For an ICD-10-CM code we ask MedlinePlus Connect (NLM's public service that maps ICD-10-CM
codes to patient-education pages), keep the health-topic summary, then follow that topic
page's links to MedlinePlus Medical Encyclopedia (A.D.A.M.) articles and keep their
"Symptoms", "Exams and Tests" and "Causes" sections.

Everything fetched is cached under data/sources/medlineplus/ with URL and retrieval date, so
a run is repeatable and works offline. The cache is committed with the repository.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .textutil import content_words, sentences

CACHE = Path(__file__).resolve().parents[2] / "data" / "sources" / "medlineplus"
CONNECT = ("https://connect.medlineplus.gov/service?mainSearchCriteria.v.cs=2.16.840.1.113883.6.90"
           "&mainSearchCriteria.v.c={code}&knowledgeResponseType=application/json"
           "&informationRecipient.languageCode.c=en")
UA = "clinical-symptom-coding/1.0 (research prototype; contact via repository)"
SECTIONS = ("Symptoms", "Exams and Tests", "Causes")
MAX_ARTICLES = 3


@dataclass
class Doc:
    title: str
    url: str
    publisher: str
    section: str
    text: str
    retrieved: str

    def sentences(self) -> list[str]:
        return sentences(self.text)


def _get(url: str, timeout: float = 15.0, tries: int = 3) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError):
            if attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def html_to_text(fragment: str) -> str:
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
    t = re.sub(r"</?(li|p|br|ul|ol|h\d|div|tr)[^>]*>", "\n", t, flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    lines = [re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in t.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _ency_sections(page: str) -> dict[str, str]:
    out = {}
    for sec in SECTIONS:
        m = re.search(rf"<h2>\s*{re.escape(sec)}\s*</h2>(.*?)(?=<h2>|<div class=\"section-title\"|$)", page, re.S)
        if m:
            out[sec] = html_to_text(m.group(1))
    return out


def _fetch(code: str, keywords: list[str]) -> dict:
    today = dt.date.today().isoformat()
    record = {"code": code, "retrieved": today, "connect_url": CONNECT.format(code=urllib.parse.quote(code)),
              "documents": []}
    feed = json.loads(_get(record["connect_url"]))["feed"]
    entries = feed.get("entry", [])
    for e in entries:
        url = e["link"][0]["href"].split("?")[0] if e.get("link") else ""
        record["documents"].append({
            "title": e["title"]["_value"], "url": url,
            "publisher": "MedlinePlus Connect (NLM) health topic summary",
            "section": "Summary", "text": html_to_text(e.get("summary", {}).get("_value", "")),
        })
    want = set(content_words(" ".join(keywords)))
    for e in entries:
        url = e["link"][0]["href"].split("?")[0] if e.get("link") else ""
        if "medlineplus.gov" not in url:
            continue
        try:
            page = _get(url)
        except Exception:
            continue
        # Articles must be about *this* condition/symptom: match the caller's own names, not the
        # broader topic title ('Bladder Diseases' would pull in 'Bladder outlet obstruction').
        topic_words = want or set(content_words(e["title"]["_value"]))
        links = []
        for m in re.finditer(r'href="((?:https://medlineplus\.gov)?/ency/article/\d+\.htm)"[^>]*>([^<]+)<', page):
            href, anchor = m.group(1), html.unescape(m.group(2)).strip()
            href = href if href.startswith("http") else "https://medlineplus.gov" + href
            overlap = len(set(content_words(anchor)) & topic_words)
            if overlap and href not in [l[0] for l in links]:
                links.append((href, anchor, overlap))
        links.sort(key=lambda l: (-l[2], l[1]))
        kept = 0
        for href, anchor, _ in links[: MAX_ARTICLES * 3]:
            if kept >= MAX_ARTICLES:
                break
            time.sleep(0.3)
            try:
                secs = _ency_sections(_get(href))
            except Exception:
                continue
            if not secs:
                continue
            kept += 1
            for sec, text in secs.items():
                record["documents"].append({
                    "title": anchor, "url": href,
                    "publisher": "MedlinePlus Medical Encyclopedia (A.D.A.M.), via NLM", "section": sec, "text": text,
                })
    return record


def cache_path(code: str) -> Path:
    return CACHE / f"{code.replace('.', '_')}.json"


def documents_for(code: str | None, keywords: list[str] | None = None, online: bool = True) -> tuple[list[Doc], str]:
    """Reference documents for an ICD-10-CM code. Returns (docs, status)."""
    if not code:
        return [], "no code"
    path = cache_path(code)
    if not path.exists() and not online:
        # laterality/sibling codes (M25.561 vs M25.569) map to the same MedlinePlus pages
        parent = code[:-1].rstrip(".")
        siblings = sorted(CACHE.glob(parent.replace(".", "_") + "*.json")) if len(parent) > 3 else []
        if siblings:
            path = siblings[0]
    if path.exists():
        rec = json.loads(path.read_text())
        status = "cache"
    elif online:
        try:
            rec = _fetch(code, keywords or [])
        except Exception as exc:          # network down, service changed ...
            return [], f"fetch failed: {type(exc).__name__}"
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec, indent=1, ensure_ascii=False))
        status = "fetched"
    else:
        return [], "not cached (offline)"
    docs = [Doc(d["title"], d["url"], d["publisher"], d["section"], d["text"], rec["retrieved"])
            for d in rec["documents"]]
    return docs, status
