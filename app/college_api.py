# Mock College API
# Replace this with the actual website API integration later.

MOCK_COLLEGES = {
    "test_college_001": {
        "college_name": "Test Medical University",
        "fees": {
            "annual_tuition_fee": 5000,
            "currency": "USD"
        },
        "seats": {
            "total_seats": 150
        },
        "ranking": {
            "ranking": "Not available"
        },
        "recognition": {
            "status": "Not verified"
        }
    }
}


def fetch_college_data(college_id, data_category):

    college = MOCK_COLLEGES.get(college_id)

    if not college:
        return None

    category_data = college.get(data_category.lower())

    if not category_data:
        return None

    return {
        "college_id": college_id,
        "college_name": college["college_name"],
        "data_category": data_category.upper(),
        "data": category_data,
        "source": "SIMULATED_API",
        "retrieved_at": None
    }