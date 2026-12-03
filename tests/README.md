# 🧪 Automated Test Suite

This directory is reserved for automated end-to-end evaluation, unit tests, and integration benchmarks for the Cancer Multi-Agent AI system.

## Test Scripts in Codebase:
- `backend/graph/emergency_node_test_offline.py`: Offline deterministic safety intercept test.
- `backend/graph/rag_node_test_offline.py`: Offline Faculty RAG retrieval node test.
- `backend/graph/research_node_test_offline.py`: Offline research agent test.
- `backend/graph/verification_retry_test_offline.py`: Multi-attempt verification retry loop test.
- `backend/graph/workflow_routing_test.py`: Verification conditional edge routing test suite (`PASS`, retry, max attempts, `UNKNOWN`).
- `backend/graph/workflow_final_test_offline.py`: Full end-to-end LangGraph StateGraph test.
- `backend/rag/pdf_audit.py`: 103-PDF text extraction and readability audit.
- `backend/rag/chunk_inspector.py`: Knowledge unit distribution and ID uniqueness validator.
- `tests/test_embedding_compatibility.py`: Cross-compatibility validator between native Transformers and SentenceTransformers.
- `tests/test_retrieval.py`: End-to-end semantic retrieval and cosine ranking verification runner across 31,498 knowledge units.
- `tests/test_direct_verifier.py`: Direct end-to-end RAG synthesis, batch claim extraction, and verifier audit runner.
- `tests/ollama/test_qwen.py`: Local Ollama inference integration test.
- `test_batch_accounting.py`: Mocked verifier tests for deterministic batch claim accounting (ignoring unrelated claims, failing closed on omitted/conflicting claims).
- `test_citation_normalization.py`: Verifies citation markers (e.g. `[FAC_3]`) are ignored during claim matching while preserving original citations.
- `test_citation_gate.py`: Verifies `verification_node` enforces `faculty_citation_validation_passed` and overrides invalid `PASS` verdicts.
- `test_rag_citation_handoff.py`: Verifies `rag_node` transfers `faculty_citation_validation_passed` into shared graph state.
- `test_positive_verification.py`: Live Ollama verification test for grounded 2026 FDA accelerated approval claims.
- `test_qwen_melanoma.py`: Live `qwen3:8b` verification test for 7 melanoma risk-factor claims.
- `test_qwen_verification.py`: Live `qwen3:8b` positive and negative generalization tests on FDA approval claims.
- `test_qwen_real_rag.py`: Live `qwen3:8b` mixed-claims verification test against 10 real retrieved Faculty RAG chunks.
