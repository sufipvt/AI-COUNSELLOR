"""College matching and fact building, with a fake directory (no network)."""

import app.college_api as api

DIRECTORY = [
    {"slug": "aiims-new-delhi", "name": "All India Institute of Medical Sciences, New Delhi", "shortName": "AIIMS New Delhi", "city": "New Delhi", "kind": "INDIA"},
    {"slug": "aiims-jodhpur", "name": "All India Institute of Medical Sciences, Jodhpur", "shortName": "AIIMS Jodhpur", "city": "Jodhpur", "kind": "INDIA"},
    {"slug": "gmc-nagpur", "name": "Government Medical College, Nagpur", "shortName": None, "city": "Nagpur", "kind": "INDIA"},
    {"slug": "igmc-nagpur", "name": "Indira Gandhi Government Medical College, Nagpur", "shortName": "IGGMC", "city": "Nagpur", "kind": "INDIA"},
    {"slug": "kgmu-lucknow", "name": "King George's Medical University", "shortName": "KGMU", "city": "Lucknow", "kind": "INDIA"},
    {"slug": "kazan-federal-university", "name": "Kazan Federal University", "shortName": None, "city": "Kazan", "kind": "ABROAD"},
    {"slug": "kazan-state-medical-university", "name": "Kazan State Medical University", "shortName": None, "city": "Kazan", "kind": "ABROAD"},
]


def setup_function():
    api._directory["items"] = DIRECTORY
    api._directory["loaded_at"] = 9e12


def slug(question):
    college, candidates = api.resolve_college(question)
    return college["slug"] if college else [c["slug"] for c in candidates]


def test_short_name_and_acronym_with_city():
    assert slug("What is the fee at AIIMS Delhi?") == "aiims-new-delhi"
    assert slug("aiims jodhpur closing rank") == "aiims-jodhpur"
    assert slug("How many seats in KGMU?") == "kgmu-lucknow"


def test_full_name_beats_longer_name_in_same_city():
    assert slug("Government Medical College Nagpur fees") == "gmc-nagpur"
    assert slug("Indira Gandhi Government Medical College Nagpur seats") == "igmc-nagpur"


def test_partial_names():
    assert slug("Is Kazan Federal University listed in WDOMS?") == "kazan-federal-university"
    assert slug("kazan state medical fees") == "kazan-state-medical-university"


def test_ambiguous_asks_which_one():
    result = slug("What is the fee of AIIMS?")
    assert isinstance(result, list) and set(result) == {"aiims-new-delhi", "aiims-jodhpur"}


def test_unknown_college():
    assert slug("What is the fee at Hogwarts?") == []


def test_fetch_college_data_india_fees(monkeypatch):
    college = {
        "slug": "gmc-nagpur", "kind": "INDIA", "name": "Government Medical College, Nagpur", "city": "Nagpur",
        "state": {"name": "Maharashtra"}, "country": None, "detailLevel": "FULL", "courseLengthMonths": 54,
        "fee": {"total": 450000, "currency": "INR", "rateToInr": 1, "totalInr": 450000, "rateAsOf": None, "checkedAt": "2026-11-20T00:00:00Z"},
        "india": {"nmcRecognised": True, "mbbsSeats": 250, "hospital": {}}, "abroad": None,
        "nmc": {"alert": "NONE", "notices": [], "checkedAt": "2026-11-20T00:00:00Z"},
        "dataCheckedAt": "2026-11-20T00:00:00Z", "closingRanksSummary": None,
    }
    monkeypatch.setattr(api, "_get", lambda path, params=None: {"college": college})
    result = api.fetch_college_data("gmc-nagpur", "FEES")
    assert result["college_id"] == "gmc-nagpur"
    assert result["data_category"] == "FEES"
    assert result["data"]["Fee"]["Whole course fee in rupees"] == "INR 450,000"
    assert result["data"]["College page"].endswith("/colleges/gmc-nagpur")
    assert result["data"]["NMC alert"] == "No NMC alert"


def test_readable_has_no_codes():
    out = api.readable({"nmc_2021_rule_by_rule": {"internship ok": False, "taught in English": True},
                        "meets_nmc_2021_rules": "DOES_NOT_MEET", "seats": None, "wording_rule": "x"})
    text = str(out)
    for raw in ("_", "False", "True", "None", "DOES_NOT_MEET", "wording"):
        assert raw not in text


def test_fetch_college_data_missing(monkeypatch):
    monkeypatch.setattr(api, "_get", lambda path, params=None: None)
    assert api.fetch_college_data("nope", "FEES") is None
