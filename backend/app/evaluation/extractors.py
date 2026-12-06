"""Re-exports domain-agnostic local forensic analyzers for offline evaluation benchmarks."""

from app.services.local_ai_fallback import (
    DeterministicHashEmbedder,
    LocalForensicRuleExtractor as GenericForensicRuleExtractor,
    LocalOfflineRAGGenerator as GenericOfflineRAGGenerator,
    LocalSemanticContradictionComparator as GenericContradictionComparator,
)

__all__ = [
    "DeterministicHashEmbedder",
    "GenericContradictionComparator",
    "GenericForensicRuleExtractor",
    "GenericOfflineRAGGenerator",
]
