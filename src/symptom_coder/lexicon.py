"""Symptom vocabulary: how a symptom is *written* and where it sits in the ICD-10-CM Index.

This file is purely lexical:
  * `patterns`  - regexes that find the symptom in a note (case-insensitive, run on the raw
                  text so offsets give exact quotes);
  * `index`     - the Alphabetic Index path a coder would follow for the symptom (the code is
                  read from the FY2026 Index at run time, never typed here);
  * `synonyms`  - lay/clinical wordings used to recognise the symptom inside a clinical
                  reference text (MedlinePlus), e.g. 'pain or burning when you urinate';
  * `systems`   - body system(s), used only when no reference settles the question.

It deliberately contains NO symptom-to-disease associations; those come from the code book
and from NLM MedlinePlus documents (see associate.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Concept:
    id: str
    label: str
    patterns: list[str]
    index: list[str]
    systems: set[str]
    synonyms: list[str]
    kind: str = "symptom"           # symptom | sign
    priority: int = 2               # higher wins when spans overlap
    compiled: list[re.Pattern] = field(default_factory=list, repr=False)

    def __post_init__(self):
        self.compiled = [re.compile(p, re.I) for p in self.patterns]


C = Concept
CONCEPTS: list[Concept] = [
    # ---- general / constitutional
    C("fever", "fever", [r"\bfever(?:ish)?\b", r"\bfebrile\b", r"\bpyrexi\w*", r"\bhigh temperature\b"],
      ["Fever"], {"general"}, ["fever", "febrile", "pyrexia", "high temperature"]),
    C("chills", "chills", [r"\bchills?\b", r"\brigou?rs?\b", r"\bshivering\b"], ["Chill"], {"general"},
      ["chills", "shaking chills", "rigors", "shaking", "shakiness"]),
    C("fatigue", "fatigue", [r"\bfatigue\w*", r"\btired(?:ness)?\b", r"\blethargi?\w*", r"\bexhaust\w*", r"\blow energy\b"],
      ["Fatigue"], {"general"}, ["fatigue", "tiredness", "tired", "low energy", "lethargy"]),
    C("weakness", "generalised weakness", [r"\b(?:generali[sz]ed |general )?weakness\b(?! (?:of|in) )"], ["Weakness"],
      {"general"}, ["weakness"]),
    C("malaise", "malaise", [r"\bmalaise\b", r"\bunwell\b", r"\bnot feeling well\b"], ["Malaise"], {"general"},
      ["malaise", "not feeling well", "general ill feeling", "ill feeling"]),
    C("anorexia", "loss of appetite", [r"\b(?:loss of|poor|reduced|decreased) appetite\b", r"\banorexia\b"],
      ["Anorexia"], {"general"}, ["loss of appetite", "poor appetite", "appetite"]),
    C("weight_loss", "weight loss", [r"\bweight loss\b", r"\blos(?:s|ing|t) (?:of )?weight\b"], ["Loss", "weight"],
      {"general"}, ["weight loss", "losing weight", "lose weight"]),
    C("night_sweats", "night sweats", [r"\bnight sweats?\b"], ["Sweat", "night"], {"general"},
      ["night sweats", "sweating"]),
    C("sweating", "excessive sweating", [r"\b(?:excess(?:ive)? )?sweating\b", r"\bdiaphoresis\b"], ["Sweating, excessive"],
      {"general"}, ["sweating", "sweats", "clammy"]),
    C("body_ache", "body ache", [r"\bbody ?aches?\b", r"\bmyalgias?\b", r"\bmuscle (?:aches?|pains?)\b"], ["Myalgia"],
      {"msk", "general"}, ["muscle aches", "body aches", "myalgia", "muscle pain", "aches"]),
    C("lymphadenopathy", "swollen lymph nodes", [r"\blymphadenopathy\b", r"\bswollen (?:lymph nodes|glands)\b",
                                                  r"\benlarged (?:lymph )?nodes\b"],
      ["Lymphadenopathy"], {"heme", "general"}, ["swollen lymph nodes", "swollen glands", "lymphadenopathy"], kind="sign"),
    C("pallor", "pallor", [r"\bpallor\b"], ["Pallor"], {"heme", "skin"}, ["pallor", "pale skin"], kind="sign"),
    # ---- respiratory / ENT
    C("cough", "cough", [r"\b(?:dry |productive |wet |persistent |chronic |nagging )?cough(?:ing)?"
                         r"(?:\s+with\s+(?:\w+\s+)?(?:sputum|expectoration|phlegm|mucus))?\b"],
      ["Cough"], {"resp"}, ["cough", "coughing"], priority=3),
    C("sputum", "sputum", [r"\b(?:sputum|expectoration|phlegm)\b"], ["Sputum", "excessive"], {"resp"},
      ["sputum", "mucus", "phlegm"]),
    C("hemoptysis", "coughing blood", [r"\bha?emoptysis\b", r"\bcough(?:ing)? (?:up )?blood\b", r"\bblood[- ]stained sputum\b"],
      ["Hemoptysis"], {"resp"}, ["bloody mucus", "coughing up blood", "hemoptysis"], priority=4),
    C("dyspnea", "shortness of breath", [r"\bbreathless(?:ness)?\b", r"\bshort(?:ness)? of breath\b", r"\bSOB\b",
                                          r"\bdyspno?ea\b", r"\bdifficulty (?:in )?breathing\b", r"\bbreathing difficulty\b",
                                          r"\bDOE\b"],
      ["Short", "breath"], {"resp", "cardio"},
      ["shortness of breath", "short of breath", "breathlessness", "dyspnea", "difficulty breathing",
       "trouble breathing", "breathing problems"]),
    C("wheeze", "wheezing", [r"\bwheez\w*"], ["Wheezing"], {"resp"}, ["wheezing", "wheeze"]),
    C("crackles", "crackles (crepitations)", [r"\bcrepitations?\b", r"\bcrackles?\b", r"\brales\b", r"\bcreps\b"],
      ["Rales"], {"resp"}, ["crackles", "crepitations", "rales", "abnormal breath sounds"], kind="sign"),
    C("chest_tightness", "chest tightness", [r"\bchest tightness\b", r"\btightness (?:in|of) (?:the )?chest\b"],
      ["Tightness", "chest"], {"resp", "cardio"}, ["chest tightness", "tightness in the chest", "tight chest"], priority=4),
    C("sore_throat", "sore throat", [r"\bsore throat\b", r"\bthroat pain\b", r"\bpain(?:ful)? (?:in )?(?:the )?throat\b",
                                      r"\bthroat (?:is )?sore\b"],
      ["Pain", "throat"], {"ent", "resp"}, ["sore throat", "throat pain", "pain in the throat", "sore throats"], priority=4),
    C("rhinorrhea", "runny nose", [r"\brunny nose\b", r"\brhinorrho?ea\b", r"\bnasal discharge\b", r"\bcoryza\b",
                                   r"\bwatery nose\b"],
      ["Rhinorrhea"], {"ent", "resp"}, ["runny nose", "rhinorrhea", "nasal discharge"]),
    C("nasal_congestion", "nasal congestion", [r"\bnasal (?:congestion|blockage|obstruction)\b", r"\bblocked nose\b",
                                               r"\bstuffy nose\b"],
      ["Congestion", "nasal"], {"ent", "resp"}, ["stuffy nose", "nasal congestion", "congestion", "blocked nose"]),
    C("sneezing", "sneezing", [r"\bsneez\w*"], ["Sneezing"], {"ent", "resp"}, ["sneezing"]),
    C("hoarseness", "hoarseness", [r"\bhoarse\w*", r"\bchange (?:in|of) voice\b"], ["Hoarseness"], {"ent"},
      ["hoarseness", "change in voice", "hoarse"]),
    C("epistaxis", "nosebleed", [r"\bnose ?bleeds?\b", r"\bepistaxis\b", r"\bbleeding from (?:the )?nose\b"],
      ["Epistaxis"], {"ent"}, ["nosebleed", "nosebleeds", "epistaxis"]),
    C("hiccups", "hiccups", [r"\bhiccups?\b", r"\bhiccoughs?\b"], ["Hiccup"], {"gi", "resp"}, ["hiccups"]),
    # ---- cardiovascular
    C("palpitations", "palpitations", [r"\bpalpitations?\b"], ["Palpitations"], {"cardio"}, ["palpitations"]),
    C("syncope", "fainting", [r"\bfaint(?:ing|ed|s)?\b(?! (?:rash|smell|odou?r))", r"\bsyncop\w*",
                              r"\bblack(?:ed)? ?outs?\b", r"\bpassed out\b", r"\bloss of consciousness\b"],
      ["Fainting"], {"neuro", "cardio"}, ["fainting", "faint", "syncope", "passing out", "pass out",
                                           "loss of consciousness"]),
    C("edema_legs", "swelling of feet/legs", [
        r"\b(?:swelling|swollen|o?edema|puffiness)\s+(?:of|in|over|on)\s+(?:the\s+|both\s+|bilateral\s+|right\s+|left\s+|his\s+|her\s+)*"
        r"(?:feet|foot|legs?|ankles?|lower (?:limbs?|extremit(?:y|ies)))\b",
        r"\b(?:bilateral )?(?:pedal|leg|ankle|feet|foot)\s+(?:o?edema|swelling)\b",
        r"\bswollen (?:feet|ankles|legs)\b"],
      ["Edema", "legs"], {"cardio", "gu"},
      ["swelling of the feet", "swelling in the legs", "swelling in your legs", "swollen feet", "swollen ankles",
       "swelling of the legs", "leg swelling", "edema", "fluid retention", "swelling in the feet",
       "swelling of the ankles", "swelling in your feet"], priority=4),
    C("joint_swelling", "joint swelling", [
        r"\b(?:swelling|swollen|effusion)\s+(?:of|in|over)\s+(?:the\s+)?(?:(?:right|left|both)\s+)?"
        r"(?:knees?|ankles?|elbows?|wrists?|hips?|shoulders?|joints?)\b",
        r"\b(?:swollen|swelling of)\s+(?:joints?|knees?)\b", r"\b(?:knee|ankle|joint) (?:swelling|effusion)\b"],
      ["Effusion", "joint"], {"msk"}, ["joint swelling", "swollen joints", "swelling of the joint", "swelling",
                                       "knee swelling", "swelling around the joint"], priority=4),
    C("tachycardia", "fast heart rate", [r"\btachycardi\w*"], ["Tachycardia"], {"cardio"},
      ["rapid heartbeat", "fast heart rate", "tachycardia"], kind="sign"),
    # ---- digestive
    C("nausea_vomiting", "nausea and vomiting", [r"\bnausea (?:and|&|with) vomiting\b", r"\bnausea/vomiting\b", r"\bN/V\b"],
      ["Nausea", "with vomiting"], {"gi"}, ["nausea and vomiting"], priority=5),
    C("nausea", "nausea", [r"\bnause\w*"], ["Nausea"], {"gi"}, ["nausea"]),
    C("vomiting", "vomiting", [r"\bvomit\w*", r"\bemesis\b"], ["Vomiting"], {"gi"}, ["vomiting", "vomit"]),
    C("diarrhea", "diarrhoea", [r"\bdiarrho?ea\b", r"\bloose (?:stools?|motions?)\b", r"\bwatery stools?\b"],
      ["Diarrhea"], {"gi"}, ["diarrhea", "loose stools", "watery stools"]),
    C("constipation", "constipation", [r"\bconstipat\w*", r"\bhard stools?\b"], ["Constipation"], {"gi"},
      ["constipation", "constipated"]),
    C("heartburn", "heartburn (burning in upper abdomen/chest)", [
        r"\bheart ?burn\b", r"\bacidity\b", r"\bacid reflux\b", r"\bwater ?brash\b", r"\b(?:retrosternal|epigastric) burning\b",
        r"\bburning(?: sensation| pain| discomfort)?\s+(?:in|over|at|behind)\s+(?:the\s+|his\s+|her\s+)?(?:upper abdomen|upper part of (?:the )?"
        r"(?:abdomen|belly)|epigastri\w*|chest|stomach|retrosternal\w*|sternum|upper belly)\b"],
      ["Heartburn"], {"gi"}, ["heartburn", "burning pain in the chest", "burning feeling in your chest", "acid reflux",
                              "burning in the chest"], priority=5),
    C("regurgitation", "regurgitation", [r"\bregurgitat\w*", r"\bbringing (?:food )?back up\b"], ["Regurgitation", "food"],
      {"gi"}, ["regurgitation", "bringing food back up", "tasting acid or food"]),
    C("eructation", "burping", [r"\bburp\w*", r"\bbelch\w*", r"\beructations?\b"], ["Eructation"], {"gi"},
      ["burping", "belching", "eructation", "burp", "belch"]),
    C("bloating", "bloating", [r"\bbloat\w*", r"\babdominal distension\b", r"\bflatulence\b"], ["Bloating"], {"gi"},
      ["bloating", "bloated", "gas"]),
    C("dysphagia", "difficulty swallowing", [r"\bdysphagia\b", r"\bdifficulty (?:in )?swallowing\b", r"\btrouble swallowing\b"],
      ["Dysphagia"], {"gi", "ent"}, ["difficulty swallowing", "dysphagia", "trouble swallowing", "problems swallowing"]),
    C("jaundice", "jaundice", [r"\bjaundice\w*", r"\bicterus\b", r"\byellow(?:ish|ness)? (?:of )?(?:the )?(?:eyes|skin)\b"],
      ["Jaundice"], {"gi"}, ["jaundice", "yellow skin", "yellowing"], kind="sign"),
    # ---- genitourinary
    C("dysuria", "painful urination (burning micturition)", [
        r"\bburning (?:micturition|urination|on micturition|on urination|while (?:passing urine|urinating)|during urination)\b",
        r"\bdysuria\b", r"\bpainful (?:urination|micturition)\b",
        r"\bpain (?:on|during|while|with) (?:micturition|urination|passing urine)\b"],
      ["Dysuria"], {"gu"}, ["burning when you urinate", "burning with urination", "painful urination", "dysuria",
                            "pain when urinating", "burning during urination", "pain with urination"], priority=5),
    C("frequency", "urinary frequency", [r"\bfrequen(?:t|cy)(?: of)? (?:micturition|urination|urine)\b",
                                         r"\burinary frequency\b", r"\bincreased frequency of urin\w*\b"],
      ["Frequency micturition"], {"gu"}, ["urge to urinate often", "need to urinate often", "frequent urination",
                                              "urinary frequency"], priority=4),
    C("urgency", "urinary urgency", [r"\burgency\b"], ["Urgency", "urinary"], {"gu"}, ["urgency", "urge to urinate"]),
    C("hematuria", "blood in urine", [r"\bha?ematuria\b", r"\bblood in (?:the )?urine\b", r"\bred urine\b"],
      ["Hematuria"], {"gu"}, ["bloody urine", "blood in urine", "blood in the urine", "hematuria", "reddish"], priority=4),
    C("polyuria", "passing excess urine", [r"\bpolyuria\b", r"\bexcessive urination\b"], ["Polyuria"], {"gu", "endo"},
      ["urinating often", "frequent urination", "polyuria"]),
    C("polydipsia", "excessive thirst", [r"\bpolydipsia\b", r"\b(?:excessive|increased) thirst\b"], ["Polydipsia"],
      {"endo"}, ["thirst", "thirsty", "polydipsia"]),
    # ---- neuro
    C("headache", "headache", [r"\bheadaches?\b", r"\bcephalalgia\b", r"\bpain in (?:the )?head\b"], ["Headache"],
      {"neuro"}, ["headache", "headaches"], priority=4),
    C("dizziness", "dizziness", [r"\bdizz\w*", r"\bgiddi\w*", r"\bgiddy\b", r"\blight-?headed\w*", r"\bvertigo\b"],
      ["Dizziness"], {"neuro", "ent"}, ["dizziness", "dizzy", "lightheaded", "lightheadedness", "giddiness", "vertigo"]),
    C("seizure", "seizure", [r"\bseizures?\b", r"\bconvulsions?\b", r"\bfits\b"], ["Seizure"], {"neuro"},
      ["seizure", "seizures", "convulsion", "convulsions"]),
    C("confusion", "confusion", [r"\bconfus\w*", r"\bdisorient\w*"], ["Confusion"], {"neuro"}, ["confusion", "confused"]),
    C("numbness", "numbness", [r"\bnumbness\b"], ["Numbness"], {"neuro"}, ["numbness"]),
    C("tingling", "tingling", [r"\btingling\b", r"\bparesthesi\w*", r"\bpins and needles\b"], ["Tingling sensation"], {"neuro"},
      ["tingling", "pins and needles"]),
    C("insomnia", "difficulty sleeping", [r"\binsomnia\b", r"\b(?:difficulty|trouble) sleeping\b"], ["Insomnia"],
      {"neuro", "psych"}, ["insomnia", "trouble sleeping", "difficulty sleeping"]),
    # ---- skin
    C("rash", "rash", [r"\brash(?:es)?\b", r"\bskin eruptions?\b"], ["Rash"], {"skin"}, ["rash", "rashes", "skin rash"]),
    C("pruritus", "itching", [r"\bitch\w*", r"\bpruritus\b"], ["Pruritus"], {"skin"}, ["itching", "itchy", "pruritus"]),
]

BY_ID = {c.id: c for c in CONCEPTS}

# ---- pain / ache grammar ---------------------------------------------------------------
# site word -> (Index path, systems, synonyms used in reference texts)
PAIN_SITES: dict[str, tuple[list[str], set[str], list[str]]] = {
    "chest": (["Pain", "chest"], {"cardio", "resp"},
              ["chest pain", "pain in your chest", "pain in the chest", "chest discomfort", "pain or discomfort in the chest"]),
    "upper abdomen": (["Pain", "abdominal", "upper"], {"gi"},
                      ["pain in the upper part of the belly", "upper abdominal pain", "pain in the upper abdomen",
                       "abdominal pain", "belly pain", "stomach pain"]),
    "epigastrium": (["Pain", "epigastric, epigastrium"], {"gi"},
                    ["pain in the upper part of the belly", "upper abdominal pain", "epigastric pain", "abdominal pain",
                     "belly pain", "stomach pain"]),
    "lower abdomen": (["Pain", "abdominal", "lower"], {"gi", "gu"},
                      ["pain in the lower abdomen", "lower abdominal pain", "cramping in the lower abdomen",
                       "pressure in your lower belly", "abdominal pain", "belly pain", "pelvic pain"]),
    "abdomen": (["Pain", "abdominal"], {"gi"},
                ["abdominal pain", "belly pain", "stomach pain", "pain in the belly", "pain in your belly",
                 "pain in the abdomen", "pain in the upper part of the belly", "abdominal cramps", "stomach ache",
                 "cramping in the lower abdomen", "abdominal discomfort"]),
    "flank": (["Pain", "flank"], {"gu"}, ["flank pain", "pain in your back or side", "pain in the side", "side pain"]),
    "back": (["Pain", "back"], {"msk"}, ["back pain", "backache", "pain in your back", "pain in the back"]),
    "low back": (["Pain", "low back"], {"msk"}, ["low back pain", "lower back pain", "back pain"]),
    "neck": (["Pain", "neck NEC"], {"msk"}, ["neck pain", "stiff neck", "pain in the neck"]),
    "knee": (["Pain", "joint", "knee"], {"msk"}, ["knee pain", "pain in the knee"]),
    "hip": (["Pain", "joint", "hip"], {"msk"}, ["hip pain", "pain in the hip"]),
    "shoulder": (["Pain", "joint", "shoulder"], {"msk"}, ["shoulder pain", "pain in the shoulder"]),
    "ankle": (["Pain", "joint", "ankle"], {"msk"}, ["ankle pain", "pain in the ankle"]),
    "elbow": (["Pain", "joint", "elbow"], {"msk"}, ["elbow pain", "pain in the elbow"]),
    "wrist": (["Pain", "joint", "wrist"], {"msk"}, ["wrist pain", "pain in the wrist"]),
    "joint": (["Pain", "joint"], {"msk"}, ["joint pain", "pain in the joints", "arthralgia"]),
    "leg": (["Pain", "limb", "lower"], {"msk"}, ["leg pain", "pain in the leg"]),
    "arm": (["Pain", "limb", "upper"], {"msk"}, ["arm pain", "pain in the arm"]),
    "ear": (["Tabular:H92.0-"], {"ent"}, ["ear pain", "earache", "pain in the ear"]),
    "eye": (["Pain", "ocular"], {"eye"}, ["eye pain", "pain in the eye"]),
    "tooth": (["Pain", "tooth"], {"dental"}, ["toothache", "tooth pain"]),
    "jaw": (["Pain", "jaw"], {"msk"}, ["jaw pain"]),
    "pelvis": (["Pain", "pelvic"], {"gu"}, ["pelvic pain"]),
}

SITE_WORDS = [
    (r"upper (?:part of (?:the )?)?(?:abdomen|belly|tummy)|upper abdominal", "upper abdomen"),
    (r"epigastri(?:um|c(?: region)?)", "epigastrium"),
    (r"lower (?:part of (?:the )?)?(?:abdomen|belly|tummy)|lower abdominal|suprapubic(?: region)?", "lower abdomen"),
    (r"abdomen|abdominal|belly|tummy|stomach", "abdomen"),
    (r"flanks?|loins?", "flank"),
    (r"low(?:er)? back|lumbar(?: region)?", "low back"),
    (r"back", "back"), (r"neck", "neck"), (r"chest", "chest"),
    (r"knees?", "knee"), (r"hips?", "hip"), (r"shoulders?", "shoulder"), (r"ankles?", "ankle"),
    (r"elbows?", "elbow"), (r"wrists?", "wrist"), (r"joints?", "joint"),
    (r"legs?|calf|calves|thighs?", "leg"), (r"arms?|forearms?", "arm"),
    (r"ears?", "ear"), (r"eyes?", "eye"), (r"tooth|teeth", "tooth"), (r"jaw", "jaw"), (r"pelvi[sc]", "pelvis"),
]
_SITE_ALT = "|".join(f"(?:{p})" for p, _ in SITE_WORDS)
_LAT = r"(?P<lat>right|left|both|bilateral|rt\.?|lt\.?)"
PAIN_WORDS = r"(?:pains?|aches?|aching|soreness|discomfort|tenderness|cramps?|cramping|colic)"

PAIN_PATTERNS = [
    # 'pain in the right knee', 'pain over epigastrium'
    re.compile(rf"\b{PAIN_WORDS}\s+(?:(?:in|over|at|of|around|on)\s+)?(?:the\s+|his\s+|her\s+|my\s+)?(?:{_LAT}\s+)?"
               rf"(?P<site>{_SITE_ALT})\b", re.I),
    # 'right knee pain', 'abdominal pain', 'backache', 'stomach ache'
    re.compile(rf"\b(?:{_LAT}\s+(?:sided\s+)?)?(?P<site>{_SITE_ALT})\s*{PAIN_WORDS}", re.I),
    re.compile(r"\b(?P<site>back|stomach|tooth|ear)ache\b", re.I),
]
BARE_PAIN = re.compile(rf"\b{PAIN_WORDS}\b", re.I)


def site_key(site_text: str) -> str | None:
    s = site_text.lower()
    for pat, key in SITE_WORDS:
        if re.fullmatch(pat, s):
            return key
    return None


# Abbreviations seen in outpatient notes (expanded before Index lookup of diagnoses).
ABBREVIATIONS = {
    "uti": "urinary tract infection", "urti": "upper respiratory tract infection",
    "uri": "upper respiratory infection", "lrti": "lower respiratory tract infection",
    "gerd": "gastroesophageal reflux disease", "gord": "gastroesophageal reflux disease",
    "cap": "community acquired pneumonia", "htn": "hypertension", "dm": "diabetes mellitus",
    "t2dm": "type 2 diabetes mellitus", "dm2": "type 2 diabetes mellitus", "t1dm": "type 1 diabetes mellitus",
    "copd": "chronic obstructive pulmonary disease", "age": "acute gastroenteritis",
    "ihd": "ischemic heart disease", "cad": "coronary artery disease", "ckd": "chronic kidney disease",
    "bph": "benign prostatic hyperplasia", "oa": "osteoarthritis", "ra": "rheumatoid arthritis",
    "ibs": "irritable bowel syndrome", "aom": "acute otitis media", "om": "otitis media",
    "tb": "tuberculosis", "ba": "bronchial asthma", "lbp": "low back pain", "ida": "iron deficiency anemia",
    "apd": "acid peptic disease", "pud": "peptic ulcer disease", "chf": "congestive heart failure",
    "ccf": "congestive heart failure", "mi": "myocardial infarction", "tia": "transient ischemic attack",
    "cva": "cerebrovascular accident", "ards": "acute respiratory distress syndrome",
}
