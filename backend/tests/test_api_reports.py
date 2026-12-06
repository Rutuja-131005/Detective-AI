from fastapi.testclient import TestClient


def test_reports_generate_list_details_versions_and_export(
    client: TestClient,
    register_and_login,
) -> None:
    user_a = register_and_login("rpt_owner")
    user_b = register_and_login("rpt_other")

    client.post(
        "/api/cases",
        headers=user_a["headers"],
        json={"id": "CASE-RPT", "title": "Reporting Case"},
    )
    client.post(
        "/api/cases/CASE-RPT/evidence",
        headers=user_a["headers"],
        json={
            "id": "EV-RPT1",
            "file_name": "Log.csv",
            "file_type": "CSV",
            "raw_content": "row1",
        },
    )

    # Generate initial report v1.0 (PENDING_AI_ENGINE, no fake narrative)
    gen1 = client.post(
        "/api/cases/CASE-RPT/reports/generate",
        headers=user_a["headers"],
        json={"title": "Forensic Synthesis Report"},
    )
    assert gen1.status_code == 201
    gen1_data = gen1.json()
    assert gen1_data["generation_status"] == "PENDING_AI_ENGINE"
    assert gen1_data["version"]["version_number"] == 1
    assert gen1_data["version"]["version_label"] == "v1.0"
    assert gen1_data["version"]["executive_summary"] == ""
    report_id = gen1_data["report"]["id"]

    # Generate v2.0 linked to existing report
    gen2 = client.post(
        "/api/cases/CASE-RPT/reports/generate",
        headers=user_a["headers"],
        json={"report_id": report_id},
    )
    assert gen2.status_code == 201
    assert gen2.json()["version"]["version_number"] == 2
    assert gen2.json()["version"]["parent_version_id"] == gen1_data["version"]["id"]

    # List reports
    listed = client.get("/api/cases/CASE-RPT/reports?status=Draft", headers=user_a["headers"])
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    # Report details
    detail = client.get(f"/api/cases/CASE-RPT/reports/{report_id}", headers=user_a["headers"])
    assert detail.status_code == 200
    assert detail.json()["versions_count"] == 2
    assert detail.json()["active_version"]["version_label"] == "v2.0"

    # Retrieve versions
    versions = client.get(
        f"/api/cases/CASE-RPT/reports/{report_id}/versions",
        headers=user_a["headers"],
    )
    assert versions.status_code == 200
    assert versions.json()["total"] == 2
    assert versions.json()["items"][0]["version_number"] == 2

    # Export JSON
    exp_json = client.get(
        f"/api/cases/CASE-RPT/reports/{report_id}/export?format=json&version_number=1",
        headers=user_a["headers"],
    )
    assert exp_json.status_code == 200
    assert exp_json.json()["ai_synthesis_status"] == "PENDING_AI_ENGINE"
    assert exp_json.json()["version"]["version_label"] == "v1.0"
    assert len(exp_json.json()["evidence_references"]) == 1

    # Export Markdown attachment
    exp_md = client.get(
        f"/api/cases/CASE-RPT/reports/{report_id}/export?format=markdown",
        headers=user_a["headers"],
    )
    assert exp_md.status_code == 200
    assert "attachment;" in exp_md.headers["content-disposition"]
    assert "PENDING_AI_ENGINE" in exp_md.text

    # Unauthorized user blocked
    assert (
        client.get(
            f"/api/cases/CASE-RPT/reports/{report_id}", headers=user_b["headers"]
        ).status_code
        == 403
    )
