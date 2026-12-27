from app.graph import counsellor


TEST_SCENARIOS = [
    {
        "name": "General FAQ",
        "question": "What does MBBS abroad mean?",
        "expected_route": "general"
    },
    {
        "name": "General FAQ - Cache Miss",
        "question": "Explain the meaning of studying medicine overseas.",
        "expected_route": "general"
    },
    {
        "name": "College Fees",
        "question": "What are the annual tuition fees of Test Medical University?",
        "expected_route": "data"
    },
    {
        "name": "College Fees - Cache Hit",
        "question": "How much is the tuition cost at Test Medical University?",
        "expected_route": "data"
    },
    {
        "name": "FMGL Regulations",
        "question": "What are the FMGL regulations for Indian students?",
        "expected_route": "rules"
    },
    {
        "name": "Off-topic Question",
        "question": "What is the weather in Dubai today?",
        "expected_route": "off_topic"
    }
]


def run_scenario(scenario):

    print("\n" + "=" * 70)
    print("SCENARIO:", scenario["name"])
    print("QUESTION:", scenario["question"])
    print("=" * 70)

    try:
        result = counsellor.invoke({
            "question": scenario["question"]
        })

        print("Route:", result["route"])
        print("Expected Route:", scenario["expected_route"])

        print("Route Check:",
              "PASS" if result["route"] == scenario["expected_route"]
              else "FAIL")

        print("Cache Type:", result["cache_type"])
        print("Cache Hit:", result["cache_hit"])
        print("Evidence Found:", result["evidence_found"])
        print("Handoff Required:", result["handoff_required"])
        print("Handoff Reason:", result["handoff_reason"])
        print("College ID:", result["college_id"])
        print("Data Category:", result["data_category"])
        print("Source:", result["source"])

        print("\nFINAL ANSWER:")
        print(result["answer"])

        return result

    except Exception as error:

        print("\nSCENARIO FAILED:")
        print(type(error).__name__, error)

        return None


def main():

    results = []

    for scenario in TEST_SCENARIOS:

        result = run_scenario(scenario)

        results.append({
            "name": scenario["name"],
            "result": result
        })

    print("\n\n" + "#" * 70)
    print("LANGGRAPH INTEGRATION TEST SUMMARY")
    print("#" * 70)

    for item in results:

        result = item["result"]

        if result is None:
            status = "ERROR"

        elif result["route"] != next(
            s["expected_route"]
            for s in TEST_SCENARIOS
            if s["name"] == item["name"]
        ):
            status = "ROUTE FAILURE"

        else:
            status = "EXECUTED - REVIEW OUTPUT"

        print(f"{item['name']}: {status}")


if __name__ == "__main__":
    main()