# Live college data from the MBBS Path Finder website API.
#
#   GET /colleges                     the directory (only colleges staff marked ready)
#   GET /colleges/{slug}              one college page
#   GET /colleges/{slug}/closing-ranks past closing ranks of an Indian college
#
# COLLEGE_API_URL is the API's address. On the VPS, next to the website's containers,
# use http://api:4000 (inside the Docker network). Anywhere else, https://api.mbbspathfinder.com.

import os
import re
import threading
import time

import httpx
from dotenv import load_dotenv

load_dotenv()

COLLEGE_API_URL = os.getenv("COLLEGE_API_URL", "https://api.mbbspathfinder.com").rstrip("/")
SITE_URL = os.getenv("SITE_URL", "https://mbbspathfinder.com").rstrip("/")
DIRECTORY_TTL = int(os.getenv("COLLEGE_DIRECTORY_TTL", "1800"))

SOURCE_NAME = "MBBS Path Finder college database"

_client = httpx.Client(
    base_url=COLLEGE_API_URL,
    timeout=httpx.Timeout(10.0, connect=5.0),
    headers={"Accept": "application/json", "User-Agent": "brightpath-counsellor/1.0"},
)


def _get(path, params=None):
    """GET a JSON body; None on 404; raises on any other failure."""
    response = _client.get(path, params=params)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


# ---------------------------------------------------------------------------
# 1. The directory, cached in memory
# ---------------------------------------------------------------------------

_directory = {"items": [], "loaded_at": 0.0}
_directory_lock = threading.Lock()


def list_colleges(force=False):
    """Every listed college as a directory card. Cached for DIRECTORY_TTL seconds."""
    with _directory_lock:
        fresh = time.time() - _directory["loaded_at"] < DIRECTORY_TTL
        if _directory["items"] and fresh and not force:
            return _directory["items"]

        items = []
        page = 1
        while page <= 60:
            body = _get("/colleges/", {"page": page, "pageSize": 50})
            if not body:
                break
            items.extend(body.get("items", []))
            if page >= int(body.get("totalPages") or 1):
                break
            page += 1

        if items or not _directory["items"]:
            _directory["items"] = items
            _directory["loaded_at"] = time.time()
        return _directory["items"]


# ---------------------------------------------------------------------------
# 2. Finding the college a question is about
# ---------------------------------------------------------------------------

# Words that appear in most college names, so they say nothing about which college is meant.
GENERIC_WORDS = {
    "the", "of", "and", "for", "in", "at", "a", "an",
    "college", "colleges", "medical", "medicine", "university", "institute", "institution",
    "sciences", "science", "health", "hospital", "research", "centre", "center", "academy",
    "government", "govt", "gov", "state", "national", "federal", "faculty", "school",
    "mbbs", "fee", "fees", "seat", "seats", "rank", "ranks", "cutoff", "what", "is",
    "how", "much", "does", "do", "cost", "about", "tell", "me", "nmc", "neet",
}

_ABBREVIATIONS = {"govt": "government", "inst": "institute", "univ": "university", "med": "medical", "&": " and "}


