from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.database.seed import seed_development_data
from app.models import (
    Case,
    Contradiction,
    EntityRelationship,
    EvalAnswerKey,
    EvalBenchmark,
    Event,
    EvidenceChunk,
    EvidenceClaim,
    EvidenceDocument,
    ExtractedEntity,
    InvestigationAuditHistory,
    InvestigationQA,
    InvestigationReport,
    InvestigationSession,
    ReportVersion,
    Suspect,
    User,
)


def test_alembic_upgrade_downgrade_upgrade(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "migration_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    backend_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")
    eng = create_engine(db_url)
    tables_after_up = set(inspect(eng).get_table_names())
    expected_tables = {
        "users",
        "cases",
        "suspects",
        "evidence_documents",
        "evidence_claims",
        "evidence_chunks",
        "extracted_entities",
        "claim_entity_mentions",
        "entity_relationships",
        "events",
        "event_claim_supports",
        "contradictions",
        "contradiction_claims",
        "investigation_sessions",
        "investigation_qas",
        "qa_evidence_citations",
        "investigation_reports",
        "report_versions",
        "report_evidence_references",
        "investigation_audit_history",
        "eval_benchmarks",
        "eval_answer_keys",
        "eval_runs",
    }
    assert expected_tables.issubset(tables_after_up)
    eng.dispose()

    command.downgrade(alembic_cfg, "base")
    eng = create_engine(db_url)
    tables_after_down = set(inspect(eng).get_table_names()) - {"alembic_version"}
    assert tables_after_down == set()
    eng.dispose()

    command.upgrade(alembic_cfg, "head")
    eng = create_engine(db_url)
    assert expected_tables.issubset(set(inspect(eng).get_table_names()))
    eng.dispose()


def test_seed_development_data_is_idempotent_and_complete(db_session) -> None:
    first = seed_development_data(db_session)
    assert first["seeded"] == 1

    # Running twice must be idempotent
    second = seed_development_data(db_session)
    assert second["seeded"] == 0

    assert db_session.query(User).count() >= 3
    assert db_session.query(Case).count() == 2
    assert db_session.query(Suspect).count() >= 3
    assert db_session.query(EvidenceDocument).count() == 5
    assert db_session.query(EvidenceClaim).count() == 6
    assert db_session.query(EvidenceChunk).count() == 3
    assert db_session.query(ExtractedEntity).count() == 6
    assert db_session.query(EntityRelationship).count() == 2
    assert db_session.query(Event).count() == 2
    assert db_session.query(Contradiction).count() == 2
    assert db_session.query(InvestigationSession).count() == 2
    assert db_session.query(InvestigationQA).count() == 1
    assert db_session.query(InvestigationReport).count() == 1
    assert db_session.query(ReportVersion).count() == 2
    assert db_session.query(InvestigationAuditHistory).count() == 2
    assert db_session.query(EvalBenchmark).count() == 1
    assert db_session.query(EvalAnswerKey).count() == 1
