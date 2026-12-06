from fastapi.testclient import TestClient


def test_case_crud_pagination_filtering_and_permissions(
    client: TestClient,
    register_and_login,
) -> None:
    user_a = register_and_login("owner_a")
    user_b = register_and_login("other_b")

    # Unauthenticated request rejected
    assert client.get("/api/cases").status_code == 401

    # Create two cases for User A
    c1 = client.post(
        "/api/cases",
        headers=user_a["headers"],
        json={
            "id": "CASE-A1",
            "title": "Harbor Ledger Audit",
            "difficulty": "Low",
            "status": "Active",
        },
    )
    assert c1.status_code == 201
    c2 = client.post(
        "/api/cases",
        headers=user_a["headers"],
        json={
            "id": "CASE-A2",
            "title": "Blackwood Manor Disappearance",
            "difficulty": "High",
            "status": "Review",
        },
    )
    assert c2.status_code == 201

    # Pagination & filtering
    paged = client.get("/api/cases?page=1&page_size=1", headers=user_a["headers"])
    assert paged.status_code == 200
    assert paged.json()["total"] == 2
    assert paged.json()["total_pages"] == 2
    assert len(paged.json()["items"]) == 1

    filtered = client.get(
        "/api/cases?status=Review&difficulty=High&search=Blackwood",
        headers=user_a["headers"],
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["id"] == "CASE-A2"

    # Case-level permission enforcement: User B cannot read, patch, or delete User A's case
    assert client.get("/api/cases/CASE-A1", headers=user_b["headers"]).status_code == 403
    assert (
        client.patch(
            "/api/cases/CASE-A1",
            headers=user_b["headers"],
            json={"title": "Hijacked Title"},
        ).status_code
        == 403
    )
    assert client.delete("/api/cases/CASE-A1", headers=user_b["headers"]).status_code == 403
    assert client.get("/api/cases", headers=user_b["headers"]).json()["total"] == 0

    # User A updates & deletes CASE-A1
    upd = client.patch(
        "/api/cases/CASE-A1",
        headers=user_a["headers"],
        json={"status": "Review", "extraction_progress": 85},
    )
    assert upd.status_code == 200
    assert upd.json()["extraction_progress"] == 85

    delete_res = client.delete("/api/cases/CASE-A1", headers=user_a["headers"])
    assert delete_res.status_code == 204
    assert client.get("/api/cases/CASE-A1", headers=user_a["headers"]).status_code == 404


def test_suspect_crud_pagination_and_permissions(
    client: TestClient,
    register_and_login,
) -> None:
    user_a = register_and_login("sus_owner")
    user_b = register_and_login("sus_intruder")

    client.post(
        "/api/cases",
        headers=user_a["headers"],
        json={"id": "CASE-SUS", "title": "Suspect Test Case"},
    )

    # Add suspects
    s1 = client.post(
        "/api/cases/CASE-SUS/suspects",
        headers=user_a["headers"],
        json={
            "id": "SUS-1",
            "case_id": "CASE-SUS",
            "name": "Julian Mercer",
            "role": "Archivist",
            "alibi_status": "Disputed",
            "risk_label": "Elevated",
        },
    )
    assert s1.status_code == 201
    s2 = client.post(
        "/api/cases/CASE-SUS/suspects",
        headers=user_a["headers"],
        json={
            "id": "SUS-2",
            "case_id": "CASE-SUS",
            "name": "Nadia Patel",
            "role": "Supervisor",
            "alibi_status": "Unverified",
            "risk_label": "Low-Moderate",
        },
    )
    assert s2.status_code == 201

    # Duplicate suspect name rejected
    dup = client.post(
        "/api/cases/CASE-SUS/suspects",
        headers=user_a["headers"],
        json={"case_id": "CASE-SUS", "name": "Julian Mercer", "role": "Archivist"},
    )
    assert dup.status_code == 409

    # Permission check
    assert (
        client.get("/api/cases/CASE-SUS/suspects", headers=user_b["headers"]).status_code
        == 403
    )

    # Filter & paginate
    filtered = client.get(
        "/api/cases/CASE-SUS/suspects?alibi_status=Disputed&search=Julian",
        headers=user_a["headers"],
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["id"] == "SUS-1"

    # Get, Update, Delete
    assert (
        client.get("/api/cases/CASE-SUS/suspects/SUS-1", headers=user_a["headers"]).status_code
        == 200
    )
    upd = client.patch(
        "/api/cases/CASE-SUS/suspects/SUS-1",
        headers=user_a["headers"],
        json={"alibi_status": "Verified", "confidence_assessment": "CCTV confirmed."},
    )
    assert upd.status_code == 200
    assert upd.json()["alibi_status"] == "Verified"

    assert (
        client.delete(
            "/api/cases/CASE-SUS/suspects/SUS-1", headers=user_a["headers"]
        ).status_code
        == 204
    )
    assert (
        client.get("/api/cases/CASE-SUS/suspects/SUS-1", headers=user_a["headers"]).status_code
        == 404
    )
