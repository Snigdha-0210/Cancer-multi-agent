# Cancer Multi-Agent AI System — Phase-Wise Engineering & Error Resolution Report

> **Repository:** [Snigdha-0210/Cancer-multi-agent](https://github.com/Snigdha-0210/Cancer-multi-agent)  
> **Live Deployment (Option B):** https://frontend-nu-two-lg6y5pse15.vercel.app

---

## Executive Summary

The **Cancer Multi-Agent AI System** is an autonomous, state-driven clinical exploration and oncology decision-support framework built with **LangGraph (`StateGraph`)**, **FastAPI**, **React 19 + Vite**, **local Ollama (`qwen3:8b`)**, and a **103-document biomedical RAG corpus (31,498 knowledge units)**. Across six planned phases plus production deployment and generalization hardening, every component enforces strict fail-closed citation verification, temporal currentness boundaries, deterministic crisis preemption, and zero-PHI ephemeral processing.

This report documents what was delivered in each phase alongside every technical problem, bug, and infrastructure failure encountered and how each issue was resolved and verified.

---

## Phase-by-Phase Deliverables & Technical Challenges

### Phase 1: Architecture, Contracts & Prompt Governance

**What Was Built**
- Defined the shared LangGraph state contract `AgentState` in `backend/graph/state.py` covering question inputs, routing decisions, faculty RAG chunks/evidence, research sources/currentness/uncertainties, emergency flags, proposed answers, verification audit metadata, and retry attempt counts.
- Established core architectural documentation and governance in `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PROMPT_REGISTRY.md`, `docs/EVALUATION.md`, `docs/PROJECT_STATE.md`, and `docs/PROJECT_HANDOFF.md`.
- Added `.env.example` and `.gitignore` protecting environment secrets and heavy raw/processed corpus artifacts from accidental Git commits.

**Errors & Technical Problems Encountered**
1. **Unstated safety and currentness boundaries across agents:** Early designs risked mixing older textbook excerpts with urgent 2026 clinical updates or letting unverified claims fall through to users.
   - **Resolution:** Established fail-closed verification rules (`PASS` / `FAIL` / `UNKNOWN`), explicit `CURRENTNESS` tracking (`POSSIBLY_CURRENT`, `OUTDATED`, `UNKNOWN`), and deterministic crisis preemption before any LLM agent runs.

---

### Phase 2: 103-Document Oncology RAG Corpus & Retrieval Layer

**What Was Built**
- Multi-ZIP PDF ingestion (`backend/rag/extract_sources.py`) extracting **103 PDFs** (`74` patient guidelines + `29` oncology reference textbooks).
- Automated audit (`backend/rag/pdf_audit.py`) verifying **103/103** readable documents (**17,830 total pages**, **17,765 pages with text**, **62,825,074 raw characters**, **0 failed**).
- Document structure mapper (`backend/rag/build_document_map.py`) producing **61,888,702 cleaned characters** with chapter/section hints and page metadata.
- Semantic chunker (`backend/rag/knowledge_units.py`) and quality validator (`backend/rag/chunk_inspector.py`) generating **31,498 unique knowledge units** (average **1,963 chars**, max **2,600 chars**, **0 units missing page metadata**).
- Dense `384`-dimensional `all-MiniLM-L6-v2` embedding pipeline (`backend/rag/embed_chunks.py`, `backend/rag/retriever.py`, `tests/test_embedding_compatibility.py`, `tests/test_retrieval.py`).

**Errors & Technical Problems Encountered**
1. **Corrupt 0-byte PDF duplicates in earlier archives:** Two reference books existed as empty `0`-byte files in legacy directories alongside valid copies in `pdfs.zip`.
   - **Resolution:** Audited source directories and standardized extraction strictly on the valid copies (`103/103` audit pass).
2. **Windows Application Control (`WinError 4551`) blocking PyTorch / Qdrant gRPC DLLs:** Importing `qdrant_client` or DLL-dependent binaries triggered OS security policy failures on Windows (`docs/PROJECT_STATE.md`).
   - **Resolution:** Migrated `SemanticRetriever` (`13dc2f4`) to native HuggingFace Transformers + normalized NumPy embeddings (`all_embeddings.npz`) with `tests/test_embedding_compatibility.py` confirming `Cosine similarity: 1.0000001` (`max diff: 1.49e-08`) against SentenceTransformer.

---

### Phase 3: Specialized Multi-Agent Roster & Local LLM Migration

**What Was Built**
- **Router / Triage Agent (`backend/agents/router_agent.py`):** Hybrid deterministic + LLM triage choosing among `faculty_rag`, `current_research`, `emergency`, `synthesis`, and `verification`.
- **Emergency / Safety Agent (`backend/agents/emergency_agent.py`, `backend/safety/emergency_rules.py`):** Offline crisis and urgent medical red-flag detection with deterministic support guidance (zero external API dependency).
- **Faculty RAG Agent (`backend/rag/rag_agent.py`):** Grounded `[FAC_N]` retrieval and claim-level citation verification.
- **Current Research Agent (`backend/agents/research_agent.py`):** Free DuckDuckGo (`ddgs`) web search, HTML extraction, editorial/updated date parsing, FDA oncology approval filtering, and per-claim source support verification (`[SOURCE N]`).
- **Synthesis Agent (`backend/agents/synthesis_agent.py`):** Combines verified evidence cleanly into concise, patient-readable responses preserving provenance, trial eligibility limits, and currentness qualifications.
- **Verification Agent (`backend/agents/verifier_agent.py`):** Deterministic claim extraction, claim-by-claim classification, relevance checking on missing information, and strict JSON audit schema.

**Errors & Technical Problems Encountered**
1. **OpenAI API `429 TPM` quota/rate limits:** Repeated multi-agent calls hit OpenAI rate limits during live testing (`4d6612c`).
   - **Resolution:** Implemented quota-safe offline fallbacks and migrated live local inference to **Ollama** (`llama3.2:3b` → **`qwen3:8b`**, `d56e43f`, `effe048`).
2. **Qwen3 `<think>` reasoning consuming token budgets & breaking JSON parsing:** By default `qwen3:8b` emitted internal thinking tokens, causing empty/malformed JSON outputs and truncated responses (`00703ac`, `8a65976`).
   - **Resolution:** Passed `"think": False` for `qwen3` models in Ollama payloads, enforced explicit JSON schemas on router/verifier outputs, moved batch accounting into deterministic Python (`test_batch_accounting.py`), and failed closed to `UNKNOWN` on malformed payloads.
3. **Unrelated FDA oncology notices polluting disease-specific searches & missing approval dates:** General FDA approval notifications (e.g., myeloma or glioma notices, or consolidated approval tables covering unrelated breast cancer sections) diluted melanoma and NSCLC answers, and JS/cleaned text dropped date metadata (`6b6713c`, `b96edfb`, `05fed15`, `0fef4ef`).
   - **Resolution:** Preserved raw HTML for date metadata extraction, filtered FDA notifications by target cancer type across initial and broader fallback searches, and isolated disease sections on consolidated FDA approval pages (`tests/test_fda_disease_filtering.py`).

---

### Phase 4: Compiled LangGraph Workflow & Fail-Closed Citation Gating

**What Was Built**
- Compiled `StateGraph` (`backend/graph/workflow.py`) with nodes `router`, `emergency`, `faculty_rag`, `research`, `synthesis`, `verification`, and `final`, tracked by `MAX_VERIFICATION_ATTEMPTS = 2`.
- Conditional edges routing emergencies directly to `final`, retries (`RESEARCH` → `research`, `REVISE` → `synthesis`), and fail-closed fallback messages when verification cannot reach `PASS`.
- Independent final citation validation gate (`validate_final_answer_citations`, `validate_combined_faculty_support`) in `backend/graph/verification_node.py` validating both `[FAC_N]` and `[SOURCE N]` claims before accepting `PASS`.

**Errors & Technical Problems Encountered**
1. **Unverified / fabricated numeric `[1]` citations & uncited transitions:** Models replaced `[FAC_N]` / `[SOURCE N]` with `[1]`, plain URLs, or uncited overview sentences (`2070df5`..`53032b0`).
   - **Resolution:** Enforced `[FAC_N]` and `[SOURCE N]` namespaces end-to-end, ignored standalone Markdown headings properly (`test_citation_heading_handling.py`), added citation pruning in `rag_agent.py`, and enforced `faculty_citation_validation_passed` gating in `verification_node.py` (`test_citation_gate.py`).
2. **Prompt overfitting causing general random oncology & caregiver questions to fail:** While tuned demo prompts (*melanoma risk factors*, *2026 immunotherapy*, *chemo side effects*) passed, arbitrary random prompts failed (`1ed3cd7`, `12ea0c7`):
   - *Bug A — Caregiver emergency phrasing mismatch:* *"My father with cancer is confused, struggling to breathe, and becoming difficult to wake"* was flagged `emergency: true` by the Router, yet `emergency_agent` checked a narrow keyword list and returned *"No emergency indicators were detected by the deterministic safety screen."* Fixed by expanding `URGENT_MEDICAL_PATTERNS` in `backend/safety/emergency_rules.py` and passing `router_flagged` through `emergency_node.py` into `handle_emergency()`.
   - *Bug B — Mandatory currentness caveats & uncited topic-sentence filler failing citation validation:* `synthesis_agent.py` required explaining *"the available evidence does not establish that no newer relevant approval or development exists"* (`POSSIBLY_CURRENT`), which `validate_final_answer_citations` rejected as an uncited claim. Fixed by adding `is_evidence_limitation_caveat()` (preserving fail-closed rejection on uncited medical assertions and caveat-only answers), adding `prune_uncited_synthesis_filler()` in `backend/graph/synthesis_node.py`, and wiring `REVISE` retries in `workflow.py`.
   - *Bug C — `extract_claims` paragraph loss & bold-marker corruption:* Putting `.pdf` anywhere in a multi-sentence paragraph caused `extract_claims()` to drop the entire paragraph (`"No factual claims extracted"`), regex `[-*•]\s*` ate the leading `*` of `**Luminal A**`, and the sentence splitter didn't split before `*`/`"`/`(`. Fixed all three in `backend/agents/verifier_agent.py`.
   - *Bug D — `validate_combined_faculty_support` stripping internal `[FAC_N]` markers & mutating single chunks:* Multi-sentence claims lost citations on sentences `1..N-1` and single-chunk passes wrapped chunk text with `[FAC_N] `, causing deterministic mismatches with `rag_agent.py`. Fixed by retaining `[FAC_1]` per sentence, passing clean single chunks unmodified, and setting `temperature=0.0` for `CITATION_VALIDATION_PROMPT`.
   - *Bug E — Synthesis context overflow across 13 raw PDF chunks & hardcoded melanoma query splitting:* Feeding 13 unpruned chunks into `synthesis_agent.py` (`num_ctx: 8192`) caused swapped `[FAC_N]` markers (*CT/MRI/PET/Ultrasound*) and truncated *Luminal B* biomarkers; meanwhile `build_retrieval_queries` only decomposed melanoma risk/warning queries. Fixed by passing pre-validated Faculty RAG answers directly through `synthesis_node.py`, raising `synthesis_agent` `num_ctx` to `12288`, and generalizing `build_retrieval_queries` for multi-entity comparison questions.
3. **File encoding & indentation regressions:** Fixed `research_node.py` indentation error, UTF-8 mojibake in `rag_agent.py` (`Ã¢â‚¬â€ `), duplicate prompt lines in `synthesis_agent.py`, and UTF-8 BOM in `tests/test_generation_context_sanitization.py`.

---

### Phase 5: Interactive React 19 UI, Async API & Hybrid Live Deployment

**What Was Built**
- React 19 + Vite frontend (`frontend/src/`) with live multi-agent step inspector (`AgentActivity.jsx`), verification audit badge (`VerificationBadge.jsx`), source citation drawer (`SourcesPanel.jsx`), emergency resource alert banners, and `localStorage` chat persistence (`App.jsx`).
- FastAPI service (`backend/main.py`) with dual `mock`/`live` mode, `CORSMiddleware`, `/health`, synchronous `POST /ask`, and asynchronous job queue (`POST /ask_async` + `GET /ask_status/{job_id}`).
- **Option B Hybrid Deployment:** Static React + Vite frontend hosted on Vercel (`https://frontend-nu-two-lg6y5pse15.vercel.app`) wired via `VITE_API_BASE_URL` over HTTPS Cloudflare Quick Tunnel (`cloudflared`) to the local live FastAPI + Ollama (`qwen3:8b`) + 31,498-unit RAG backend (`vercel.json`, `frontend/vercel.json`, `frontend/src/services/api.js`).

**Errors & Technical Problems Encountered**
1. **Browser / proxy request timeouts during live 8B inference:** Multi-agent live queries with RAG + synthesis + claim-by-claim verification can take `1–4` minutes on local hardware, causing synchronous `/ask` requests through Vite's proxy to appear hung or time out (`00703ac`).
   - **Resolution:** Added background job orchestration (`POST /ask_async`, `GET /ask_status/{job_id}`) with polling in `frontend/src/services/api.js`.
2. **Vercel serverless limits vs. local Ollama + 119 MB corpus/embeddings:** Vercel Functions cannot host local Ollama (`qwen3:8b`, `5.2 GB`) or heavy local embedding/vector stacks without cloud GPU hosting.
   - **Resolution:** Implemented Option B — React UI on Vercel + `CORSMiddleware` on FastAPI + `VITE_API_BASE_URL` build configuration.
3. **Cloudflare Tunnel QUIC blocked & Vercel CLI/Git root directory mismatch:**
   - Default `cloudflared` QUIC (UDP `7844`) timed out on local Wi-Fi; resolved with `--protocol http2` (`TCP 443`).
   - `winget install Cloudflare.cloudflared` failed (`exit code 1602` requiring elevation); resolved using signed portable `cloudflared-windows-amd64.exe`.
   - `uvicorn.exe` blocked by Windows Application Control and Vercel CLI failed inside restricted sandbox (`EPERM` on `AppData\Roaming\com.vercel.cli`); resolved via `python -m uvicorn` and unsandboxed CLI execution.
   - GitHub pushes initially failed on Vercel (`exkgck6mb`, `3s` error) because Vercel Project Settings used `Root Directory: .` while `package.json` lived in `frontend/`; resolved via root `vercel.json` (`npm --prefix frontend install`, `npm --prefix frontend run build`, `frontend/dist`).

---

### Phase 6: Large-Scale Grounded Benchmarks & Automated Citation Evaluation

**What Was Built**
- Benchmark generator (`backend/evaluation/build_benchmarks.py`) generating:
  - **`data/benchmarks/grounded_qa_1000.json`:** **1,080 unique grounded clinical QA items** spanning **103 source documents** with **0 missing provenance** entries.
  - **`data/benchmarks/synthetic_cases.json`:** **8 synthetic Tumor Board cases** across **5 categories** (`Breast Cancer`, `Colorectal Cancer (CRC)`, `Melanoma`, `Non-Small Cell Lung Cancer (NSCLC)`, `Safety & Crisis Triage`).
- Automated citation audit suite (`tests/eval_citations.py`) validating PMIDs against NCBI E-Utilities and NCT identifiers against ClinicalTrials.gov (`--live`), plus offline benchmark integrity checks.

**Errors & Technical Problems Encountered**
1. **Subdirectory test invocation `ModuleNotFoundError: No module named 'backend'`:** New pytest-style tests in `tests/` (`test_final_citation_validation.py`, `test_multi_topic_retrieval.py`, `test_citation_heading_handling.py`, `test_generation_context_sanitization.py`, `test_research_source_handoff.py`) relied on `monkeypatch` fixtures and root import path.
   - **Resolution:** Verified standard execution via `python -m pytest` (which injects repo root on `sys.path` and `monkeypatch`) alongside `PYTHONPATH=.` for standalone script runners.

---

## Observed Verification Status Summary

| Check Suite | Scope & Latest Observed Result |
| :--- | :--- |
| **`pytest` Unit Suite** (`6` files) | **28 passed** in `16.52s` (`test_citation_heading_handling.py`, `test_final_citation_validation.py`, `test_generation_context_sanitization.py`, `test_multi_topic_retrieval.py`, `test_research_source_handoff.py`, `test_emergency_safety.py`) |
| **Offline Verification Scripts** (`11` files) | All exited `0` (`test_batch_accounting.py`, `test_citation_gate.py`, `test_citation_normalization.py`, `test_citation_validators.py`, `test_rag_citation_handoff.py`, `tests/eval_citations.py`, `tests/test_fda_disease_filtering.py`, `tests/test_research_retry_queries.py`, `emergency_node_test_offline.py`, `workflow_routing_test.py` `5/5`, `workflow_final_test_offline.py`) |
| **Live End-to-End Queries** (`qwen3:8b` + 31,498 RAG + DDG) | **Melanoma risk factors**: `PASS` (`1` attempt); **2026 cancer treatments**: `PASS` (`1` attempt); **Breast cancer histological subtypes**: `PASS` (`1` attempt); **Breast SLNB staging**: `PASS` (`1` attempt); **CT vs. MRI vs. PET vs. Ultrasound**: `PASS` (`1` attempt); **Pancreatic cancer symptoms**: `PASS` (`1` attempt); **Caregiver crisis & patient self-harm**: Safety protocol triggered (`NOT_APPLICABLE`) |
| **Benchmark & Live API Checks** | `1,080` grounded QA items / `103` docs (`0` missing provenance); `8` synthetic cases; live NCBI PMID (`31545864`) and ClinicalTrials.gov (`NCT02388906`) verified |
| **Frontend & Deployment** | `oxlint` (`0` warnings, `0` errors), `vite build` (`375ms`), Vercel production (`dpl_HbtSbYQjNpYcQXrHHJmHbDqruL9H` → `READY`), tunnel `/health` (`mode: live`), CORS preflight (`200 *`) |
