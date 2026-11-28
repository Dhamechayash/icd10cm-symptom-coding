"""ICD-10-CM Official Guidelines for Coding and Reporting FY 2026 (CMS/NCHS, effective
1 Oct 2025) - the paragraphs this program applies, quoted verbatim from
ICD-10-CM-October-2025-Guidelines.pdf (CDC FTP, FY2026 folder)."""

GUIDELINES = {
    "I.A.12.a": "Excludes1. A type 1 Excludes note is a pure excludes note. It means “NOT CODED HERE!” An "
                "Excludes1 note indicates that the code excluded should never be used at the same time as the code "
                "above the Excludes1 note. ... An exception to the Excludes1 definition is the circumstance when the "
                "two conditions are unrelated to each other. If it is not clear whether the two conditions involving "
                "an Excludes1 note are related or not, query the provider.",
    "I.B.4": "Signs and symptoms. Codes that describe symptoms and signs, as opposed to diagnoses, are acceptable for "
             "reporting purposes when a related definitive diagnosis has not been established (confirmed) by the "
             "provider.",
    "I.B.5": "Conditions that are an integral part of a disease process. Signs and symptoms that are associated "
             "routinely with a disease process should not be assigned as additional codes, unless otherwise "
             "instructed by the classification.",
    "I.B.6": "Conditions that are not an integral part of a disease process. Additional signs and symptoms that may "
             "not be associated routinely with a disease process should be coded when present.",
    "I.B.18": "Use of Sign/Symptom/Unspecified Codes. ... Each healthcare encounter should be coded to the level of "
              "certainty known for that encounter. ... a joint effort between the healthcare provider and the coder "
              "is essential to achieve complete and accurate documentation, code assignment, and reporting of "
              "diagnoses and procedures. The importance of consistent, complete documentation in the medical record "
              "cannot be overemphasized.",
    "I.C.18.a": "Use of symptom codes. Codes that describe symptoms and signs are acceptable for reporting purposes "
                "when a related definitive diagnosis has not been established (confirmed) by the provider.",
    "I.C.18.b": "Use of a symptom code with a definitive diagnosis code. Codes for signs and symptoms may be reported "
                "in addition to a related definitive diagnosis when the sign or symptom is not routinely associated "
                "with that diagnosis ... Signs or symptoms that are associated routinely with a disease process "
                "should not be assigned as additional codes, unless otherwise instructed by the classification.",
    "IV.D": "Codes that describe symptoms and signs. Codes that describe symptoms and signs, as opposed to diagnoses, "
            "are acceptable for reporting purposes when a diagnosis has not been established (confirmed) by the "
            "provider.",
    "IV.H": "Uncertain diagnosis. Do not code diagnoses documented as “probable”, “suspected,” "
            "“questionable,” “rule out,” “compatible with,” “consistent with,” or "
            "“working diagnosis” or other similar terms indicating uncertainty. Rather, code the condition(s) "
            "to the highest degree of certainty for that encounter/visit, such as symptoms, signs, abnormal test "
            "results, or other reason for the visit.",
    "IV.J": "Code all documented conditions that coexist. Code all documented conditions that coexist at the time of "
            "the encounter/visit and that require or affect patient care, treatment or management. Do not code "
            "conditions that were previously treated and no longer exist. However, history codes (categories "
            "Z80-Z87) may be used as secondary codes if the historical condition or family history has an impact on "
            "current care or influences treatment.",
}
EDITION = "ICD-10-CM Official Guidelines for Coding and Reporting FY 2026 (effective October 1, 2025)"
