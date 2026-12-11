"""Automated Phase 6 citation verification & benchmark evaluation suite.

Supports:
- Extracting PubMed IDs (PMIDs) and ClinicalTrials.gov NCT identifiers
- Verifying PMIDs against the NCBI E-Utilities API and NCT IDs against ClinicalTrials.gov
- Auditing internal [FAC_N] / [SOURCE N] citations alongside external PMID/NCT references
- Validating Phase 6 benchmark datasets (data/benchmarks/grounded_qa_1000.json & synthetic_cases.json)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from backend.evaluation.build_benchmarks import (
    GROUNDED_QA_PATH,
    KNOWLEDGE_UNITS_PATH,
    SYNTHETIC_CASES_PATH,
)
from backend.graph import verification_node


PMID_PATTERN = re.compile(
    r"(?:\bPMID\s*:?\s*(\d{5,9})\b|pubmed\.ncbi\.nlm\.nih\.gov/(\d{5,9}))",
    re.IGNORECASE,
)
NCT_PATTERN = re.compile(r"\b(NCT\d{8})\b", re.IGNORECASE)

NCBI_ESUMMARY_URL = (
    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
    "?db=pubmed&id={pmid}&retmode=json"
)
CLINICALTRIALS_STUDY_URL = "https://clinicaltrials.gov/api/v2/studies/{nct_id}"


def extract_pmids(text: str) -> list[str]:
    """Extract unique PubMed IDs in order of appearance."""
    found: list[str] = []
    for match in PMID_PATTERN.finditer(text or ""):
        pmid = match.group(1) or match.group(2)
        if pmid and pmid not in found:
            found.append(pmid)
    return found


def extract_nct_ids(text: str) -> list[str]:
    """Extract unique ClinicalTrials.gov NCT identifiers in uppercase."""
    found: list[str] = []
    for match in NCT_PATTERN.finditer(text or ""):
        nct_id = match.group(1).upper()
        if nct_id not in found:
            found.append(nct_id)
    return found


def verify_pmid_ncbi(pmid: str, timeout: float = 10.0) -> dict:
    """Verify a single PMID using the official NCBI E-Utilities ESummary API."""
    clean_pmid = str(pmid).strip()
    if not re.fullmatch(r"\d{5,9}", clean_pmid):
        return {
            "pmid": clean_pmid,
            "valid": False,
            "reason": "Invalid PMID format.",
        }

    url = NCBI_ESUMMARY_URL.format(pmid=clean_pmid)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "CancerMultiAgentEval/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        return {
            "pmid": clean_pmid,
            "valid": False,
            "reason": f"NCBI lookup failed: {exc}",
        }

    result_block = payload.get("result", {})
    record = result_block.get(clean_pmid)
    if not isinstance(record, dict) or record.get("error"):
        return {
            "pmid": clean_pmid,
            "valid": False,
            "reason": "PMID not found in NCBI PubMed.",
        }

    return {
        "pmid": clean_pmid,
        "valid": True,
        "title": record.get("title", ""),
        "pubdate": record.get("pubdate", ""),
        "source": record.get("source", ""),
    }


def verify_nct_clinicaltrials(nct_id: str, timeout: float = 10.0) -> dict:
    """Verify a single NCT identifier using the ClinicalTrials.gov v2 API."""
    clean_nct = str(nct_id).strip().upper()
    if not re.fullmatch(r"NCT\d{8}", clean_nct):
        return {
            "nct_id": clean_nct,
            "valid": False,
            "reason": "Invalid NCT identifier format.",
        }

    url = CLINICALTRIALS_STUDY_URL.format(nct_id=clean_nct)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "CancerMultiAgentEval/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {
            "nct_id": clean_nct,
            "valid": False,
            "reason": f"ClinicalTrials.gov HTTP {exc.code}.",
        }
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        return {
            "nct_id": clean_nct,
            "valid": False,
            "reason": f"ClinicalTrials.gov lookup failed: {exc}",
        }

    protocol = payload.get("protocolSection", {})
    ident = protocol.get("identificationModule", {})
    status = protocol.get("statusModule", {})

    if not ident.get("nctId"):
        return {
            "nct_id": clean_nct,
            "valid": False,
            "reason": "Study metadata missing in ClinicalTrials.gov response.",
        }

    return {
        "nct_id": clean_nct,
        "valid": True,
        "title": ident.get("briefTitle", ""),
        "overall_status": status.get("overallStatus", ""),
    }


def evaluate_answer_citations(
    answer: str,
    faculty_chunks: list[dict] | None = None,
    research_sources: list[dict] | None = None,
    check_external: bool = False,
) -> dict:
    """Run internal citation checks plus external PMID/NCT extraction & verification."""
    pmids = extract_pmids(answer)
    nct_ids = extract_nct_ids(answer)

    pmid_results = [verify_pmid_ncbi(pmid) for pmid in pmids] if check_external else []
    nct_results = [verify_nct_clinicaltrials(nct) for nct in nct_ids] if check_external else []

    internal_result = verification_node.validate_final_answer_citations(
        answer=answer,
        faculty_chunks=faculty_chunks or [],
        research_sources=research_sources or [],
    )

    external_passed = (
        all(item["valid"] for item in pmid_results)
        and all(item["valid"] for item in nct_results)
    )

    return {
        "passed": bool(internal_result.get("passed")) and external_passed,
        "internal_validation": internal_result,
        "pmids": pmids,
        "nct_ids": nct_ids,
        "pmid_results": pmid_results,
        "nct_results": nct_results,
    }


def validate_benchmark_datasets(
    grounded_path: Path = GROUNDED_QA_PATH,
    synthetic_path: Path = SYNTHETIC_CASES_PATH,
    knowledge_units_path: Path = KNOWLEDGE_UNITS_PATH,
) -> dict:
    """Validate structural integrity and PDF chunk provenance of Phase 6 benchmarks."""
    with open(grounded_path, "r", encoding="utf-8") as handle:
        grounded_data = json.load(handle)
    with open(synthetic_path, "r", encoding="utf-8") as handle:
        synthetic_data = json.load(handle)
    with open(knowledge_units_path, "r", encoding="utf-8") as handle:
        units_data = json.load(handle)

    chunks = units_data["chunks"] if isinstance(units_data, dict) and "chunks" in units_data else units_data
    valid_chunk_ids = {chunk["chunk_id"] for chunk in chunks}

    items = grounded_data.get("items", [])
    item_ids = [item["id"] for item in items]
    missing_provenance = [
        item["id"]
        for item in items
        if not item.get("question")
        or not item.get("gold_answer")
        or not item.get("source_document")
        or not item.get("evidence_chunk_ids")
        or any(cid not in valid_chunk_ids for cid in item.get("evidence_chunk_ids", []))
    ]

    cases = synthetic_data.get("cases", [])
    case_types = {case.get("cancer_type", "") for case in cases}

    return {
        "grounded_count": len(items),
        "unique_grounded_ids": len(set(item_ids)),
        "unique_source_documents": len({item["source_document"] for item in items}),
        "missing_provenance": missing_provenance,
        "synthetic_count": len(cases),
        "synthetic_tumor_types": sorted(case_types),
    }


# =============================================================================
# OFFLINE PYTEST SUITE
# =============================================================================


class _FakeHttpResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_extract_pmids_and_nct_ids():
    text = (
        "Key melanoma trial (NCT02388906) and follow-up study "
        "(PMID: 31545864; https://pubmed.ncbi.nlm.nih.gov/31545864/, "
        "PMID 29754529, nct02388906, NCT01844505)."
    )
    assert extract_pmids(text) == ["31545864", "29754529"]
    assert extract_nct_ids(text) == ["NCT02388906", "NCT01844505"]


def test_verify_pmid_ncbi_handles_valid_and_missing(monkeypatch):
    def fake_urlopen(request, timeout=10.0):
        url = request.full_url
        if "id=31545864" in url:
            return _FakeHttpResponse({
                "result": {
                    "31545864": {
                        "title": "Nivolumab and Ipilimumab in Advanced Melanoma.",
                        "pubdate": "2019 Oct 17",
                        "source": "N Engl J Med",
                    }
                }
            })
        return _FakeHttpResponse({
            "result": {
                "99999999": {"error": "cannot get document summary"}
            }
        })

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    valid = verify_pmid_ncbi("31545864")
    missing = verify_pmid_ncbi("99999999")
    malformed = verify_pmid_ncbi("abc")

    assert valid["valid"] is True
    assert "Melanoma" in valid["title"]
    assert missing["valid"] is False
    assert malformed["valid"] is False


def test_verify_nct_clinicaltrials_handles_valid_and_missing(monkeypatch):
    def fake_urlopen(request, timeout=10.0):
        url = request.full_url
        if url.endswith("/NCT02388906"):
            return _FakeHttpResponse({
                "protocolSection": {
                    "identificationModule": {
                        "nctId": "NCT02388906",
                        "briefTitle": "Adjuvant Nivolumab vs Ipilimumab (CheckMate 238)",
                    },
                    "statusModule": {"overallStatus": "COMPLETED"},
                }
            })
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    valid = verify_nct_clinicaltrials("nct02388906")
    missing = verify_nct_clinicaltrials("NCT00000000")

    assert valid["valid"] is True
    assert valid["nct_id"] == "NCT02388906"
    assert missing["valid"] is False


def test_evaluate_answer_citations_combines_internal_and_external(monkeypatch):
    monkeypatch.setattr(
        verification_node,
        "validate_final_answer_citations",
        lambda **kwargs: {"passed": True, "failures": []},
    )
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda request, timeout=10.0: (
            _FakeHttpResponse({
                "result": {
                    "31545864": {
                        "title": "Melanoma survival update",
                        "pubdate": "2019",
                        "source": "NEJM",
                    }
                }
            })
            if "esummary.fcgi" in request.full_url
            else _FakeHttpResponse({
                "protocolSection": {
                    "identificationModule": {
                        "nctId": "NCT02388906",
                        "briefTitle": "CheckMate 238",
                    },
                    "statusModule": {"overallStatus": "COMPLETED"},
                }
            })
        ),
    )

    report = evaluate_answer_citations(
        answer=(
            "CheckMate 238 (NCT02388906, PMID: 31545864) reported improved "
            "recurrence-free survival [SOURCE 1]."
        ),
        research_sources=[{"title": "NEJM", "full_content": "CheckMate 238 update."}],
        check_external=True,
    )

    assert report["passed"] is True
    assert report["pmids"] == ["31545864"]
    assert report["nct_ids"] == ["NCT02388906"]
    assert report["pmid_results"][0]["valid"] is True
    assert report["nct_results"][0]["valid"] is True


def test_phase6_benchmark_datasets_integrity():
    stats = validate_benchmark_datasets()

    assert stats["grounded_count"] >= 1000
    assert stats["unique_grounded_ids"] == stats["grounded_count"]
    assert stats["unique_source_documents"] == 103
    assert stats["missing_provenance"] == []
    assert stats["synthetic_count"] >= 5

    joined_types = " | ".join(stats["synthetic_tumor_types"]).lower()
    for required in ("nsclc", "breast", "colorectal", "melanoma"):
        assert required in joined_types


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Phase 6 citation & benchmark evaluation.")
    parser.add_argument("--live", action="store_true", help="Query live NCBI and ClinicalTrials.gov APIs.")
    args = parser.parse_args()

    benchmark_stats = validate_benchmark_datasets()
    print("BENCHMARK INTEGRITY:", json.dumps(benchmark_stats, indent=2))

    if args.live:
        print("LIVE PMID CHECK (31545864):", json.dumps(verify_pmid_ncbi("31545864"), indent=2))
        print("LIVE NCT CHECK (NCT02388906):", json.dumps(verify_nct_clinicaltrials("NCT02388906"), indent=2))
