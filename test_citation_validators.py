from backend.rag import rag_agent as rag

# Synthetic source: tests citation logic, not medical accuracy.
chunks = [
    {
        "document": "test.pdf",
        "page_start": 10,
        "page_end": 10,
        "text": "Ultraviolet exposure increases melanoma risk.",
    }
]

# Prevent actual Ollama requests.
rag.ask_ollama = lambda *args, **kwargs: "SUPPORTED"


def run_test(name, condition):
    assert condition, f"FAILED: {name}"
    print(f"PASS: {name}")


# TEST 1: Valid inline citation
result = rag.validate_faculty_citations(
    "UV exposure increases melanoma risk. [FAC_1]",
    chunks,
)
run_test(
    "Valid inline citation",
    result["valid_ids"] == ["FAC_1"]
    and result["invalid_ids"] == [],
)

# TEST 2: Invalid citation ID
result = rag.validate_faculty_citations(
    "UV exposure increases melanoma risk. [FAC_9]",
    chunks,
)
run_test(
    "Invalid citation ID",
    result["valid_ids"] == []
    and result["invalid_ids"] == ["FAC_9"],
)

# TEST 3: Citation on standalone Source line
result = rag.validate_faculty_citations(
    "UV exposure increases melanoma risk.\nSource: [FAC_1]",
    chunks,
)
run_test(
    "Standalone Source citation rejected",
    result["valid_ids"] == []
    and result["invalid_ids"] == ["FAC_1"],
)

# TEST 4: Uncited medical statement
result = rag.validate_citation_support(
    "UV exposure increases melanoma risk.",
    chunks,
)
run_test(
    "Uncited factual statement detected",
    result["results"] == []
    and result["uncited_claims"] == ["UV exposure increases melanoma risk."],
)

# TEST 5: Heading followed by cited factual statement
result = rag.validate_citation_support(
    "## Risk factors\nUV exposure increases melanoma risk. [FAC_1]",
    chunks,
)
run_test(
    "Heading followed by cited statement",
    result["uncited_claims"] == []
    and len(result["supported"]) == 1
    and result["supported"][0]["citation_id"] == "FAC_1",
)

# TEST 6: Uncited transition sentence detected by strict validator
result = rag.validate_citation_support(
    "UV exposure increases melanoma risk. [FAC_1]\n"
    "The following section discusses prevention.",
    chunks,
)
run_test(
    "Uncited transition detected",
    len(result["supported"]) == 1
    and result["uncited_claims"] == ["The following section discusses prevention."],
)

print("\nALL CITATION REGRESSION TESTS PASSED")
