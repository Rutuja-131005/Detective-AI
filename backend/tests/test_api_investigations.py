from fastapi.testclient import TestClient


def test_investigation_session_status_history_and_pending_questions(
    client: TestClient,
    register_and_login,
) -> None:
    user_a = register_and_login("inv_owner")
    user_b = register_and_login("inv_other")

    client.post(
        "/api/cases",
        headers=user_a["headers"],
        json={"id": "CASE-INV", "title": "Investigation Engine Interface Case"},
    )

    # Start investigation
    start_res = client.post(
        "/api/cases/CASE-INV/investigations",
        headers=user_a["headers"],
        json={
            "title": "Initial Alibi Inquiry",
            "session_type": "Interactive_QA",
            "context_summary": "Checking badge vs interview logs.",
        },
    )
    assert start_res.status_code == 201
    session_id = start_res.json()["id"]

    # Check status before questions
    status_res = client.get(
        f"/api/cases/CASE-INV/investigations/{session_id}/status",
        headers=user_a["headers"],
    )
    assert status_res.status_code == 200
    assert status_res.json()["ai_engine_status"] == "PENDING_AI_ENGINE"
    assert status_res.json()["qa_count"] == 0

    # Submit investigator question (must NOT fabricate fake AI answers)
    q_res = client.post(
        f"/api/cases/CASE-INV/investigations/{session_id}/questions",
        headers=user_a["headers"],
        json={"question_text": "Does Badge 409 conflict with Julian Mercer's alibi?"},
    )
    assert q_res.status_code == 201
    q_data = q_res.json()
    assert q_data["answer_status"] == "PENDING_AI_ENGINE"
    assert q_data["ai_engine_status"] == "PENDING_AI_ENGINE"
    assert q_data["qa"]["verified_observations"] == ""
    assert q_data["qa"]["hypotheses"] == ""

    # Retrieve answers
    ans_res = client.get(
        f"/api/cases/CASE-INV/investigations/{session_id}/answers?pending_only=true",
        headers=user_a["headers"],
    )
    assert ans_res.status_code == 200
    assert ans_res.json()["total"] == 1
    assert ans_res.json()["items"][0]["answer_status"] == "PENDING_AI_ENGINE"

    # Investigation history includes Q&As and audit log
    hist_res = client.get(
        f"/api/cases/CASE-INV/investigations/{session_id}/history",
        headers=user_a["headers"],
    )
    assert hist_res.status_code == 200
    assert hist_res.json()["qas"]["total"] == 1
    assert len(hist_res.json()["audit_events"]) >= 2

    # Non-owner blocked
    assert (
        client.get(
            f"/api/cases/CASE-INV/investigations/{session_id}/status",
            headers=user_b["headers"],
        ).status_code
        == 403
    )