def normalize(text):
    text = (text or "").lower().replace("&", " and ")
    # Dotted initials become one word: "A.C.P.M." -> "acpm", "Dr. R.M.L." -> "dr rml".
    text = re.sub(r"\b((?:[a-z]\.\s?){2,})", lambda m: m.group(1).replace(".", "").replace(" ", "") + " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    words = [_ABBREVIATIONS.get(w, w) for w in text.split()]
    return " ".join(words)


def _distinctive(words):
    return [w for w in words if w not in GENERIC_WORDS and len(w) > 1]


SMALL_WORDS = {"of", "and", "the", "for", "in"}


def _acronym(name):
    """'All India Institute of Medical Sciences' -> 'aiims'."""
    words = [w for w in normalize(name).split() if w not in SMALL_WORDS]
    return "".join(w[0] for w in words) if len(words) >= 3 else ""


def _aliases(college):
    """The ways a student may write this college's name."""
    name = college.get("name") or ""
    plain = re.sub(r"\([^)]*\)", " ", name)
    aliases = {name, plain, plain.split(",")[0], college.get("shortName") or ""}
    # "Armed Forces Medical College (AFMC)" -> "AFMC"
    aliases.update(re.findall(r"\(([^)]{3,})\)", name))
    return [a for a in (normalize(a) for a in aliases) if a]


def _words(college):
    """Distinctive words of all aliases, plus the acronym of the full name."""
    words = set()
    for alias in _aliases(college):
        words.update(_distinctive(alias.split()))
    acronym = _acronym(re.sub(r"\([^)]*\)", " ", college.get("name") or "").split(",")[0])
    if acronym:
        words.add(acronym)
    return words


_word_counts = {"for": None, "counts": {}}


def _document_frequency(colleges):
    """How many colleges use each distinctive word (rare words identify a college)."""
    if _word_counts["for"] is not colleges:
        counts = {}
        for college in colleges:
            for word in _words(college):
                counts[word] = counts.get(word, 0) + 1
        _word_counts["for"] = colleges
        _word_counts["counts"] = counts
    return _word_counts["counts"]


RARE = 3  # a word used by at most this many colleges names the college on its own


def _score(college, question_norm, question_words, df):
    """How strongly the question names this college. 0 = not at all."""
    city = normalize(college.get("city"))
    city_words = set(_distinctive(city.split()))
    # Place names inside a college's name ("AIIMS Bhopal", "...University of Russia") do not name it on their own.
    place_words = set(city_words)
    for ref in (college.get("state"), college.get("country")):
        if ref and ref.get("name"):
            place_words.update(normalize(ref["name"]).split())

    best = 0.0

    for alias in _aliases(college):
        alias_words = alias.split()
        distinctive = set(_distinctive(alias_words))
        if not distinctive:
            continue  # e.g. "Medical College": says nothing on its own
        is_abbreviation = len(alias_words) == 1 and len(alias) <= 5

        # The whole name (or short name, or abbreviation) is written in the question.
        if len(alias) >= 3 and f" {alias} " in f" {question_norm} ":
            # A bare abbreviation ("GMC") is weaker than a full name: several colleges may use it.
            best = max(best, 7.0 if len(alias) <= 5 else 10.0 + len(alias) / 10)

        hits = distinctive & question_words
        if not hits or is_abbreviation:
            continue
        rare_hit = any(df.get(w, 0) <= RARE and len(w) >= 3 and w not in place_words for w in hits)
        # Every word of the name the question repeats (generic ones too) breaks ties,
        # e.g. "Kazan State Medical" vs "Kazan Federal".
        all_words = {w for w in alias_words if w not in SMALL_WORDS}
        overlap = len(all_words & question_words) / len(all_words)
        # Most of the name, starting with its first word ("Goa Medical College").
        most_of_name = overlap >= 0.75 and alias_words[0] in question_words
        if len(hits) >= 2 or rare_hit or most_of_name:
            share = len(hits) / len(distinctive)
            best = max(best, 5.0 * share + len(hits) + 3.0 * overlap)

    # An acronym of the full name: "JLNMC" when it is rare, "GMC Nagpur" with the city.
    acronym = _acronym(re.sub(r"\([^)]*\)", " ", college.get("name") or "").split(",")[0])
    if acronym and acronym in question_words:
        if city_words & question_words:
            best = max(best, 8.0)
        elif df.get(acronym, 0) <= RARE:
            best = max(best, 6.0)

    # The city lifts a name match (e.g. "Government Medical College Nagpur").
    if best and city_words & question_words:
        best += 1.5

    return best


def resolve_college(question):
    """
    Find the college a question names.

    Returns (college_card, candidates):
      - (card, [])          one clear match
      - (None, [cards...])  several colleges fit: ask which one (all of them, best first)
      - (None, [])          no college found
    """
    colleges = list_colleges()
    df = _document_frequency(colleges)
    question_norm = normalize(question)
    question_words = set(question_norm.split())

    scored = []
    for college in colleges:
        score = _score(college, question_norm, question_words, df)
        if score >= 3.0:
            scored.append((score, college))

    if scored:
        scored.sort(key=lambda pair: pair[0], reverse=True)
        top_score = scored[0][0]
        tied = [college for score, college in scored if top_score - score < 0.75]
        if len(tied) == 1:
            return tied[0], []
        return None, tied

    # A common name word such as "AIIMS" or "JIPMER": list the colleges that use it.
    for word in sorted(question_words, key=lambda w: df.get(w, 0)):
        if word in GENERIC_WORDS or len(word) < 3 or not (2 <= df.get(word, 0) <= 40):
            continue
        matches = [c for c in colleges if word in _words(c)]
        # Only a word that is part of college names, not a city or state everyone shares.
        if matches and not all(word in normalize(c.get("city")).split() for c in matches):
            return None, matches

    return None, []


# ---------------------------------------------------------------------------
# 3. One college's facts, cut down to what the question asks
# ---------------------------------------------------------------------------

def _date(value):
    return value[:10] if isinstance(value, str) else value


def _rupees(value):
    if value is None:
        return None
    return f"INR {value:,}"


def _place(college):
    parts = [college.get("city")]
    if college.get("state"):
        parts.append(college["state"].get("name"))
    if college.get("country"):
        parts.append(college["country"].get("name"))
    return ", ".join(p for p in parts if p)


def _fee(college):
    fee = college.get("fee")
    if not fee:
        return None
    out = {
        "whole_course_fee": f"{fee['currency']} {fee['total']:,.0f}",
        "whole_course_fee_in_rupees": _rupees(fee.get("totalInr")),
        "note": "One figure for the full course (tuition + hostel + other), not per year.",
        "checked_on": _date(fee.get("checkedAt")),
    }
    if fee.get("currency") != "INR" and fee.get("rateAsOf"):
        out["exchange_rate_used"] = f"1 {fee['currency']} = INR {fee['rateToInr']} (rate of {fee['rateAsOf']})"
    if college.get("courseLengthMonths"):
        out["course_length_months"] = college["courseLengthMonths"]
    return out


def _seats(college):
    india = college.get("india") or {}
    abroad = college.get("abroad") or {}
    if college["kind"] == "INDIA":
        return {"mbbs_seats": india.get("mbbsSeats")}
    return {"seats_for_indian_students": abroad.get("seatsForIndians"), "intake_months": abroad.get("intakeMonths") or None}


def _recognition(college):
    out = {}
    if college["kind"] == "INDIA":
        india = college.get("india") or {}
        recognised = india.get("nmcRecognised")
        out["recognised_by_nmc"] = None if recognised is None else ("Yes" if recognised else "No")
        out["recognition_checked_on"] = _date(india.get("nmcRecognitionCheckedAt"))
    else:
        abroad = college.get("abroad") or {}
        wdoms = abroad.get("wdoms") or {}
        rules = abroad.get("nmc2021") or {}
        out["listed_in_wdoms"] = wdoms.get("status")
        out["wdoms_checked_on"] = _date(wdoms.get("checkedAt"))
        out["meets_nmc_2021_rules"] = rules.get("status")
        out["nmc_2021_rule_by_rule"] = {
            "course is long enough (at least 54 months)": rules.get("lengthOk"),
            "taught in English": rules.get("englishOk"),
            "internship of at least 12 months at the same college": rules.get("internshipOk"),
        }
        out["nmc_2021_checked_on"] = _date(rules.get("checkedAt"))
        out["wording_rule"] = "A foreign college is never called 'NMC approved'. Say 'Listed in WDOMS' / 'Meets NMC 2021 rules'."
    return out


def _nmc_alert(college):
    nmc = college.get("nmc") or {}
    return {
        "nmc_alert": nmc.get("alert"),
        "active_nmc_notices": [
            {"title": n["title"], "severity": n["severity"], "published": _date(n["publishedAt"]), "url": n["url"]}
            for n in (nmc.get("notices") or [])[:3]
        ],
        "nmc_checked_on": _date(nmc.get("checkedAt")),
    }


def _closing_ranks(college):
    summary = college.get("closingRanksSummary")
    if college["kind"] != "INDIA" or not summary:
        return {"closing_ranks": "No closing ranks on file for this college."}

    body = _get(f"/colleges/{college['slug']}/closing-ranks", {"year": summary["latestYear"]}) or {}
    rows = body.get("rows") or []

    compact = []
    for row in rows:
        if row.get("isPwd"):
            continue
        compact.append({
            "year": row["year"],
            "counselling": row["counsellingBody"]["code"],
            "quota": row.get("quotaLabel") or row["quota"],
            "category": row["categoryLabel"],
            "round": row["round"],
            "closing_all_india_rank": row["closingRank"],
            "closing_neet_score": row.get("closingScore"),
        })
        if len(compact) >= 40:
            break

    return {
        "closing_ranks_year": summary["latestYear"],
        "closing_ranks": compact or "No closing ranks on file for this college.",
        "what_a_closing_rank_means": body.get("definition"),
        "disclaimer": ((body.get("meta") or {}).get("disclaimer") or {}).get("text"),
        "checked_on": _date(body.get("lastCheckedAt")),
    }


def _general(college):
    out = {
        "ownership": college.get("ownership"),
        "established": college.get("establishedYear"),
        "details_checked_by_staff": "Yes" if college.get("detailLevel") == "FULL" else "Not yet (basic listing only)",
        "fee": _fee(college),
        **_seats(college),
        **_recognition(college),
    }
    if college["kind"] == "INDIA":
        india = college.get("india") or {}
        hospital = india.get("hospital") or {}
        out["hospital"] = {"name": hospital.get("name"), "beds": hospital.get("beds")}
        bond = india.get("serviceBond")
        if bond is not None:
            out["service_bond"] = "No service bond" if bond["years"] == 0 else f"{bond['years']} years, penalty {_rupees(bond.get('penaltyInr')) or 'not recorded'}"
        out["internship_stipend_per_month"] = _rupees(india.get("stipendInr"))
        out["domicile_rule"] = india.get("domicileRule")
        if college.get("closingRanksSummary"):
            out["closing_ranks_on_file_for"] = college["closingRanksSummary"]["latestYear"]
    else:
        abroad = college.get("abroad") or {}
        out["teaching_language"] = abroad.get("teachingLanguage")
        out["language_note"] = abroad.get("languageNote")
        out["internship_months"] = abroad.get("internshipMonths")
        out["eligibility"] = abroad.get("eligibility")
        out["documents_needed"] = abroad.get("documents") or None
    if college.get("description"):
        out["about"] = college["description"][:900]
    if college.get("faqs"):
        out["college_faqs"] = college["faqs"][:4]
    return out


# Database codes written the way a student would say them.
READABLE_VALUES = {
    "LISTED": "Listed", "NOT_LISTED": "Not listed", "UNKNOWN": "Not recorded",
    "MEETS": "Meets the rules", "DOES_NOT_MEET": "Does not meet the rules",
    "NONE": "No NMC alert", "ADVISORY": "NMC advisory", "WARNING": "NMC warning",
    "GOVERNMENT": "Government", "PRIVATE": "Private", "DEEMED": "Deemed university", "TRUST": "Trust",
    "STATE": "State quota", "ALL_INDIA": "All India quota",
    "ROUND_1": "Round 1", "ROUND_2": "Round 2", "ROUND_3": "Round 3", "MOP_UP": "Mop-up round",
    "STRAY": "Stray vacancy round",
}


def _label(key):
    words = str(key).replace("_", " ").split()
    words = [{"nmc": "NMC", "wdoms": "WDOMS", "mbbs": "MBBS", "neet": "NEET", "faqs": "FAQs"}.get(w.lower(), w) for w in words]
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def readable(value):
    """Plain words for the answer writer: no snake_case names, true/false or codes."""
    if isinstance(value, dict):
        return {
            _label(key): readable(item)
            for key, item in value.items()
            if key != "wording_rule"
        }
    if isinstance(value, list):
        return [readable(item) for item in value]
    if value is True:
        return "Yes"
    if value is False:
        return "No"
    if value is None:
        return "Not recorded"
    if isinstance(value, str):
        return READABLE_VALUES.get(value, value)
    return value


CATEGORY_BUILDERS = {
    "FEES": lambda c: {"fee": _fee(c) or "Fee not on file yet."},
    "SEATS": _seats,
    "RANKING": _closing_ranks,
    "RECOGNITION": _recognition,
    "GENERAL": _general,
}


def fetch_college_data(college_id, data_category):
    """
    Facts about one college for one category (FEES, SEATS, RANKING, RECOGNITION, GENERAL).
    `college_id` is the college's slug. Returns None when the college has no public page.
    """
    data_category = data_category.upper()
    body = _get(f"/colleges/{college_id}")
    if not body or not body.get("college"):
        return None
    college = body["college"]

    builder = CATEGORY_BUILDERS.get(data_category, _general)
    data = builder(college)

    # Every answer carries the identity, the page link and the NMC alert state.
    data = {
        "college": college["name"],
        "type": "Indian college" if college["kind"] == "INDIA" else "Foreign college",
        "place": _place(college),
        **data,
        **_nmc_alert(college),
        "college_page": f"{SITE_URL}/colleges/{college['slug']}",
        "data_last_checked": _date(college.get("dataCheckedAt")),
    }

    return {
        "college_id": college["slug"],
        "college_name": college["name"],
        "data_category": data_category,
        "data": readable(data),
        "source": SOURCE_NAME,
        "page_url": f"{SITE_URL}/colleges/{college['slug']}",
        "retrieved_at": time.strftime("%Y-%m-%d"),
    }
