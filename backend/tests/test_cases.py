from fastapi.testclient import TestClient


def test_case_and_evidence_lifecycle(client: TestClient, register_and_login) -> None:
    auth = register_and_login("detective_case_test")
    headers = auth["headers"]

    create_response = client.post(
        "/api/cases",
        headers=headers,
        json={
            "id": "CASE-101",
            "title": "Blackwood Manor Telemetry Audit",
            "description": "Cross-reference access badges against server logs.",
            "difficulty": "High",
            "status": "Active",
        },
    )
    assert create_response.status_code == 201
    created = create_response.json()
    assert created["id"] == "CASE-101"
    assert created["title"] == "Blackwood Manor Telemetry Audit"
    assert created["owner_id"] == auth["user"]["id"]

    list_response = client.get("/api/cases", headers=headers)
    assert list_response.status_code == 200
    assert list_response.json()["total"] == 1
    assert len(list_response.json()["items"]) == 1

    ev_response = client.post(
        "/api/cases/CASE-101/evidence",
        headers=headers,
        json={
            "id": "EV-101",
            "file_name": "Badge_Log.csv",
            "file_type": "CSV",
            "source_category": "CSV Access Log",
            "verification_status": "Verified",
            "summary": "Badge 409 scanned at North Archive door.",
            "suspect": "Julian Mercer",
            "location": "North Archive",
            "extracted_claims": [
                {"text": "Badge 409 opened door at 21:08Z", "citation": "Row 14"}
            ],
        },
    )
    assert ev_response.status_code == 201
    assert ev_response.json()["id"] == "EV-101"

    missing_response = client.get("/api/cases/CASE-999", headers=headers)
    assert missing_response.status_code == 404
    assert missing_response.json()["code"] == "CASE_NOT_FOUND"
