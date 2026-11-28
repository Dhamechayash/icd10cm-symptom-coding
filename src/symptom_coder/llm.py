"""Optional language-model fallback for 'is symptom X routinely part of diagnosis Y?'.

Off by default. Used only when neither the code book nor the NLM references answer.

Repeatability
  * Every prompt and answer is stored in data/llm_cache/<sha256>.json, keyed by the hash of
    (model, system prompt, user prompt). A later run with the same question replays the stored
    answer and makes no API call, so outputs are identical run to run.
  * `--llm-recheck` asks again even when an answer is stored. If the new answer differs from
    the stored one, the pair is marked as a disagreement and the decision becomes a `query`
    to the provider (never a code). Both answers are kept in the cache file.
  * The prompt contains only the symptom name and the diagnosis name/code, never note text.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path

CACHE = Path(__file__).resolve().parents[2] / "data" / "llm_cache"
MODEL = "claude-opus-5-5"
SYSTEM = ("You are a certified clinical coder applying the ICD-10-CM Official Guidelines for Coding and Reporting "
          "FY2026, Section I.B.5 ('Signs and symptoms that are associated routinely with a disease process should "
          "not be assigned as additional codes'). Answer from standard clinical references. Be conservative: answer "
          "true only when the symptom is a usual, expected manifestation of the diagnosis.")
PROMPT = ("Diagnosis: {dx} (ICD-10-CM {code})\nSymptom or sign: {symptom}\n\n"
          "Is this symptom or sign routinely associated with this diagnosis in the sense of Section I.B.5?\n"
          'Reply with JSON only: {{"routinely_associated": true | false | "uncertain", '
          '"rationale": "<one sentence naming the clinical basis>"}}')


class LLMJudge:
    def __init__(self, recheck: bool = False, model: str = MODEL, client=None, cache_dir: Path = CACHE):
        self.recheck = recheck
        self.model = model
        self.cache_dir = cache_dir
        self._client = client
        self.calls = 0

    def describe(self) -> dict:
        return {"model": self.model, "cache": str(self.cache_dir), "recheck": self.recheck,
                "api_calls_this_run": self.calls}

    def client(self):
        if self._client is None:
            import anthropic  # optional dependency
            self._client = anthropic.Anthropic()
        return self._client

    def _ask(self, prompt: str) -> tuple[str, str]:
        client = self.client()
        kwargs = dict(model=self.model, max_tokens=2048, system=SYSTEM, output_config={"effort": "low"},
                      messages=[{"role": "user", "content": prompt}])
        try:   # server-side fallback on a policy decline (beta)
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        except TypeError:
            resp = client.messages.create(**kwargs)
        if resp.stop_reason == "refusal":
            return "", getattr(resp, "_request_id", "") or ""
        text = "".join(b.text for b in resp.content if b.type == "text")
        return text, getattr(resp, "_request_id", "") or ""

    @staticmethod
    def _parse(text: str) -> dict:
        m = re.search(r"\{.*\}", text, re.S)
        try:
            data = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            data = {}
        val = data.get("routinely_associated")
        if val not in (True, False):
            val = "uncertain"
        return {"routinely_associated": val, "rationale": str(data.get("rationale", ""))[:400]}

    def judge(self, symptom: str, dx: str, code: str) -> dict | None:
        prompt = PROMPT.format(dx=dx, code=code, symptom=symptom)
        key = hashlib.sha256(json.dumps([self.model, SYSTEM, prompt]).encode()).hexdigest()
        path = self.cache_dir / f"{key}.json"
        stored = json.loads(path.read_text()) if path.exists() else None
        if stored and not self.recheck:
            ans = stored["parsed"]
        else:
            try:
                raw, req_id = self._ask(prompt)
            except Exception as exc:              # no key, no network, SDK missing ...
                if stored:
                    ans = stored["parsed"]
                else:
                    return {"routinely_associated": "uncertain", "rationale": f"model unavailable: {type(exc).__name__}",
                            "model": self.model, "cache_file": None}
            else:
                self.calls += 1
                ans = self._parse(raw)
                entry = {"time": dt.datetime.now(dt.timezone.utc).isoformat(), "request_id": req_id,
                         "raw": raw, "parsed": ans}
                if stored:
                    stored.setdefault("rechecks", []).append(entry)
                    if ans["routinely_associated"] != stored["parsed"]["routinely_associated"]:
                        stored["disagreement"] = True
                    record = stored
                else:
                    record = {"model": self.model, "system": SYSTEM, "prompt": prompt, **entry}
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(record, indent=1, ensure_ascii=False))
                stored = record
        out = dict(ans, model=self.model, cache_file=str(path.relative_to(self.cache_dir.parent.parent))
                   if path.exists() else None)
        if stored and stored.get("disagreement"):
            out["disagreement"] = True
            out["routinely_associated"] = "uncertain"
        return out
