from fastapi.testclient import TestClient


def test_case_and_evidence_lifecycle(client: TestClient) -> None:
    create_response = client.post(
        "/api/cases",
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

    list_response = client.get("/api/cases")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    ev_response = client.post(
        "/api/cases/CASE-101/evidence",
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

    missing_response = client.get("/api/cases/CASE-999")
    assert missing_response.status_code == 404
    assert missing_response.json()["code"] == "CASE_NOT_FOUND"
