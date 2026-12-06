"""Initial AI Detective relational schema with epistemic provenance and evaluation isolation.

Revision ID: 20261204_0001
Revises:
Create Date: 2026-12-04 14:15:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.config import get_settings
from app.database.pgvector_support import get_embedding_column_type
from app.models.enums import (
    AlibiStatus,
    AuditSeverity,
    CaseDifficulty,
    CaseStatus,
    ContradictionClaimSide,
    ContradictionSeverity,
    ContradictionStatus,
    EntityType,
    EpistemicCategory,
    EventSupportRole,
    EventVerificationStatus,
    EvidenceVerificationStatus,
    MentionRole,
    ProvenanceOrigin,
    RelationshipVerificationStatus,
    ReportCitationRole,
    ReportStatus,
    SessionStatus,
    SessionType,
    SuspectRiskLevel,
    UserRole,
    sql_enum_values,
)

revision: str = "20261204_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_EMBEDDING_DIM = get_settings().embedding_dimensions


def _is_postgresql() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _embedding_type() -> sa.types.TypeEngine:
    if _is_postgresql():
        return get_embedding_column_type(_EMBEDDING_DIM)
    return sa.JSON()


def upgrade() -> None:
    is_pg = _is_postgresql()
    pgvector_ready = False

    if is_pg:
        op.execute(sa.text("CREATE SCHEMA IF NOT EXISTS evaluation"))
        try:
            op.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))
            pgvector_ready = True
        except Exception:
            pgvector_ready = False

    embedding_col_type = _embedding_type()

    # 1. users
    op.create_table(
        "users",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("username", sa.String(80), nullable=False),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_users_deleted_by_id_users"),
        sa.CheckConstraint(f"role IN ({sql_enum_values(UserRole)})", name="valid_role"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.create_index("ix_users_deleted_at", "users", ["deleted_at"])
    op.create_index("ix_users_role_active", "users", ["role", "is_active"])

    # 2. cases
    op.create_table(
        "cases",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("owner_id", sa.String(64), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("subtitle", sa.String(200), nullable=False),
        sa.Column("scope", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("extraction_progress", sa.Integer(), nullable=False),
        sa.Column("current_report_version_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_cases"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="RESTRICT", name="fk_cases_owner_id_users"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_cases_deleted_by_id_users"),
        sa.CheckConstraint(f"difficulty IN ({sql_enum_values(CaseDifficulty)})", name="valid_difficulty"),
        sa.CheckConstraint(f"status IN ({sql_enum_values(CaseStatus)})", name="valid_status"),
        sa.CheckConstraint("extraction_progress >= 0 AND extraction_progress <= 100", name="extraction_progress_range"),
    )
    op.create_index("ix_cases_id", "cases", ["id"])
    op.create_index("ix_cases_owner_id", "cases", ["owner_id"])
    op.create_index("ix_cases_deleted_at", "cases", ["deleted_at"])
    op.create_index("ix_cases_owner_status", "cases", ["owner_id", "status"])
    op.create_index("ix_cases_updated_at", "cases", ["updated_at"])

    # 3. extracted_entities
    op.create_table(
        "extracted_entities",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("canonical_name", sa.String(200), nullable=False),
        sa.Column("normalized_name", sa.String(200), nullable=False),
        sa.Column("aliases", sa.JSON(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("attributes", sa.JSON(), nullable=False),
        sa.Column("epistemic_category", sa.String(32), nullable=False),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column("human_verified_by_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_extracted_entities"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_extracted_entities_case_id_cases"),
        sa.ForeignKeyConstraint(["human_verified_by_id"], ["users.id"], ondelete="SET NULL", name="fk_extracted_entities_human_verified_by_id_users"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_extracted_entities_deleted_by_id_users"),
        sa.UniqueConstraint("case_id", "entity_type", "normalized_name", name="uq_entities_case_type_norm"),
        sa.CheckConstraint(f"entity_type IN ({sql_enum_values(EntityType)})", name="valid_entity_type"),
        sa.CheckConstraint(f"epistemic_category IN ({sql_enum_values(EpistemicCategory)})", name="valid_epistemic_category"),
        sa.CheckConstraint(
            f"NOT (is_ai_generated = true AND epistemic_category IN ('{EpistemicCategory.ORIGINAL_SOURCE.value}', '{EpistemicCategory.VERIFIED_OBSERVATION.value}'))",
            name="ai_never_verified_fact",
        ),
    )
    op.create_index("ix_extracted_entities_id", "extracted_entities", ["id"])
    op.create_index("ix_extracted_entities_case_id", "extracted_entities", ["case_id"])
    op.create_index("ix_extracted_entities_normalized_name", "extracted_entities", ["normalized_name"])
    op.create_index("ix_extracted_entities_deleted_at", "extracted_entities", ["deleted_at"])
    op.create_index("ix_entities_case_type", "extracted_entities", ["case_id", "entity_type"])

    # 4. suspects
    op.create_table(
        "suspects",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=True),
        sa.Column("name", sa.String(140), nullable=False),
        sa.Column("role", sa.String(140), nullable=False),
        sa.Column("relationship_to_case", sa.String(160), nullable=False),
        sa.Column("risk_label", sa.String(32), nullable=False),
        sa.Column("bio", sa.Text(), nullable=False),
        sa.Column("motive", sa.Text(), nullable=False),
        sa.Column("opportunity", sa.Text(), nullable=False),
        sa.Column("alibi_summary", sa.Text(), nullable=False),
        sa.Column("alibi_status", sa.String(32), nullable=False),
        sa.Column("supporting_alibi", sa.Text(), nullable=False),
        sa.Column("opposing_evidence", sa.Text(), nullable=False),
        sa.Column("confidence_assessment", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_suspects"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_suspects_case_id_cases"),
        sa.ForeignKeyConstraint(["entity_id"], ["extracted_entities.id"], ondelete="SET NULL", name="fk_suspects_entity_id_extracted_entities"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_suspects_deleted_by_id_users"),
        sa.UniqueConstraint("case_id", "name", name="uq_suspects_case_name"),
        sa.CheckConstraint(f"alibi_status IN ({sql_enum_values(AlibiStatus)})", name="valid_alibi_status"),
        sa.CheckConstraint(f"risk_label IN ({sql_enum_values(SuspectRiskLevel)})", name="valid_risk_label"),
    )
    op.create_index("ix_suspects_id", "suspects", ["id"])
    op.create_index("ix_suspects_case_id", "suspects", ["case_id"])
    op.create_index("ix_suspects_entity_id", "suspects", ["entity_id"])
    op.create_index("ix_suspects_deleted_at", "suspects", ["deleted_at"])
    op.create_index("ix_suspects_case_alibi", "suspects", ["case_id", "alibi_status"])

    # 5. investigation_sessions
    op.create_table(
        "investigation_sessions",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("started_by_id", sa.String(64), nullable=False),
        sa.Column("baseline_report_version_id", sa.String(64), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("session_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("model_name", sa.String(120), nullable=True),
        sa.Column("context_summary", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_investigation_sessions"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_investigation_sessions_case_id_cases"),
        sa.ForeignKeyConstraint(["started_by_id"], ["users.id"], ondelete="RESTRICT", name="fk_investigation_sessions_started_by_id_users"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_investigation_sessions_deleted_by_id_users"),
        sa.CheckConstraint(f"session_type IN ({sql_enum_values(SessionType)})", name="valid_session_type"),
        sa.CheckConstraint(f"status IN ({sql_enum_values(SessionStatus)})", name="valid_status"),
    )
    op.create_index("ix_investigation_sessions_id", "investigation_sessions", ["id"])
    op.create_index("ix_investigation_sessions_case_id", "investigation_sessions", ["case_id"])
    op.create_index("ix_investigation_sessions_started_by_id", "investigation_sessions", ["started_by_id"])
    op.create_index("ix_investigation_sessions_baseline_report_version_id", "investigation_sessions", ["baseline_report_version_id"])
    op.create_index("ix_investigation_sessions_deleted_at", "investigation_sessions", ["deleted_at"])
    op.create_index("ix_sessions_case_status", "investigation_sessions", ["case_id", "status"])

    # 6. investigation_reports
    op.create_table(
        "investigation_reports",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("created_by_id", sa.String(64), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("latest_version_number", sa.Integer(), nullable=False),
        sa.Column("active_version_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_investigation_reports"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_investigation_reports_case_id_cases"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT", name="fk_investigation_reports_created_by_id_users"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_investigation_reports_deleted_by_id_users"),
        sa.CheckConstraint(f"status IN ({sql_enum_values(ReportStatus)})", name="valid_status"),
        sa.CheckConstraint("latest_version_number >= 1", name="positive_latest_version"),
    )
    op.create_index("ix_investigation_reports_id", "investigation_reports", ["id"])
    op.create_index("ix_investigation_reports_case_id", "investigation_reports", ["case_id"])
    op.create_index("ix_investigation_reports_created_by_id", "investigation_reports", ["created_by_id"])
    op.create_index("ix_investigation_reports_deleted_at", "investigation_reports", ["deleted_at"])
    op.create_index("ix_reports_case_status", "investigation_reports", ["case_id", "status"])

    # 7. report_versions
    op.create_table(
        "report_versions",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("report_id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(64), nullable=True),
        sa.Column("authored_by_id", sa.String(64), nullable=False),
        sa.Column("parent_version_id", sa.String(64), nullable=True),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("version_label", sa.String(32), nullable=False),
        sa.Column("headline", sa.String(300), nullable=False),
        sa.Column("executive_summary", sa.Text(), nullable=False),
        sa.Column("confidence_assessment", sa.String(64), nullable=False),
        sa.Column("verified_observations", sa.Text(), nullable=False),
        sa.Column("extracted_claims_summary", sa.Text(), nullable=False),
        sa.Column("assumptions", sa.Text(), nullable=False),
        sa.Column("hypotheses", sa.Text(), nullable=False),
        sa.Column("speculation", sa.Text(), nullable=False),
        sa.Column("counter_evidence", sa.Text(), nullable=False),
        sa.Column("unresolved_questions", sa.Text(), nullable=False),
        sa.Column("reinvestigation_delta_summary", sa.Text(), nullable=False),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column("model_name", sa.String(120), nullable=True),
        sa.Column("reviewed_by_id", sa.String(64), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_report_versions"),
        sa.ForeignKeyConstraint(["report_id"], ["investigation_reports.id"], ondelete="CASCADE", name="fk_report_versions_report_id_investigation_reports"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_report_versions_case_id_cases"),
        sa.ForeignKeyConstraint(["session_id"], ["investigation_sessions.id"], ondelete="SET NULL", name="fk_report_versions_session_id_investigation_sessions"),
        sa.ForeignKeyConstraint(["authored_by_id"], ["users.id"], ondelete="RESTRICT", name="fk_report_versions_authored_by_id_users"),
        sa.ForeignKeyConstraint(["parent_version_id"], ["report_versions.id"], ondelete="SET NULL", name="fk_report_versions_parent_version_id_report_versions"),
        sa.ForeignKeyConstraint(["reviewed_by_id"], ["users.id"], ondelete="SET NULL", name="fk_report_versions_reviewed_by_id_users"),
        sa.UniqueConstraint("report_id", "version_number", name="uq_report_version_number"),
        sa.UniqueConstraint("report_id", "version_label", name="uq_report_version_label"),
        sa.CheckConstraint("version_number >= 1", name="positive_version_number"),
        sa.CheckConstraint("parent_version_id IS NULL OR parent_version_id <> id", name="parent_not_self"),
    )
    op.create_index("ix_report_versions_id", "report_versions", ["id"])
    op.create_index("ix_report_versions_report_id", "report_versions", ["report_id"])
    op.create_index("ix_report_versions_case_id", "report_versions", ["case_id"])
    op.create_index("ix_report_versions_session_id", "report_versions", ["session_id"])
    op.create_index("ix_report_versions_authored_by_id", "report_versions", ["authored_by_id"])
    op.create_index("ix_report_versions_case_created", "report_versions", ["case_id", "created_at"])

    # 8. evidence_documents
    op.create_table(
        "evidence_documents",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("ingested_by_id", sa.String(64), nullable=True),
        sa.Column("introduced_in_session_id", sa.String(64), nullable=True),
        sa.Column("introduced_in_report_version_id", sa.String(64), nullable=True),
        sa.Column("is_post_report_evidence", sa.Boolean(), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("file_type", sa.String(32), nullable=False),
        sa.Column("mime_type", sa.String(120), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("source_category", sa.String(64), nullable=False),
        sa.Column("source_uri", sa.String(512), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=True),
        sa.Column("source_recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_status", sa.String(32), nullable=False),
        sa.Column("epistemic_category", sa.String(32), nullable=False),
        sa.Column("raw_content", sa.Text(), nullable=False),
        sa.Column("raw_lines", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("suspect", sa.String(120), nullable=False),
        sa.Column("location", sa.String(160), nullable=False),
        sa.Column("provenance_metadata", sa.JSON(), nullable=False),
        sa.Column("embedding", embedding_col_type, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_evidence_documents"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_evidence_documents_case_id_cases"),
        sa.ForeignKeyConstraint(["ingested_by_id"], ["users.id"], ondelete="SET NULL", name="fk_evidence_documents_ingested_by_id_users"),
        sa.ForeignKeyConstraint(["introduced_in_session_id"], ["investigation_sessions.id"], ondelete="SET NULL", name="fk_evidence_introduced_in_session_id"),
        sa.ForeignKeyConstraint(["introduced_in_report_version_id"], ["report_versions.id"], ondelete="SET NULL", name="fk_evidence_introduced_in_report_version_id"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_evidence_documents_deleted_by_id_users"),
        sa.UniqueConstraint("case_id", "source_sha256", name="uq_evidence_case_sha256"),
        sa.CheckConstraint("byte_size >= 0", name="non_negative_byte_size"),
        sa.CheckConstraint(f"verification_status IN ({sql_enum_values(EvidenceVerificationStatus)})", name="valid_verification_status"),
        sa.CheckConstraint(f"epistemic_category = '{EpistemicCategory.ORIGINAL_SOURCE.value}'", name="must_be_original_source"),
    )
    op.create_index("ix_evidence_documents_id", "evidence_documents", ["id"])
    op.create_index("ix_evidence_documents_case_id", "evidence_documents", ["case_id"])
    op.create_index("ix_evidence_documents_ingested_by_id", "evidence_documents", ["ingested_by_id"])
    op.create_index("ix_evidence_documents_introduced_in_session_id", "evidence_documents", ["introduced_in_session_id"])
    op.create_index("ix_evidence_documents_introduced_in_report_version_id", "evidence_documents", ["introduced_in_report_version_id"])
    op.create_index("ix_evidence_documents_source_sha256", "evidence_documents", ["source_sha256"])
    op.create_index("ix_evidence_documents_deleted_at", "evidence_documents", ["deleted_at"])
    op.create_index("ix_evidence_case_status", "evidence_documents", ["case_id", "verification_status"])
    op.create_index("ix_evidence_case_session", "evidence_documents", ["case_id", "introduced_in_session_id"])
    op.create_index("ix_evidence_case_report_version", "evidence_documents", ["case_id", "introduced_in_report_version_id"])

    # 9. evidence_chunks
    op.create_table(
        "evidence_chunks",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("evidence_document_id", sa.String(64), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("source_line_start", sa.Integer(), nullable=True),
        sa.Column("source_line_end", sa.Integer(), nullable=True),
        sa.Column("source_char_start", sa.Integer(), nullable=False),
        sa.Column("source_char_end", sa.Integer(), nullable=False),
        sa.Column("embedding_model", sa.String(120), nullable=False),
        sa.Column("embedding", embedding_col_type, nullable=True),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_evidence_chunks"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_evidence_chunks_case_id_cases"),
        sa.ForeignKeyConstraint(["evidence_document_id"], ["evidence_documents.id"], ondelete="CASCADE", name="fk_evidence_chunks_evidence_document_id_evidence_documents"),
        sa.UniqueConstraint("evidence_document_id", "chunk_index", name="uq_evidence_chunk_index"),
        sa.CheckConstraint("chunk_index >= 0", name="non_negative_chunk_index"),
        sa.CheckConstraint("token_count >= 0", name="non_negative_token_count"),
        sa.CheckConstraint("source_char_start >= 0", name="non_negative_char_start"),
        sa.CheckConstraint("source_char_end >= source_char_start", name="valid_char_range"),
    )
    op.create_index("ix_evidence_chunks_case_id", "evidence_chunks", ["case_id"])
    op.create_index("ix_evidence_chunks_evidence_document_id", "evidence_chunks", ["evidence_document_id"])
    op.create_index("ix_chunks_case_doc", "evidence_chunks", ["case_id", "evidence_document_id"])

    if is_pg and pgvector_ready:
        op.execute(
            sa.text(
                "CREATE INDEX IF NOT EXISTS ix_evidence_chunks_embedding_hnsw "
                "ON evidence_chunks USING hnsw (embedding vector_cosine_ops)"
            )
        )

    # 10. evidence_claims
    op.create_table(
        "evidence_claims",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("evidence_document_id", sa.String(64), nullable=False),
        sa.Column("chunk_id", sa.String(64), nullable=True),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("source_excerpt", sa.Text(), nullable=False),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("source_paragraph", sa.Integer(), nullable=True),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.Column("source_line_start", sa.Integer(), nullable=True),
        sa.Column("source_line_end", sa.Integer(), nullable=True),
        sa.Column("source_char_start", sa.Integer(), nullable=True),
        sa.Column("source_char_end", sa.Integer(), nullable=True),
        sa.Column("source_location_label", sa.String(200), nullable=False),
        sa.Column("epistemic_category", sa.String(32), nullable=False),
        sa.Column("generated_by", sa.String(32), nullable=False),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column("extraction_confidence", sa.Float(), nullable=False),
        sa.Column("model_name", sa.String(120), nullable=True),
        sa.Column("human_verified_by_id", sa.String(64), nullable=True),
        sa.Column("human_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_evidence_claims"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_evidence_claims_case_id_cases"),
        sa.ForeignKeyConstraint(["evidence_document_id"], ["evidence_documents.id"], ondelete="CASCADE", name="fk_evidence_claims_evidence_document_id_evidence_documents"),
        sa.ForeignKeyConstraint(["chunk_id"], ["evidence_chunks.id"], ondelete="SET NULL", name="fk_evidence_claims_chunk_id_evidence_chunks"),
        sa.ForeignKeyConstraint(["human_verified_by_id"], ["users.id"], ondelete="SET NULL", name="fk_evidence_claims_human_verified_by_id_users"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_evidence_claims_deleted_by_id_users"),
        sa.CheckConstraint(f"epistemic_category IN ({sql_enum_values(EpistemicCategory)})", name="valid_epistemic_category"),
        sa.CheckConstraint(f"generated_by IN ({sql_enum_values(ProvenanceOrigin)})", name="valid_generated_by"),
        sa.CheckConstraint("extraction_confidence >= 0.0 AND extraction_confidence <= 1.0", name="valid_extraction_confidence"),
        sa.CheckConstraint("source_page IS NULL OR source_page >= 1", name="valid_source_page"),
        sa.CheckConstraint("source_paragraph IS NULL OR source_paragraph >= 1", name="valid_source_paragraph"),
        sa.CheckConstraint("source_row IS NULL OR source_row >= 1", name="valid_source_row"),
        sa.CheckConstraint("source_line_start IS NULL OR source_line_start >= 1", name="valid_source_line_start"),
        sa.CheckConstraint("source_line_end IS NULL OR source_line_start IS NULL OR source_line_end >= source_line_start", name="valid_source_line_range"),
        sa.CheckConstraint("source_char_start IS NULL OR source_char_start >= 0", name="valid_source_char_start"),
        sa.CheckConstraint("source_char_end IS NULL OR source_char_start IS NULL OR source_char_end >= source_char_start", name="valid_source_char_range"),
        sa.CheckConstraint(
            "source_page IS NOT NULL OR source_paragraph IS NOT NULL OR source_row IS NOT NULL "
            "OR source_line_start IS NOT NULL OR source_char_start IS NOT NULL "
            "OR length(trim(source_location_label)) > 0",
            name="has_source_locator",
        ),
        sa.CheckConstraint(
            f"NOT (is_ai_generated = true AND epistemic_category IN ('{EpistemicCategory.ORIGINAL_SOURCE.value}', '{EpistemicCategory.VERIFIED_OBSERVATION.value}'))",
            name="ai_never_verified_fact",
        ),
        sa.CheckConstraint(
            f"epistemic_category <> '{EpistemicCategory.VERIFIED_OBSERVATION.value}' OR human_verified_by_id IS NOT NULL",
            name="verified_observation_requires_human",
        ),
    )
    op.create_index("ix_evidence_claims_id", "evidence_claims", ["id"])
    op.create_index("ix_evidence_claims_case_id", "evidence_claims", ["case_id"])
    op.create_index("ix_evidence_claims_evidence_document_id", "evidence_claims", ["evidence_document_id"])
    op.create_index("ix_evidence_claims_chunk_id", "evidence_claims", ["chunk_id"])
    op.create_index("ix_evidence_claims_human_verified_by_id", "evidence_claims", ["human_verified_by_id"])
    op.create_index("ix_evidence_claims_deleted_at", "evidence_claims", ["deleted_at"])
    op.create_index("ix_claims_case_epistemic", "evidence_claims", ["case_id", "epistemic_category"])
    op.create_index("ix_claims_doc_location", "evidence_claims", ["evidence_document_id", "source_page", "source_row", "source_paragraph"])

    # 11. claim_entity_mentions
    op.create_table(
        "claim_entity_mentions",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("claim_id", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=False),
        sa.Column("mention_role", sa.String(48), nullable=False),
        sa.Column("mention_text", sa.String(200), nullable=False),
        sa.Column("char_offset_in_claim", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_claim_entity_mentions"),
        sa.ForeignKeyConstraint(["claim_id"], ["evidence_claims.id"], ondelete="CASCADE", name="fk_claim_entity_mentions_claim_id_evidence_claims"),
        sa.ForeignKeyConstraint(["entity_id"], ["extracted_entities.id"], ondelete="CASCADE", name="fk_claim_entity_mentions_entity_id_extracted_entities"),
        sa.UniqueConstraint("claim_id", "entity_id", "mention_role", name="uq_claim_entity_role"),
        sa.CheckConstraint(f"mention_role IN ({sql_enum_values(MentionRole)})", name="valid_mention_role"),
    )
    op.create_index("ix_claim_entity_claim_id", "claim_entity_mentions", ["claim_id"])
    op.create_index("ix_claim_entity_entity_id", "claim_entity_mentions", ["entity_id"])

    # 12. entity_relationships
    op.create_table(
        "entity_relationships",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("source_entity_id", sa.String(64), nullable=False),
        sa.Column("target_entity_id", sa.String(64), nullable=False),
        sa.Column("relationship_type", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("supporting_claim_id", sa.String(64), nullable=True),
        sa.Column("supporting_evidence_id", sa.String(64), nullable=True),
        sa.Column("verification_status", sa.String(32), nullable=False),
        sa.Column("epistemic_category", sa.String(32), nullable=False),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("human_verified_by_id", sa.String(64), nullable=True),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_entity_relationships"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_entity_relationships_case_id_cases"),
        sa.ForeignKeyConstraint(["source_entity_id"], ["extracted_entities.id"], ondelete="CASCADE", name="fk_entity_relationships_source_entity_id_extracted_entities"),
        sa.ForeignKeyConstraint(["target_entity_id"], ["extracted_entities.id"], ondelete="CASCADE", name="fk_entity_relationships_target_entity_id_extracted_entities"),
        sa.ForeignKeyConstraint(["supporting_claim_id"], ["evidence_claims.id"], ondelete="SET NULL", name="fk_entity_relationships_supporting_claim_id_evidence_claims"),
        sa.ForeignKeyConstraint(["supporting_evidence_id"], ["evidence_documents.id"], ondelete="SET NULL", name="fk_entity_relationships_supporting_evidence_id_evidence_documents"),
        sa.ForeignKeyConstraint(["human_verified_by_id"], ["users.id"], ondelete="SET NULL", name="fk_entity_relationships_human_verified_by_id_users"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_entity_relationships_deleted_by_id_users"),
        sa.UniqueConstraint("case_id", "source_entity_id", "target_entity_id", "relationship_type", "supporting_claim_id", name="uq_entity_rel_edge"),
        sa.CheckConstraint("source_entity_id <> target_entity_id", name="no_self_loop"),
        sa.CheckConstraint(f"verification_status IN ({sql_enum_values(RelationshipVerificationStatus)})", name="valid_verification_status"),
        sa.CheckConstraint(f"epistemic_category IN ({sql_enum_values(EpistemicCategory)})", name="valid_epistemic_category"),
        sa.CheckConstraint("confidence >= 0.0 AND confidence <= 1.0", name="valid_confidence"),
        sa.CheckConstraint(
            f"NOT (is_ai_generated = true AND epistemic_category IN ('{EpistemicCategory.ORIGINAL_SOURCE.value}', '{EpistemicCategory.VERIFIED_OBSERVATION.value}'))",
            name="ai_never_verified_fact",
        ),
    )
    op.create_index("ix_entity_relationships_id", "entity_relationships", ["id"])
    op.create_index("ix_entity_relationships_case_id", "entity_relationships", ["case_id"])
    op.create_index("ix_entity_relationships_source_entity_id", "entity_relationships", ["source_entity_id"])
    op.create_index("ix_entity_relationships_target_entity_id", "entity_relationships", ["target_entity_id"])
    op.create_index("ix_entity_relationships_supporting_claim_id", "entity_relationships", ["supporting_claim_id"])
    op.create_index("ix_entity_relationships_supporting_evidence_id", "entity_relationships", ["supporting_evidence_id"])
    op.create_index("ix_entity_relationships_deleted_at", "entity_relationships", ["deleted_at"])
    op.create_index("ix_entity_rel_case_type", "entity_relationships", ["case_id", "relationship_type"])

    # 13. events
    op.create_table(
        "events",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("primary_evidence_id", sa.String(64), nullable=True),
        sa.Column("actor_entity_id", sa.String(64), nullable=True),
        sa.Column("location_entity_id", sa.String(64), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("date_label", sa.String(64), nullable=False),
        sa.Column("time_label", sa.String(64), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("actor_name", sa.String(140), nullable=False),
        sa.Column("location_name", sa.String(160), nullable=False),
        sa.Column("verification_status", sa.String(32), nullable=False),
        sa.Column("epistemic_category", sa.String(32), nullable=False),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column("human_verified_by_id", sa.String(64), nullable=True),
        sa.Column("human_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_events"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_events_case_id_cases"),
        sa.ForeignKeyConstraint(["primary_evidence_id"], ["evidence_documents.id"], ondelete="SET NULL", name="fk_events_primary_evidence_id_evidence_documents"),
        sa.ForeignKeyConstraint(["actor_entity_id"], ["extracted_entities.id"], ondelete="SET NULL", name="fk_events_actor_entity_id_extracted_entities"),
        sa.ForeignKeyConstraint(["location_entity_id"], ["extracted_entities.id"], ondelete="SET NULL", name="fk_events_location_entity_id_extracted_entities"),
        sa.ForeignKeyConstraint(["human_verified_by_id"], ["users.id"], ondelete="SET NULL", name="fk_events_human_verified_by_id_users"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_events_deleted_by_id_users"),
        sa.CheckConstraint(f"verification_status IN ({sql_enum_values(EventVerificationStatus)})", name="valid_verification_status"),
        sa.CheckConstraint(f"epistemic_category IN ({sql_enum_values(EpistemicCategory)})", name="valid_epistemic_category"),
        sa.CheckConstraint(
            f"NOT (is_ai_generated = true AND epistemic_category IN ('{EpistemicCategory.ORIGINAL_SOURCE.value}', '{EpistemicCategory.VERIFIED_OBSERVATION.value}'))",
            name="ai_never_verified_fact",
        ),
    )
    op.create_index("ix_events_id", "events", ["id"])
    op.create_index("ix_events_case_id", "events", ["case_id"])
    op.create_index("ix_events_primary_evidence_id", "events", ["primary_evidence_id"])
    op.create_index("ix_events_actor_entity_id", "events", ["actor_entity_id"])
    op.create_index("ix_events_location_entity_id", "events", ["location_entity_id"])
    op.create_index("ix_events_occurred_at", "events", ["occurred_at"])
    op.create_index("ix_events_deleted_at", "events", ["deleted_at"])
    op.create_index("ix_events_case_occurred", "events", ["case_id", "occurred_at"])
    op.create_index("ix_events_case_verification", "events", ["case_id", "verification_status"])

    # 14. event_claim_supports
    op.create_table(
        "event_claim_supports",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("event_id", sa.String(64), nullable=False),
        sa.Column("claim_id", sa.String(64), nullable=False),
        sa.Column("support_role", sa.String(32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_event_claim_supports"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE", name="fk_event_claim_supports_event_id_events"),
        sa.ForeignKeyConstraint(["claim_id"], ["evidence_claims.id"], ondelete="CASCADE", name="fk_event_claim_supports_claim_id_evidence_claims"),
        sa.UniqueConstraint("event_id", "claim_id", name="uq_event_claim_support"),
        sa.CheckConstraint(f"support_role IN ({sql_enum_values(EventSupportRole)})", name="valid_support_role"),
        sa.CheckConstraint("confidence >= 0.0 AND confidence <= 1.0", name="valid_confidence"),
    )
    op.create_index("ix_event_claim_event_id", "event_claim_supports", ["event_id"])
    op.create_index("ix_event_claim_claim_id", "event_claim_supports", ["claim_id"])

    # 15. contradictions
    op.create_table(
        "contradictions",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("suspect_id", sa.String(64), nullable=True),
        sa.Column("event_id", sa.String(64), nullable=True),
        sa.Column("primary_claim_id", sa.String(64), nullable=False),
        sa.Column("conflicting_claim_id", sa.String(64), nullable=False),
        sa.Column("suspect_name", sa.String(140), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("severity", sa.String(32), nullable=False),
        sa.Column("contradiction_type", sa.String(48), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("resolution_note", sa.Text(), nullable=False),
        sa.Column("epistemic_category", sa.String(32), nullable=False),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column("reviewed_by_id", sa.String(64), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_contradictions"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_contradictions_case_id_cases"),
        sa.ForeignKeyConstraint(["suspect_id"], ["suspects.id"], ondelete="SET NULL", name="fk_contradictions_suspect_id_suspects"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="SET NULL", name="fk_contradictions_event_id_events"),
        sa.ForeignKeyConstraint(["primary_claim_id"], ["evidence_claims.id"], ondelete="RESTRICT", name="fk_contradictions_primary_claim_id_evidence_claims"),
        sa.ForeignKeyConstraint(["conflicting_claim_id"], ["evidence_claims.id"], ondelete="RESTRICT", name="fk_contradictions_conflicting_claim_id_evidence_claims"),
        sa.ForeignKeyConstraint(["reviewed_by_id"], ["users.id"], ondelete="SET NULL", name="fk_contradictions_reviewed_by_id_users"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_contradictions_deleted_by_id_users"),
        sa.CheckConstraint("primary_claim_id <> conflicting_claim_id", name="distinct_claims"),
        sa.CheckConstraint(f"status IN ({sql_enum_values(ContradictionStatus)})", name="valid_status"),
        sa.CheckConstraint(f"severity IN ({sql_enum_values(ContradictionSeverity)})", name="valid_severity"),
        sa.CheckConstraint(f"epistemic_category IN ({sql_enum_values(EpistemicCategory)})", name="valid_epistemic_category"),
        sa.CheckConstraint(
            f"NOT (is_ai_generated = true AND epistemic_category IN ('{EpistemicCategory.ORIGINAL_SOURCE.value}', '{EpistemicCategory.VERIFIED_OBSERVATION.value}'))",
            name="ai_never_verified_fact",
        ),
    )
    op.create_index("ix_contradictions_id", "contradictions", ["id"])
    op.create_index("ix_contradictions_case_id", "contradictions", ["case_id"])
    op.create_index("ix_contradictions_suspect_id", "contradictions", ["suspect_id"])
    op.create_index("ix_contradictions_event_id", "contradictions", ["event_id"])
    op.create_index("ix_contradictions_primary_claim_id", "contradictions", ["primary_claim_id"])
    op.create_index("ix_contradictions_conflicting_claim_id", "contradictions", ["conflicting_claim_id"])
    op.create_index("ix_contradictions_deleted_at", "contradictions", ["deleted_at"])
    op.create_index("ix_contradictions_case_status", "contradictions", ["case_id", "status"])

    # 16. contradiction_claims
    op.create_table(
        "contradiction_claims",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("contradiction_id", sa.String(64), nullable=False),
        sa.Column("claim_id", sa.String(64), nullable=False),
        sa.Column("claim_side", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_contradiction_claims"),
        sa.ForeignKeyConstraint(["contradiction_id"], ["contradictions.id"], ondelete="CASCADE", name="fk_contradiction_claims_contradiction_id_contradictions"),
        sa.ForeignKeyConstraint(["claim_id"], ["evidence_claims.id"], ondelete="CASCADE", name="fk_contradiction_claims_claim_id_evidence_claims"),
        sa.UniqueConstraint("contradiction_id", "claim_id", name="uq_contradiction_claim"),
        sa.CheckConstraint(f"claim_side IN ({sql_enum_values(ContradictionClaimSide)})", name="valid_claim_side"),
    )
    op.create_index("ix_contradiction_claims_ctr_id", "contradiction_claims", ["contradiction_id"])
    op.create_index("ix_contradiction_claims_clm_id", "contradiction_claims", ["claim_id"])

    # 17. investigation_qas
    op.create_table(
        "investigation_qas",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("asked_by_id", sa.String(64), nullable=False),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("verified_observations", sa.Text(), nullable=False),
        sa.Column("extracted_claims_summary", sa.Text(), nullable=False),
        sa.Column("assumptions", sa.Text(), nullable=False),
        sa.Column("hypotheses", sa.Text(), nullable=False),
        sa.Column("speculation", sa.Text(), nullable=False),
        sa.Column("cited_evidence_ids", sa.JSON(), nullable=False),
        sa.Column("cited_claim_ids", sa.JSON(), nullable=False),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column("model_name", sa.String(120), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("human_reviewed_by_id", sa.String(64), nullable=True),
        sa.Column("human_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_investigation_qas"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_investigation_qas_case_id_cases"),
        sa.ForeignKeyConstraint(["session_id"], ["investigation_sessions.id"], ondelete="CASCADE", name="fk_investigation_qas_session_id_investigation_sessions"),
        sa.ForeignKeyConstraint(["asked_by_id"], ["users.id"], ondelete="RESTRICT", name="fk_investigation_qas_asked_by_id_users"),
        sa.ForeignKeyConstraint(["human_reviewed_by_id"], ["users.id"], ondelete="SET NULL", name="fk_investigation_qas_human_reviewed_by_id_users"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_investigation_qas_deleted_by_id_users"),
        sa.UniqueConstraint("session_id", "turn_index", name="uq_qa_session_turn"),
        sa.CheckConstraint("turn_index >= 1", name="positive_turn_index"),
    )
    op.create_index("ix_investigation_qas_id", "investigation_qas", ["id"])
    op.create_index("ix_investigation_qas_case_id", "investigation_qas", ["case_id"])
    op.create_index("ix_investigation_qas_session_id", "investigation_qas", ["session_id"])
    op.create_index("ix_investigation_qas_asked_by_id", "investigation_qas", ["asked_by_id"])
    op.create_index("ix_investigation_qas_deleted_at", "investigation_qas", ["deleted_at"])
    op.create_index("ix_qa_case_session", "investigation_qas", ["case_id", "session_id"])

    # 18. qa_evidence_citations
    op.create_table(
        "qa_evidence_citations",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("qa_id", sa.String(64), nullable=False),
        sa.Column("evidence_document_id", sa.String(64), nullable=False),
        sa.Column("claim_id", sa.String(64), nullable=True),
        sa.Column("citation_section", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_qa_evidence_citations"),
        sa.ForeignKeyConstraint(["qa_id"], ["investigation_qas.id"], ondelete="CASCADE", name="fk_qa_evidence_citations_qa_id_investigation_qas"),
        sa.ForeignKeyConstraint(["evidence_document_id"], ["evidence_documents.id"], ondelete="CASCADE", name="fk_qa_evidence_citations_evidence_document_id_evidence_documents"),
        sa.ForeignKeyConstraint(["claim_id"], ["evidence_claims.id"], ondelete="SET NULL", name="fk_qa_evidence_citations_claim_id_evidence_claims"),
        sa.UniqueConstraint("qa_id", "evidence_document_id", "claim_id", "citation_section", name="uq_qa_citation"),
        sa.CheckConstraint(f"citation_section IN ({sql_enum_values(EpistemicCategory)})", name="valid_citation_section"),
    )
    op.create_index("ix_qa_citations_qa_id", "qa_evidence_citations", ["qa_id"])
    op.create_index("ix_qa_citations_doc_id", "qa_evidence_citations", ["evidence_document_id"])
    op.create_index("ix_qa_evidence_citations_claim_id", "qa_evidence_citations", ["claim_id"])

    # 19. report_evidence_references
    op.create_table(
        "report_evidence_references",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("report_version_id", sa.String(64), nullable=False),
        sa.Column("evidence_document_id", sa.String(64), nullable=False),
        sa.Column("claim_id", sa.String(64), nullable=True),
        sa.Column("citation_role", sa.String(32), nullable=False),
        sa.Column("section_name", sa.String(48), nullable=False),
        sa.Column("citation_note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_report_evidence_references"),
        sa.ForeignKeyConstraint(["report_version_id"], ["report_versions.id"], ondelete="CASCADE", name="fk_report_evidence_references_report_version_id_report_versions"),
        sa.ForeignKeyConstraint(["evidence_document_id"], ["evidence_documents.id"], ondelete="CASCADE", name="fk_report_evidence_references_evidence_document_id_evidence_documents"),
        sa.ForeignKeyConstraint(["claim_id"], ["evidence_claims.id"], ondelete="SET NULL", name="fk_report_evidence_references_claim_id_evidence_claims"),
        sa.UniqueConstraint("report_version_id", "evidence_document_id", "claim_id", "citation_role", name="uq_report_ver_evidence_claim_role"),
        sa.CheckConstraint(f"citation_role IN ({sql_enum_values(ReportCitationRole)})", name="valid_citation_role"),
    )
    op.create_index("ix_report_ev_ref_ver_id", "report_evidence_references", ["report_version_id"])
    op.create_index("ix_report_ev_ref_doc_id", "report_evidence_references", ["evidence_document_id"])
    op.create_index("ix_report_evidence_references_claim_id", "report_evidence_references", ["claim_id"])

    # 20. investigation_audit_history
    op.create_table(
        "investigation_audit_history",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("actor_user_id", sa.String(64), nullable=True),
        sa.Column("session_id", sa.String(64), nullable=True),
        sa.Column("report_version_id", sa.String(64), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(24), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("highlight_ref", sa.String(64), nullable=True),
        sa.Column("before_state", sa.JSON(), nullable=True),
        sa.Column("after_state", sa.JSON(), nullable=True),
        sa.Column("event_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_investigation_audit_history"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_investigation_audit_history_case_id_cases"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL", name="fk_investigation_audit_history_actor_user_id_users"),
        sa.ForeignKeyConstraint(["session_id"], ["investigation_sessions.id"], ondelete="SET NULL", name="fk_investigation_audit_history_session_id_investigation_sessions"),
        sa.ForeignKeyConstraint(["report_version_id"], ["report_versions.id"], ondelete="SET NULL", name="fk_investigation_audit_history_report_version_id_report_versions"),
        sa.CheckConstraint(f"severity IN ({sql_enum_values(AuditSeverity)})", name="valid_severity"),
    )
    op.create_index("ix_investigation_audit_history_case_id", "investigation_audit_history", ["case_id"])
    op.create_index("ix_investigation_audit_history_actor_user_id", "investigation_audit_history", ["actor_user_id"])
    op.create_index("ix_investigation_audit_history_session_id", "investigation_audit_history", ["session_id"])
    op.create_index("ix_investigation_audit_history_report_version_id", "investigation_audit_history", ["report_version_id"])
    op.create_index("ix_investigation_audit_history_created_at", "investigation_audit_history", ["created_at"])
    op.create_index("ix_audit_case_created", "investigation_audit_history", ["case_id", "created_at"])
    op.create_index("ix_audit_entity", "investigation_audit_history", ["entity_type", "entity_id"])

    # Deferred circular FKs (created cleanly via ALTER TABLE on PostgreSQL; skipped on SQLite which ignores batch ALTER FK cycles unless needed)
    if is_pg:
        op.create_foreign_key(
            "fk_cases_current_report_version_id",
            "cases",
            "report_versions",
            ["current_report_version_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_foreign_key(
            "fk_sessions_baseline_report_version_id",
            "investigation_sessions",
            "report_versions",
            ["baseline_report_version_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_foreign_key(
            "fk_reports_active_version_id",
            "investigation_reports",
            "report_versions",
            ["active_version_id"],
            ["id"],
            ondelete="SET NULL",
        )

    # 21-23. Isolated evaluation schema tables (NO foreign keys to public schema)
    op.create_table(
        "eval_benchmarks",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("benchmark_case_ref", sa.String(64), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("prompt_question", sa.Text(), nullable=False),
        sa.Column("rubric_version", sa.String(32), nullable=False),
        sa.Column("difficulty", sa.String(32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_eval_benchmarks"),
        schema="evaluation",
    )
    op.create_index("ix_eval_benchmarks_case_ref", "eval_benchmarks", ["benchmark_case_ref"], schema="evaluation")

    op.create_table(
        "eval_answer_keys",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("benchmark_id", sa.String(64), nullable=False),
        sa.Column("expected_culprit", sa.String(200), nullable=True),
        sa.Column("expected_citations", sa.JSON(), nullable=False),
        sa.Column("must_note_gaps", sa.JSON(), nullable=False),
        sa.Column("expected_contradictions", sa.JSON(), nullable=False),
        sa.Column("forbidden_conclusions", sa.JSON(), nullable=False),
        sa.Column("reference_answer", sa.Text(), nullable=False),
        sa.Column("rubric_weights", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_eval_answer_keys"),
        sa.ForeignKeyConstraint(["benchmark_id"], ["evaluation.eval_benchmarks.id"], ondelete="CASCADE", name="fk_eval_answer_keys_benchmark_id_eval_benchmarks"),
        sa.UniqueConstraint("benchmark_id", name="uq_eval_answer_keys_benchmark_id"),
        schema="evaluation",
    )

    op.create_table(
        "eval_runs",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("benchmark_id", sa.String(64), nullable=False),
        sa.Column("evaluated_case_ref", sa.String(64), nullable=False),
        sa.Column("evaluated_target_type", sa.String(32), nullable=False),
        sa.Column("evaluated_target_ref", sa.String(64), nullable=False),
        sa.Column("model_name", sa.String(120), nullable=False),
        sa.Column("citation_grounding_score", sa.Float(), nullable=False),
        sa.Column("epistemic_separation_score", sa.Float(), nullable=False),
        sa.Column("objectivity_score", sa.Float(), nullable=False),
        sa.Column("contradiction_recall_score", sa.Float(), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("grader_notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_eval_runs"),
        sa.ForeignKeyConstraint(["benchmark_id"], ["evaluation.eval_benchmarks.id"], ondelete="CASCADE", name="fk_eval_runs_benchmark_id_eval_benchmarks"),
        sa.CheckConstraint("citation_grounding_score >= 0.0 AND citation_grounding_score <= 1.0", name="valid_citation_score"),
        sa.CheckConstraint("epistemic_separation_score >= 0.0 AND epistemic_separation_score <= 1.0", name="valid_epistemic_score"),
        sa.CheckConstraint("objectivity_score >= 0.0 AND objectivity_score <= 1.0", name="valid_objectivity_score"),
        sa.CheckConstraint("contradiction_recall_score >= 0.0 AND contradiction_recall_score <= 1.0", name="valid_contradiction_score"),
        sa.CheckConstraint("overall_score >= 0.0 AND overall_score <= 1.0", name="valid_overall_score"),
        schema="evaluation",
    )
    op.create_index("ix_eval_runs_benchmark", "eval_runs", ["benchmark_id"], schema="evaluation")


def downgrade() -> None:
    is_pg = _is_postgresql()

    op.drop_table("eval_runs", schema="evaluation")
    op.drop_table("eval_answer_keys", schema="evaluation")
    op.drop_table("eval_benchmarks", schema="evaluation")

    if is_pg:
        op.drop_constraint("fk_reports_active_version_id", "investigation_reports", type_="foreignkey")
        op.drop_constraint("fk_sessions_baseline_report_version_id", "investigation_sessions", type_="foreignkey")
        op.drop_constraint("fk_cases_current_report_version_id", "cases", type_="foreignkey")

    op.drop_table("investigation_audit_history")
    op.drop_table("report_evidence_references")
    op.drop_table("qa_evidence_citations")
    op.drop_table("investigation_qas")
    op.drop_table("contradiction_claims")
    op.drop_table("contradictions")
    op.drop_table("event_claim_supports")
    op.drop_table("events")
    op.drop_table("entity_relationships")
    op.drop_table("claim_entity_mentions")
    op.drop_table("evidence_claims")
    op.drop_table("evidence_chunks")
    op.drop_table("evidence_documents")
    op.drop_table("report_versions")
    op.drop_table("investigation_reports")
    op.drop_table("investigation_sessions")
    op.drop_table("suspects")
    op.drop_table("extracted_entities")
    op.drop_table("cases")
    op.drop_table("users")
