"""Tests for hybrid pgvector semantic/keyword retrieval, metadata filtering, reranking, OpenAI wiring, and backend citation validation."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import List, Sequence

from fastapi.testclient import TestClient

from app.api.routes.retrieval import resolve_rag_embedder, resolve_rag_generator
from app.models.contradiction import Contradiction, ContradictionClaim
from app.models.enums import ClaimType, ContradictionClaimSide, EpistemicCategory
from app.models.evidence import EvidenceChunk, EvidenceClaim, EvidenceDocument
from app.models.investigation import QAEvidenceCitation
from app.services.embedding_service import OpenAIEmbeddingProvider
from app.services.rag_service import (
    GroundedLLMCitationItem,
    GroundedRAGLLMOutput,
    OpenAIRAGAnswerGenerator,
)


class _RAGTestEmbedder:
    model_name = "text-embedding-3-small-test"
    dimensions = 6

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        vecs: List[List[float]] = []
        for t in texts:
            low = t.lower()
            vecs.append([
                1.0 if ("rahul" in low or "16:00" in low or "4 pm" in low) else 0.05,
                1.0 if ("neha" in low or "library" in low or "alibi" in low) else 0.05,
                1.0 if ("laboratory" in low or "lab" in low or "access" in low) else 0.05,
                1.0 if ("misleading" in low or "rumor" in low or "hearsay" in low) else 0.05,
                1.0 if ("missing" in low or "gap" in low or "cctv" in low) else 0.05,
                0.1,
            ])
        return vecs


class _GroundedTestGenerator:
    model_name = "gpt-4o-mini-test"

    def __init__(self, *, fabricate_citation: bool = False, force_unsupported: bool = False) -> None:
        self.fabricate_citation = fabricate_citation
        self.force_unsupported = force_unsupported

    def generate_grounded_answer(self, *, question: str, retrieved):
        if not retrieved:
            return GroundedRAGLLMOutput(
                direct_facts="Proven unverified fact." if self.force_unsupported else "",
                extracted_claims="",
                interpretations_and_hypotheses="",
                uncertainty_and_gaps="No matching evidence found in this case.",
                speculation="",
                insufficient_evidence=False if self.force_unsupported else True,
                citations=[],
            )

        top = retrieved[0]
        citations = [
            GroundedLLMCitationItem(
                evidence_id=top.evidence_id,
                claim_id=top.claim_id,
                source_location=top.source_location,
                quoted_excerpt=top.excerpt[:120],
                citation_section="EXTRACTED_CLAIM",
            )
        ]
        direct_text = f"Retrieved evidence records [{top.evidence_id}] at {top.source_location}: {top.excerpt[:120]}"
        if self.fabricate_citation:
            citations.append(
                GroundedLLMCitationItem(
                    evidence_id="EV-FAKE999",
                    claim_id="CLM-FAKE999",
                    source_location="Page 99",
                    quoted_excerpt="Invented secret log",
                    citation_section="VERIFIED_OBSERVATION",
                )
            )
            citations.append(
                GroundedLLMCitationItem(
                    evidence_id="EV-OTHER-CASE",
                    source_location="Row 1",
                    quoted_excerpt="Leaked foreign case text",
                    citation_section="VERIFIED_OBSERVATION",
                )
            )
            direct_text += " Also see [EV-FAKE999] and [EV-OTHER-CASE]."

        return GroundedRAGLLMOutput(
            direct_facts=direct_text,
            extracted_claims=f"Source statement [{top.evidence_id}] ({top.source_location}).",
            interpretations_and_hypotheses=f"Based on [{top.evidence_id}], timeframe aligns with inquiry.",
            uncertainty_and_gaps="CCTV corridor blind spot remains unverified.",
            speculation="Alternate access route cannot be ruled out.",
            insufficient_evidence=False,
            citations=citations,
        )


def _seed_rag_cases(db_session, owner_id: str, embedder: _RAGTestEmbedder) -> None:
    # Target case: CASE-RAG
    docs = [
        EvidenceDocument(
            id="EV-LAB-CSV",
            case_id="CASE-RAG",
            ingested_by_id=owner_id,
            file_name="Lab_Access_Log.csv",
            file_type="CSV",
            source_category="Access Log",
            verification_status="Verified",
            suspect="Rahul",
            location="Laboratory",
            source_recorded_at=datetime(2026, 11, 28, 16, 0, tzinfo=timezone.utc),
        ),
        EvidenceDocument(
            id="EV-NEHA-TXT",
            case_id="CASE-RAG",
            ingested_by_id=owner_id,
            file_name="Neha_Alibi_Statement.txt",
            file_type="TXT",
            source_category="Witness Statement",
            verification_status="Witness Claim",
            suspect="Neha",
            location="Central Library",
            source_recorded_at=datetime(2026, 11, 28, 16, 5, tzinfo=timezone.utc),
        ),
        EvidenceDocument(
            id="EV-RUMOR-TXT",
            case_id="CASE-RAG",
            ingested_by_id=owner_id,
            file_name="Tip_Line_Notes.txt",
            file_type="TXT",
            source_category="Witness Statement",
            verification_status="Witness Claim",
            suspect="Rahul",
            location="Parking Lot",
        ),
        EvidenceDocument(
            id="EV-IRREL-TXT",
            case_id="CASE-RAG",
            ingested_by_id=owner_id,
            file_name="Cafeteria_Menu.txt",
            file_type="TXT",
            source_category="Document",
            verification_status="Pending",
            suspect="Unidentified",
            location="Cafeteria",
        ),
        # Separate foreign case that MUST NEVER leak into CASE-RAG retrieval!
        EvidenceDocument(
            id="EV-OTHER-CASE",
            case_id="CASE-OTHER-ISO",
            ingested_by_id=owner_id,
            file_name="Other_Case_Lab.csv",
            file_type="CSV",
            source_category="Access Log",
            verification_status="Verified",
            suspect="Rahul",
            location="Laboratory",
        ),
    ]
    db_session.add_all(docs)
    db_session.flush()

    chunks_data = [
        ("CHK-R1", "CASE-RAG", "EV-LAB-CSV", 0, "16:00:12 UTC: Badge R-101 (Rahul) unlocked the Laboratory door; Dr. Nair also entered Laboratory at 15:40 UTC.", None, 2, 2),
        ("CHK-R2", "CASE-RAG", "EV-NEHA-TXT", 0, "Librarian verified Neha studied at Central Library desk #4 continuously from 15:30 to 17:00 UTC.", None, 1, 2),
        ("CHK-R3", "CASE-RAG", "EV-RUMOR-TXT", 0, "Misleading rumor/hearsay: anonymous caller claimed Rahul was seen in Parking Lot at 16:00, contradicting his written alibi and Laboratory log.", None, 3, 4),
        ("CHK-R4", "CASE-RAG", "EV-IRREL-TXT", 0, "Tuesday cafeteria lunch menu: vegetable soup and sandwiches.", None, 1, 1),
        ("CHK-OTH", "CASE-OTHER-ISO", "EV-OTHER-CASE", 0, "Secret leaked laboratory record for Rahul in separate isolated case.", None, 1, 1),
    ]
    chunk_vecs = embedder.embed_texts([c[4] for c in chunks_data])
    for (cid, case_id, ev_id, idx, txt, pg, ls, le), vec in zip(chunks_data, chunk_vecs):
        db_session.add(
            EvidenceChunk(
                id=cid,
                case_id=case_id,
                evidence_document_id=ev_id,
                chunk_index=idx,
                chunk_text=txt,
                token_count=20,
                source_page=pg,
                source_line_start=ls,
                source_line_end=le,
                source_char_start=0,
                source_char_end=len(txt),
                embedding=vec,
                content_sha256=f"hash_{cid}",
            )
        )

    c1 = EvidenceClaim(
        id="CLM-R1",
        case_id="CASE-RAG",
        evidence_document_id="EV-LAB-CSV",
        chunk_id="CHK-R1",
        claim_text="Rahul unlocked the Laboratory at 16:00 UTC (4:00 PM), challenging his Parking Lot alibi.",
        source_row=2,
        source_location_label="Row 2",
        claim_type=ClaimType.REPORTED_OBSERVATION.value,
    )
    c2 = EvidenceClaim(
        id="CLM-R2",
        case_id="CASE-RAG",
        evidence_document_id="EV-RUMOR-TXT",
        chunk_id="CHK-R3",
        claim_text="Rahul stated in initial interview he remained in Parking Lot at 16:00.",
        source_line_start=2,
        source_line_end=2,
        source_location_label="Line 2",
        claim_type=ClaimType.WITNESS_CLAIM.value,
    )
    c_gap = EvidenceClaim(
        id="CLM-RGAP",
        case_id="CASE-RAG",
        evidence_document_id="EV-LAB-CSV",
        chunk_id="CHK-R1",
        claim_text="Missing CCTV corridor footage between 15:50 and 16:15 UTC; identity verification relies solely on badge.",
        source_row=3,
        source_location_label="Row 3",
        claim_type=ClaimType.UNCERTAINTY.value,
        epistemic_category=EpistemicCategory.ASSUMPTION.value,
    )
    db_session.add_all([c1, c2, c_gap])
    db_session.flush()

    ctr = Contradiction(
        id="CTR-R1",
        case_id="CASE-RAG",
        primary_claim_id="CLM-R1",
        conflicting_claim_id="CLM-R2",
        suspect_name="Rahul",
        status="Confirmed",
        severity="High",
        contradiction_type="ALIBI_CONTRADICTION",
        explanation="Laboratory badge entry at 16:00 conflicts with Rahul's Parking Lot alibi.",
    )
    db_session.add(ctr)
    db_session.flush()
    db_session.add_all([
        ContradictionClaim(contradiction_id="CTR-R1", claim_id="CLM-R1", claim_side=ContradictionClaimSide.CLAIM_A.value),
        ContradictionClaim(contradiction_id="CTR-R1", claim_id="CLM-R2", claim_side=ContradictionClaimSide.CLAIM_B.value),
    ])
    db_session.commit()


def test_rag_retrieval_accuracy_metadata_filtering_case_isolation_and_reranking(
    client: TestClient,
    db_session,
    register_and_login,
) -> None:
    user = register_and_login("rag_lead")
    client.post("/api/cases", headers=user["headers"], json={"id": "CASE-RAG", "title": "Lab Breach"})
    client.post("/api/cases", headers=user["headers"], json={"id": "CASE-OTHER-ISO", "title": "Isolated Case"})

    embedder = _RAGTestEmbedder()
    _seed_rag_cases(db_session, user["user"]["id"], embedder)
    client.app.dependency_overrides[resolve_rag_embedder] = lambda: embedder

    questions_and_expected_docs = [
        ("Where was Rahul at 4 PM?", "EV-LAB-CSV"),
        ("Which statements contradict each other?", "EV-LAB-CSV"),
        ("Who had access to the laboratory?", "EV-LAB-CSV"),
        ("What evidence supports Neha's alibi?", "EV-NEHA-TXT"),
        ("What evidence challenges Rahul's alibi?", "EV-LAB-CSV"),
        ("Which clues are potentially misleading?", "EV-RUMOR-TXT"),
        ("What information is still missing?", "EV-LAB-CSV"),
    ]

    for q_text, expected_doc in questions_and_expected_docs:
        res = client.post(
            "/api/cases/CASE-RAG/retrieval/search",
            headers=user["headers"],
            json={"query": q_text, "top_k": 5, "use_rerank": True},
        )
        assert res.status_code == 200
        hits = res.json()["hits"]
        assert len(hits) >= 1
        hit_doc_ids = [h["evidence_id"] for h in hits]
        assert expected_doc in hit_doc_ids, f"Expected {expected_doc} for '{q_text}', got {hit_doc_ids}"
        # Foreign case leak check & irrelevant document ranking check
        assert "EV-OTHER-CASE" not in hit_doc_ids
        assert hits[0]["evidence_id"] != "EV-IRREL-TXT"

    # Metadata filter check (filter strictly to CSV files)
    filtered = client.post(
        "/api/cases/CASE-RAG/retrieval/search",
        headers=user["headers"],
        json={
            "query": "Rahul 4 PM alibi",
            "top_k": 5,
            "filters": {"file_types": ["CSV"], "suspect": "Rahul"},
        },
    )
    assert filtered.status_code == 200
    assert all(h["file_type"] == "CSV" for h in filtered.json()["hits"])


def test_rag_citation_validation_blocks_fabricated_and_unsupported_answers(
    client: TestClient,
    db_session,
    register_and_login,
) -> None:
    user = register_and_login("rag_validator")
    client.post("/api/cases", headers=user["headers"], json={"id": "CASE-RAG", "title": "Lab Breach"})
    client.post("/api/cases", headers=user["headers"], json={"id": "CASE-OTHER-ISO", "title": "Isolated Case"})

    embedder = _RAGTestEmbedder()
    _seed_rag_cases(db_session, user["user"]["id"], embedder)
    client.app.dependency_overrides[resolve_rag_embedder] = lambda: embedder

    # 1. LLM hallucinates EV-FAKE999 and cross-case EV-OTHER-CASE -> validator strips both!
    client.app.dependency_overrides[resolve_rag_generator] = lambda: _GroundedTestGenerator(
        fabricate_citation=True
    )
    ask_res = client.post(
        "/api/cases/CASE-RAG/retrieval/ask",
        headers=user["headers"],
        json={"question": "Who had access to the laboratory?"},
    )
    assert ask_res.status_code == 200
    ask_data = ask_res.json()
    assert ask_data["answer_status"] == "COMPLETED"
    valid_ids = {c["evidence_id"] for c in ask_data["citations"]}
    assert "EV-LAB-CSV" in valid_ids
    assert "EV-FAKE999" not in valid_ids
    assert "EV-OTHER-CASE" not in valid_ids
    assert any("EV-FAKE999" in r or "invalid_evidence:EV-FAKE999" in r for r in ask_data["rejected_citations"])
    assert "[EV-FAKE999]" not in ask_data["direct_facts"]
    assert "[UNVERIFIED_REF_REMOVED]" in ask_data["direct_facts"]

    # 2. Completely unrelated / unsupported query -> validator blocks unproven claim and sets INSUFFICIENT_EVIDENCE
    client.app.dependency_overrides[resolve_rag_generator] = lambda: _GroundedTestGenerator(
        force_unsupported=True
    )
    unsup_res = client.post(
        "/api/cases/CASE-RAG/retrieval/ask",
        headers=user["headers"],
        json={
            "question": "Quantum superconductor blueprint on Mars?",
            "filters": {"evidence_ids": ["EV-NONE"]},
        },
    )
    assert unsup_res.status_code == 200
    unsup_data = unsup_res.json()
    assert unsup_data["insufficient_evidence"] is True
    assert unsup_data["answer_status"] == "INSUFFICIENT_EVIDENCE"
    assert unsup_data["direct_facts"] == ""
    assert "Insufficient grounded evidence" in unsup_data["uncertainty_and_gaps"]

    # 3. End-to-end Investigation Q&A session persistence with QAEvidenceCitation
    client.app.dependency_overrides[resolve_rag_generator] = lambda: _GroundedTestGenerator(
        fabricate_citation=False
    )
    ses = client.post(
        "/api/cases/CASE-RAG/investigations",
        headers=user["headers"],
        json={"title": "Grounded RAG Session"},
    )
    ses_id = ses.json()["id"]
    q_res = client.post(
        f"/api/cases/CASE-RAG/investigations/{ses_id}/questions",
        headers=user["headers"],
        json={"question_text": "What evidence supports Neha's alibi?"},
    )
    assert q_res.status_code == 201
    q_data = q_res.json()
    assert q_data["ai_engine_status"] == "COMPLETED"
    assert len(q_data["qa"]["cited_evidence_ids"]) >= 1
    assert db_session.query(QAEvidenceCitation).filter(QAEvidenceCitation.qa_id == q_data["qa"]["id"]).count() >= 1


def test_openai_embedding_and_llm_adapters_handle_structured_responses(monkeypatch) -> None:
    class _FakeEmbeddingsAPI:
        def create(self, **kwargs):
            assert kwargs["dimensions"] == 4
            return SimpleNamespace(
                data=[
                    SimpleNamespace(index=0, embedding=[3.0, 4.0, 0.0, 0.0]),
                ]
            )

    class _FakeChatCompletionsAPI:
        def create(self, **kwargs):
            payload = {
                "direct_facts": "Fact [EV-1].",
                "extracted_claims": "",
                "interpretations_and_hypotheses": "Interp.",
                "uncertainty_and_gaps": "Gap.",
                "speculation": "",
                "insufficient_evidence": False,
                "citations": [{"evidence_id": "EV-1", "source_location": "Row 1"}],
            }
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
            )

    class _FakeOpenAI:
        def __init__(self, api_key: str) -> None:
            self.embeddings = _FakeEmbeddingsAPI()
            self.chat = SimpleNamespace(completions=_FakeChatCompletionsAPI())

    import openai

    monkeypatch.setattr(openai, "OpenAI", _FakeOpenAI)

    emb = OpenAIEmbeddingProvider(api_key="sk-test-12345678901234567890", dimensions=4)
    vecs = emb.embed_texts(["hello"])
    assert len(vecs) == 1
    assert round(vecs[0][0], 4) == 0.6

    llm = OpenAIRAGAnswerGenerator(api_key="sk-test-12345678901234567890")
    out = llm.generate_grounded_answer(question="Test?", retrieved=[])
    assert out.direct_facts == "Fact [EV-1]."
    assert out.citations[0].evidence_id == "EV-1"
