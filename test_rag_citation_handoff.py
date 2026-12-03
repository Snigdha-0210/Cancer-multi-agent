import backend.graph.rag_node as rag_node

# Replace the RAG function temporarily with a controlled result.
rag_node.answer_with_rag = lambda question: {
    "answer": "UV exposure increases melanoma risk.",
    "sources": [],
    "citation_validation": {"valid_ids": ["FAC_1"]},
    "citation_validation_passed": True,
}

state = {
    "question": "What increases melanoma risk?",
    "errors": [],
}

result = rag_node.rag_node(state)

print(
    "FACULTY CITATION FLAG:",
    result.get("faculty_citation_validation_passed"),
)
print(
    "EXPECTED: True",
)

assert result.get("faculty_citation_validation_passed") is True
print("TEST PASSED")
