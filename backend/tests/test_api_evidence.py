from fastapi.testclient import TestClient


def test_evidence_multi_upload_validation_download_content_and_delete(
    client: TestClient,
    register_and_login,
) -> None:
    user_a = register_and_login("ev_owner")
    user_b = register_and_login("ev_other")

    client.post(
        "/api/cases",
        headers=user_a["headers"],
        json={"id": "CASE-EV", "title": "Evidence Upload Case"},
    )

    # Reject disallowed file extension (.exe -> 415)
    bad_ext = client.post(
        "/api/cases/CASE-EV/evidence/upload",
        headers=user_a["headers"],
        files=[("files", ("malware.exe", b"MZ...", "application/octet-stream"))],
    )
    assert bad_ext.status_code == 415
    assert bad_ext.json()["code"] == "UNSUPPORTED_FILE_TYPE"

    # Reject empty file (400)
    empty_file = client.post(
        "/api/cases/CASE-EV/evidence/upload",
        headers=user_a["headers"],
        files=[("files", ("empty.txt", b"", "text/plain"))],
    )
    assert empty_file.status_code == 400
    assert empty_file.json()["code"] == "EMPTY_FILE"

    # Reject oversized file (> MAX_UPLOAD_BYTES=1MB in test fixture -> 413)
    oversized = client.post(
        "/api/cases/CASE-EV/evidence/upload",
        headers=user_a["headers"],
        files=[("files", ("huge.txt", b"A" * (1024 * 1024 + 10), "text/plain"))],
    )
    assert oversized.status_code == 413
    assert oversized.json()["code"] == "FILE_TOO_LARGE"

    # Upload multiple valid files in one request
    upload_res = client.post(
        "/api/cases/CASE-EV/evidence/upload",
        headers=user_a["headers"],
        data={"source_category": "Access Log", "suspect": "Julian Mercer", "location": "North Archive"},
        files=[
            ("files", ("../../evil_path/badge_log.csv", b"ts,badge\n21:08Z,409\n", "text/csv")),
            ("files", ("witness_notes.txt", b"Subject stayed in Conservatory.\n", "text/plain")),
        ],
    )
    assert upload_res.status_code == 201
    batch = upload_res.json()
    assert batch["ai_extraction_status"] == "PENDING_AI_ENGINE"
    assert len(batch["uploaded"]) == 2
    ev1_id = batch["uploaded"][0]["id"]
    # Path traversal stripped
    assert batch["uploaded"][0]["file_name"] == "badge_log.csv"
    assert batch["uploaded"][0]["epistemic_category"] == "ORIGINAL_SOURCE"

    # Duplicate content hash rejected (409)
    dup_res = client.post(
        "/api/cases/CASE-EV/evidence/upload",
        headers=user_a["headers"],
        files=[("files", ("badge_log_copy.csv", b"ts,badge\n21:08Z,409\n", "text/csv"))],
    )
    assert dup_res.status_code == 409

    # List & filter
    listed = client.get(
        "/api/cases/CASE-EV/evidence?file_type=CSV&page=1&page_size=10",
        headers=user_a["headers"],
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == ev1_id

    # Unauthorized user blocked
    assert (
        client.get(f"/api/cases/CASE-EV/evidence/{ev1_id}", headers=user_b["headers"]).status_code
        == 403
    )

    # Get details
    detail = client.get(f"/api/cases/CASE-EV/evidence/{ev1_id}", headers=user_a["headers"])
    assert detail.status_code == 200
    assert detail.json()["source_sha256"] is not None

    # View extracted content (no fake AI claims; explicit PENDING_AI_ENGINE)
    content = client.get(
        f"/api/cases/CASE-EV/evidence/{ev1_id}/content", headers=user_a["headers"]
    )
    assert content.status_code == 200
    content_json = content.json()
    assert content_json["ai_extraction_status"] == "PENDING_AI_ENGINE"
    assert content_json["raw_lines"] == ["ts,badge", "21:08Z,409"]
    assert content_json["claims"] == []

    # Download original evidence
    download = client.get(
        f"/api/cases/CASE-EV/evidence/{ev1_id}/download", headers=user_a["headers"]
    )
    assert download.status_code == 200
    assert "attachment;" in download.headers["content-disposition"]
    assert download.content == b"ts,badge\n21:08Z,409\n"

    # Soft delete
    del_res = client.delete(
        f"/api/cases/CASE-EV/evidence/{ev1_id}", headers=user_a["headers"]
    )
    assert del_res.status_code == 204
    assert (
        client.get(f"/api/cases/CASE-EV/evidence/{ev1_id}", headers=user_a["headers"]).status_code
        == 404
    )
