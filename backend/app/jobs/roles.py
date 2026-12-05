"""Role type and level for a posting, from its title (and department when the title is vague).

Rules are keyword lists checked in order; the first match wins. Most titles state no level:
those are "mid" (mid-level or not stated), the safe default.
"""

import re

ROLE_TYPES = {
    "software": "Software engineering",
    "data": "Data & AI",
    "infra": "Infrastructure & security",
    "hardware": "Hardware & other engineering",
    "product": "Product",
    "design": "Design",
    "sales": "Sales & customer",
    "marketing": "Marketing",
    "business": "Business & operations",
    "other": "Other",
}

LEVELS = {
    "intern": "Internship",
    "entry": "Entry level",
    "mid": "Mid-level / not stated",
    "senior": "Senior",
    "lead": "Manager & above",
}


def _rx(*words: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(words) + r")\b", re.IGNORECASE)


# Order matters: earlier types win ("Data Engineer" is data, "Security Engineer" is infra,
# "Solutions Engineer" is sales, "Design Engineer" is hardware).
_TYPE_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("infra", _rx(r"data cent(?:er|re)\w*")),
    ("business", _rx(r"recruit\w*", r"compensation", r"benefits", r"talent acquisition", r"talent partner", r"people partner", r"hr business partner",
                     r"sourcer")),
    ("software", _rx(r"member of technical staff", r"technical staff")),
    ("product", _rx(r"product manager", r"product owner", r"head of product", r"product lead")),
    ("hardware", _rx(r"production (?:supervisor|technician|associate|operator|manager|lead)", r"supervisor")),
    ("sales", _rx(r"solutions? (?:engineer|architect|consultant)", r"sales engineer", r"pre-?sales",
                  r"forward deployed", r"customer success", r"technical account manager",
                  r"support engineer", r"implementation \w+", r"representative", r"account development")),
    ("data", _rx(r"data", r"machine learning", r"ml", r"ai", r"llm", r"research scientist", r"applied scientist",
                 r"scientist", r"analytics", r"analyst", r"statistician", r"quant\w*", r"bi")),
    ("infra", _rx(r"security", r"devops", r"devsecops", r"sre", r"site reliability", r"infrastructure", r"platform engineer",
                  r"cloud (?:engineer|architect)", r"network (?:engineer|administrator)", r"systems? administrator",
                  r"database administrator", r"dba", r"it support", r"it (?:engineer|administrator|specialist)",
                  r"production engineer", r"reliability", r"kubernetes", r"cyber\w*")),
    ("hardware", _rx(r"mechanical", r"electrical", r"hardware", r"manufacturing", r"propulsion", r"structural", r"avionics",
                     r"rf", r"firmware", r"embedded", r"test engineer", r"quality engineer", r"chemical", r"civil",
                     r"materials", r"process engineer", r"design engineer", r"thermal", r"optical", r"photonics",
                     r"asic", r"fpga", r"silicon", r"chip", r"packaging", r"technician", r"machinist", r"welder",
                     r"aerospace", r"robotics", r"power", r"battery", r"satellite", r"launch")),
    ("software", _rx(r"software", r"developer", r"frontend", r"front-end", r"front end", r"backend", r"back-end",
                     r"back end", r"full[- ]?stack", r"mobile", r"ios", r"android", r"web", r"engineer", r"engineering",
                     r"programmer", r"sdet", r"qa")),
    ("design", _rx(r"designer", r"design", r"ux", r"ui", r"user research(?:er)?", r"creative")),
    ("product", _rx(r"product manager", r"product owner", r"product lead", r"head of product", r"product management",
                    r"product operations", r"technical program manager", r"product")),
    ("marketing", _rx(r"marketing", r"growth", r"brand", r"content", r"communications?", r"pr", r"seo",
                      r"social media", r"community", r"events?", r"copywriter", r"demand gen\w*")),
    ("sales", _rx(r"sales", r"account executive", r"account manager", r"account director", r"business development",
                  r"bdr", r"sdr", r"partnerships?", r"customer", r"client", r"support", r"go[- ]to[- ]market", r"gtm",
                  r"revenue", r"relationship manager")),
    ("business", _rx(r"finance", r"financial", r"accounting", r"accountant", r"controller", r"legal", r"counsel",
                     r"lawyer", r"paralegal", r"people", r"hr", r"human resources", r"recruit\w*", r"talent",
                     r"operations", r"ops", r"program manager", r"programme manager", r"project manager",
                     r"office", r"assistant", r"procurement", r"supply chain", r"logistics", r"compliance", r"risk",
                     r"payroll", r"tax", r"audit\w*", r"admin\w*", r"facilities", r"strategy", r"chief of staff", r"programme",
                     r"treasury", r"fp&a", r"policy", r"investor relations", r"workplace")),
]

_INTERN = _rx(r"intern", r"internship", r"apprentice\w*", r"placement", r"working student", r"werkstudent",
              r"co-?op", r"stagiair\w*", r"summer analyst", r"thesis")
_ENTRY = _rx(r"graduate", r"new grad", r"entry[- ]level", r"early[- ]career", r"trainee", r"junior", r"jr\.?",
             r"associate (?:software|engineer|data|product|developer|analyst|consultant|designer)")
# People leadership only: an individual "Product Manager" or "Account Manager" isn't managing a team.
_LEAD = _rx(r"director", r"head of", r"vp", r"svp", r"evp", r"vice president", r"chief(?! of staff)", r"c[tefo]o",
            r"president", r"general manager", r"(?:engineering|people|team|group|site|country|regional|area) manager",
            r"manager of", r"managing director", r"supervisor")
_SENIOR = _rx(r"senior", r"sr\.?", r"staff", r"principal", r"distinguished", r"fellow", r"lead", r"expert",
              r"specialist ii+", r"iii", r"iv", r"l[5-9]")
_MANAGER_START = re.compile(r"^\s*manager\b", re.IGNORECASE)  # "Manager, Customer Success"


def role_type(title: str, department: str | None = None) -> str:
    for text in (title, department or ""):
        for key, rx in _TYPE_RULES:
            if rx.search(text):
                return key
    return "other"


def level(title: str) -> str:
    if _INTERN.search(title):
        return "intern"
    if _LEAD.search(title) or _MANAGER_START.search(title):
        return "lead"
    if _SENIOR.search(title):
        return "senior"
    if _ENTRY.search(title):
        return "entry"
    return "mid"


def classify_role(title: str, department: str | None = None) -> tuple[str, str]:
    return role_type(title, department), level(title)
