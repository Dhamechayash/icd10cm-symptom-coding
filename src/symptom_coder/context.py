"""Is a mention current, denied, historical, about someone else, or uncertain?

A ConText-style algorithm (Harkema et al., J Biomed Inform 2009): trigger phrases with a
direction (pre / post), a scope that stops at terminators, and *pseudo-triggers* that look
like triggers but are not ("no relief from pain" does not deny pain; "not ruled out" is not
a ruling-out). Keyword matching is only the first step; scope and pseudo-triggers do the
rest. Every decision returns the cue that caused it so it can be traced.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .sections import Section, section_at


def _rx(*pats: str) -> list[re.Pattern]:
    return [re.compile(p, re.I) for p in pats]


# ---- negation
NEG_PRE = _rx(r"\bno\b", r"\bnot\b", r"\bnil\b", r"\bnever\b", r"\bnone\b", r"\bdenie[sd]\b", r"\bdeny(?:ing)?\b",
              r"\bwithout\b", r"\bnegative for\b", r"\bfree (?:of|from)\b", r"\babsence of\b", r"\bno longer\b",
              r"\bnot complaining of\b", r"\bno c/o\b", r"\bno h/o\b", r"\bno history of\b", r"\bno signs? of\b")
NEG_POST = _rx(r"\babsent\b", r"\bdenied\b", r"\bnot (?:present|seen|noted|elicited|felt)\b", r"\bnegative\b", r"\bnil\b")
RESOLVED_POST = _rx(r"\bresolved\b", r"\bsubsided\b", r"\bsettled\b", r"\bgone\b", r"\bdisappeared\b",
                    r"\bno longer (?:present|there)\b", r"\bcured\b")
PSEUDO = _rx(
    # look like negation, are not
    r"\bno (?:relief|improvement|better|change|response|resolution|increase|decrease|signs? of improvement)\b",
    r"\bnot (?:relieved|improved|improving|better|resolved|resolving|responding|subsided|settled|changed|only|gone)\b",
    r"\bwithout (?:any )?(?:relief|improvement|response)\b", r"\bnothing relieves\b",
    r"\bnot (?:on|taking|taken|compliant|tolerating|able)\b",          # 'not on medication'
    # look like ruling out, are uncertainty
    r"\bnot (?:been )?ruled out\b", r"\bcannot be (?:ruled out|excluded)\b", r"\bto be ruled out\b",
    r"\bnot excluded\b", r"\b(?:to )?rule out\b",
)
FAMILY_TERMINATORS = re.compile(r"\b(?:but|however|although|though|except|whereas|patient|pt|he|she|i)\b|[:;]", re.I)
TERMINATORS = re.compile(
    r"\b(?:but|however|although|though|except|apart from|aside from|yet|which|who|whereas|"
    r"presents?|presenting|complains?|complaining|c/o|reports?|has|having|had|now|also|"
    r"since|started|began|today|yesterday|this morning)\b|[:;]", re.I)

# ---- history
HIST_PRE = _rx(r"\bh/o\b", r"\bhx\b(?: of)?", r"\bhistory of\b", r"\bpast history\b", r"\bpmh\b", r"\bprevious(?:ly)?\b",
               r"\bprior\b", r"\bin the past\b", r"\bs/p\b", r"\bstatus post\b", r"\bold\b(?= (?:case|history))")
HIST_TEMPORAL = _rx(
    r"\b(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|few|several|many)\s*"
    r"(?:years?|yrs?|months?|mths?|mos?)\s+(?:back|ago|before|earlier|previously)\b",
    r"\bin (?:childhood|the past)\b", r"\blast year\b", r"\bas a child\b", r"\byears back\b", r"\blong back\b")
CURRENT = re.compile(r"\b(?:since|still|continu\w*|persist\w*|ongoing|recurr\w*|again|now|currently|today|"
                     r"this morning|on and off|for (?:the )?(?:last|past)|x\s*\d|"
                     r"(?:for|x)\s*(?:\d+|a|an|one|two|three|few|several)\s*(?:days?|weeks?|wks?|hours?|hrs?)|"
                     r"(?<!not )(?<!not )on (?:medication|treatment|tablets|insulin|drugs|therapy))\b", re.I)

# ---- experiencer (family)
RELATIVE = (r"(?:mother|father|mom|mum|dad|brother|sister|son|daughter|wife|husband|spouse|parents?|siblings?|"
            r"grand(?:mother|father|parents?)|aunt|uncle|cousin|family members?|relatives?)")
FAMILY_PRE = _rx(rf"\b{RELATIVE}\b", r"\bfamily history\b", r"\bf/h\b", r"\bfh\b", r"\bfamily h/o\b")
FAMILY_POST = _rx(rf"\bin (?:his |her |the )?{RELATIVE}\b")
INFORMANT = re.compile(rf"\b{RELATIVE}\s+(?:says|said|reports?|reported|noticed|notes|states?|stated|brought|"
                       rf"accompanied|informs?|informed|tells?|told|gives?|gave|mentions?|is worried)\b", re.I)

# ---- uncertainty (outpatient: Section IV.H)
UNC_PRE = _rx(r"\?", r"\bquery\b", r"\bprobabl[ey]\b", r"\bpossibl[ey]\b", r"\bsuspect(?:ed)?\b", r"\bsuspicion (?:of|for)\b",
              r"\blikely\b", r"\br/o\b", r"\b(?:to )?rule out\b", r"\bquestionable\b", r"\bdoubtful\b", r"\bconsider\b",
              r"\bcompatible with\b", r"\bconsistent with\b", r"\bsuggestive of\b", r"\bworking diagnosis\b",
              r"\bdifferential(?: diagnosis)?(?: of| includes?)?\b", r"\bpresumed\b", r"\bpresumptive\b",
              r"\b(?:cannot|can't) rule out\b", r"\bimpression of possible\b", r"\bvs\.?\b", r"\bversus\b")
UNC_POST = _rx(r"\?", r"\bunlikely\b", r"\b(?:is |are )?(?:suspected|likely|probable|possible|questionable)\b", r"\bto be ruled out\b",
               r"\bnot (?:been )?(?:excluded|ruled out)\b", r"\bcannot be (?:excluded|ruled out)\b", r"\bvs\.?\b",
               r"\bversus\b", r"\bunder evaluation\b", r"\bunconfirmed\b")
RULED_OUT_POST = _rx(r"(?<!not )(?<!be )(?<!been )\bruled out\b", r"(?<!not )(?<!be )\bexcluded\b")
UNCERTAIN_HEADERS = re.compile(r"provisional|working|differential", re.I)


@dataclass
class Context:
    status: str = "present"          # present | denied | history | family | resolved
    certainty: str = "established"   # established | uncertain | ruled_out
    cues: list[str] = field(default_factory=list)


def _bounds(note: str, start: int, end: int, sec: Section | None, chars: str) -> tuple[int, int]:
    lo = sec.start if sec else 0
    hi = sec.end if sec else len(note)
    s = max([lo] + [note.rfind(c, lo, start) + 1 for c in chars])
    e_candidates = [note.find(c, end, hi) for c in chars]
    e = min([hi] + [x for x in e_candidates if x != -1])
    return s, e


def _masked(spans: list[tuple[int, int]], m: re.Match, base: int) -> bool:
    a, b = m.start() + base, m.end() + base
    return any(a < y and x < b for x, y in spans)


def _find(pats: list[re.Pattern], text: str, base: int, masks) -> list[re.Match]:
    out = []
    for p in pats:
        for m in p.finditer(text):
            if not _masked(masks, m, base):
                out.append(m)
    return out


def analyse(note: str, start: int, end: int, sections: list[Section], target_is_diagnosis: bool = False) -> Context:
    sec = section_at(sections, start)
    ctx = Context()
    s_lo, s_hi = _bounds(note, start, end, sec, ".;\n")
    sentence = note[s_lo:s_hi]
    before, after = note[s_lo:start], note[end:s_hi]
    masks = [(m.start() + s_lo, m.end() + s_lo) for p in PSEUDO for m in p.finditer(sentence)]
    masks += [(m.start() + s_lo, m.end() + s_lo) for m in INFORMANT.finditer(sentence)]

    # -------- experiencer: family member?
    if sec and sec.kind == "family":
        ctx.status, ctx.cues = "family", [f'section "{sec.label}"']
        return ctx
    for m in _find(FAMILY_PRE, before, s_lo, masks):
        gap = before[m.end():]
        if not FAMILY_TERMINATORS.search(gap):
            ctx.status, ctx.cues = "family", [f'experiencer "{m.group(0)}" before mention']
            return ctx
    for m in _find(FAMILY_POST, after[:30], end, masks):
        ctx.status, ctx.cues = "family", [f'experiencer "{m.group(0)}" after mention']
        return ctx

    # -------- negation
    for m in _find(NEG_PRE, before, s_lo, masks):
        gap = before[m.end():]
        if TERMINATORS.search(gap) or _comma_breaks(gap, after):
            continue
        ctx.status, ctx.cues = "denied", [f'negation "{m.group(0)}" (pre, scope to mention)']
        return ctx
    for m in _find(NEG_POST, after[:25], end, masks):
        if not TERMINATORS.search(after[:m.start()]) and "," not in after[:m.start()]:
            ctx.status, ctx.cues = "denied", [f'negation "{m.group(0)}" (post)']
            return ctx
    for m in _find(RESOLVED_POST, after[:30], end, masks):
        if not TERMINATORS.search(after[:m.start()]) and "," not in after[:m.start()]:
            ctx.status, ctx.cues = "resolved", [f'"{m.group(0)}" (post): no longer present']
            return ctx

    # -------- history
    c_lo, c_hi = _bounds(note, start, end, sec, ".;\n,")
    clause = note[c_lo:c_hi]
    if sec and sec.kind == "history":
        ctx.status, ctx.cues = "history", [f'section "{sec.label}"']
        return ctx
    for m in _find(HIST_PRE, before, s_lo, masks):
        if TERMINATORS.search(before[m.end():]):
            continue
        # In many outpatient notes 'H/o fever since 3 days' is the *presenting* history.
        cur = CURRENT.search(clause)
        if cur:
            ctx.cues.append(f'"{m.group(0)}" read as presenting history because of "{cur.group(0)}"')
            break
        ctx.status, ctx.cues = "history", [f'history cue "{m.group(0)}" (pre)']
        return ctx
    for m in _find(HIST_TEMPORAL, clause, c_lo, masks):
        if not CURRENT.search(clause):
            ctx.status, ctx.cues = "history", [f'temporal cue "{m.group(0)}" with no sign the problem continues']
            return ctx

    # -------- uncertainty (relevant for diagnoses; a '?symptom' is also not yet confirmed)
    if target_is_diagnosis:
        if sec and UNCERTAIN_HEADERS.search(sec.label):
            ctx.certainty, ctx.cues = "uncertain", [f'section header "{sec.label}" (working diagnosis)']
            return ctx
        i_lo, i_hi = _bounds(note, start, end, sec, ".;\n,")
        pre_txt, post_txt = note[i_lo:start], note[end:i_hi]
        unc_masks = [(m.start() + i_lo, m.end() + i_lo) for p in _rx(r"\bunlikely\b") for m in p.finditer(pre_txt)]
        for m in _find(RULED_OUT_POST, post_txt, end, []):
            ctx.certainty, ctx.cues = "ruled_out", [f'"{m.group(0)}" (post)']
            return ctx
        for m in _find(UNC_PRE, pre_txt, i_lo, unc_masks):
            ctx.certainty, ctx.cues = "uncertain", [f'uncertainty cue "{m.group(0)}" (pre)']
            return ctx
        for m in _find(UNC_POST, post_txt[:30], end, []):
            ctx.certainty, ctx.cues = "uncertain", [f'uncertainty cue "{m.group(0)}" (post)']
            return ctx
    return ctx


def _comma_breaks(gap: str, after: str = "") -> bool:
    """A negation like 'No fever, cough for 3 days' should not reach past the comma when the
    next part carries its own duration/onset: that part is a separate, positive statement."""
    if "," not in gap:
        return False
    tail = gap.split(",")[-1] + " " + re.split(r"[,.;]", after)[0]
    return bool(re.search(r"\b(?:for|since|x)\s*\d|\b\d+\s*(?:days?|weeks?|months?|hours?)\b|\bepisodes?\b", tail, re.I))
