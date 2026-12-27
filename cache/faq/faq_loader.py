import json
from pathlib import Path


FAQ_FILE = Path(__file__).parent / "faq_database.json"


def load_faqs():

    if not FAQ_FILE.exists():
        raise FileNotFoundError(
            f"FAQ database not found: {FAQ_FILE}"
        )

    with open(FAQ_FILE, "r", encoding="utf-8") as file:
        faqs = json.load(file)

    if not isinstance(faqs, list):
        raise ValueError("FAQ database must contain a list.")

    for faq in faqs:
        required_fields = [
            "faq_id",
            "question",
            "alternative_questions",
            "answer",
            "cache_disposition"
        ]

        for field in required_fields:
            if field not in faq:
                raise ValueError(
                    f"Missing field '{field}' in FAQ: "
                    f"{faq.get('faq_id', 'UNKNOWN')}"
                )

        if faq["cache_disposition"] != "STATIC_FAQ_CACHE":
            raise ValueError(
                f"Non-static FAQ found: {faq['faq_id']}"
            )

    return faqs


if __name__ == "__main__":
    faqs = load_faqs()

    print(f"Successfully loaded {len(faqs)} FAQs")

    for faq in faqs:
        print(f"{faq['faq_id']}: {faq['question']}")