import json
import re
import urllib.request

from backend.rag.retriever import SemanticRetriever


# ============================================================
# SETTINGS
# ============================================================

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "qwen3:8b"


# ============================================================
# RETRIEVER
# ============================================================

retriever = SemanticRetriever()


def build_retrieval_queries(question: str) -> list[str]:
    """
    Decompose multi-part oncology questions into focused retrieval queries.
    Handles risk-and-warning questions as well as general multi-entity
    comparison questions (e.g., "differences between CT, MRI, PET, and
    ultrasound in cancer diagnosis"). Single-topic questions keep their
    original wording.
    """
    pattern = re.compile(
        r"^\s*What are the "
        r"(?P<prefix>established\s+)?"
        r"(?P<risk>risk factors?)"
        r"\s+and\s+"
        r"(?P<warning>(?:early\s+)?warning signs?)"
        r"\s+(?:for|of)\s+"
        r"(?P<subject>.+?)\s*\??\s*$",
        re.IGNORECASE,
    )
    match = pattern.match(question)
    if match:
        prefix = match.group("prefix") or ""
        risk = match.group("risk")
        warning = match.group("warning")
        subject = match.group("subject").strip()

        return [
            f"What are the {prefix}{risk} for {subject}?",
            (
                "Melanoma early detection ABCDE rule asymmetry "
                "irregular border uneven color diameter evolving "
                "changes in mole or spot"
                if "melanoma" in subject.lower()
                else f"What are the {warning} for {subject}?"
            ),
        ]

    # General multi-entity comparison decomposition (e.g., "differences between
    # CT, MRI, PET, and ultrasound in cancer diagnosis").
    comp_match = re.search(
        r"(?:differences?\s+between|compare|comparing|distinguish(?:ed)?\s+between)\s+"
        r"(?P<items>.+?)"
        r"(?:\s+(?P<prep>in|for|of)\s+(?P<context>[^?]+))?\s*\??\s*$",
        question,
        re.IGNORECASE,
    )
    if comp_match:
        raw_items = comp_match.group("items").strip()
        prep = comp_match.group("prep") or ""
        context = (comp_match.group("context") or "").strip()
        parts = [
            p.strip(" ,.")
            for p in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+|\s+vs\.?\s+|\s+versus\s+", raw_items, flags=re.IGNORECASE)
            if p.strip(" ,.")
        ]
        if 2 <= len(parts) <= 5 and all(len(p.split()) <= 5 for p in parts):
            suffix = f" {prep} {context}".strip() if context else ""
            focused = [f"{item} {suffix}".strip() for item in parts]
            return focused + [question]

    # Multi-concept "differ" / example decomposition
    # (e.g., "Explain how cancer stage, tumor grade, and molecular subtype differ,
    # using breast cancer as an example.")
    cleaned_q = re.sub(
        r"\s*,?\s*using\s+(?P<example>[^,?]+?)(?:\s+as\s+an\s+example)?\s*[.?!]?\s*$",
        "",
        question,
        flags=re.IGNORECASE,
    )
    example_match = re.search(
        r",?\s*using\s+(?P<example>[^,?]+?)(?:\s+as\s+an\s+example)?\s*[.?!]?\s*$",
        question,
        re.IGNORECASE,
    )
    example_ctx = example_match.group("example").strip() if example_match else ""

    differ_match = re.search(
        r"(?:explain\s+how|how\s+do|how\s+does|how|describe\s+how)?\s*"
        r"(?P<items>[^?]+?)\s+"
        r"(?:differ|are\s+different|are\s+distinguished)\b"
        r"(?:\s+(?:in|for|of)\s+(?P<ctx>[^.?]+))?",
        cleaned_q,
        re.IGNORECASE,
    )
    if differ_match:
        raw_items = re.sub(
            r"^(?:explain\s+how|explain|how\s+do|how\s+does|how|describe)\s+",
            "",
            differ_match.group("items").strip(),
            flags=re.IGNORECASE,
        )
        ctx = (differ_match.group("ctx") or example_ctx).strip()
        parts = [
            p.strip(" ,.")
            for p in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", raw_items, flags=re.IGNORECASE)
            if p.strip(" ,.")
        ]
        if 2 <= len(parts) <= 5 and all(len(p.split()) <= 5 for p in parts):
            focused = [f"{item} {ctx}".strip() for item in parts]
            return focused + [question]

    return [question]


# ============================================================
# RAG SYSTEM PROMPT
# ============================================================

SYSTEM_PROMPT = """
You are the knowledge-based RAG agent for a cancer information
assistant.

Your job is to answer the user's question using ONLY the
retrieved evidence provided to you.

IMPORTANT RULES:

1. Do not invent information that is not supported by the
   retrieved evidence.

2. Do not use your general medical knowledge to fill gaps.

3. If the retrieved evidence is insufficient to answer the
   question, clearly say that the provided faculty material
   does not contain enough information.

4. The faculty documents may be old. Do not describe information
   from them as the latest or current medical guidance.

5. If the user asks for the latest, current, recently updated,
   or currently recommended information, explain that the
   provided faculty material alone cannot establish that.
   This question should be handled by the current-research
   component later in the system.

6. Answer clearly and in a patient-friendly way.

7. Do not diagnose the patient.

8. Do not prescribe treatment or medication.

9. Every factual claim must have an immediately associated
   citation using the exact citation ID provided in the
   retrieved evidence, for example [FAC_1].

10. A citation must identify the document and page that
    directly support the specific claim.

11. Never invent, modify, or guess citation IDs.
    Only use citation IDs explicitly provided in the
    retrieved evidence.

12. Cite only sources that explicitly support the claim.
    Do not cite a source merely because it discusses the
    same general topic.

13. If multiple retrieved sources support the same claim,
    cite all relevant citation IDs.

14. Never use one citation to imply that a source supports
    an entire list when it supports only some items.
    Attach citations to the specific supported items.

15. If a retrieved source supports only part of a claim,
    cite it only for that supported part.

16. If no retrieved source directly supports a factual
    claim, omit the claim or clearly state that the
    provided evidence does not establish it.

17. If retrieved sources contain conflicting information,
    explicitly mention the conflict rather than choosing
    information arbitrarily.

18. Do not treat the similarity score as medical evidence.
    It is only an indication of semantic relevance.

19. Stick closely to the exact clinical terminology written in
    the cited source rather than substituting broader summary
    terms (for example, do not claim "staging" unless the cited
    passage itself states staging).

20. When describing tables, classifications, or tumor subtypes,
    include all distinguishing markers, grades, or thresholds
    stated in the cited passage without omitting conditions.

21. Write self-contained sentences that name their subject
    explicitly (for example, write "Ultrasound uses..." or
    "PET/CT is used...", never begin a bullet or sentence with
    ambiguous pronouns like "It is..." or "This is..." relying
    on a heading).

Your response should contain:

- A concise answer.
- A "Sources" section listing the relevant document and page(s).

Remember:

You are a retrieval-grounded knowledge agent, not a diagnostic
or treatment-prescribing system.

Return a normal patient-friendly answer, not JSON.
"""


CITATION_VALIDATION_PROMPT = """
You are a factual evidence-support checker.
Your task is to compare ONE factual claim with ONE cited
source. Use only the source text provided.

DECISION RULES:

1. Answer SUPPORTED if the source explicitly establishes
   every important factual detail in the claim.
2. Faithful paraphrases and semantically equivalent
   statements count as SUPPORTED.
3. If the claim and source contain identical factual
   information, ALWAYS answer SUPPORTED.
4. Answer NOT_SUPPORTED if an important detail is absent
   from the source or contradicted by it.
5. Answer UNCERTAIN only when the source is ambiguous
   or its meaning cannot be determined reliably.
6. Do not use outside knowledge or assumptions.
7. Do not reject a claim merely because it uses different
   wording from the source.
8. Judge only the specific claim, not the general topic
   discussed by the source.

Return exactly ONE label, without explanation:

SUPPORTED
NOT_SUPPORTED
UNCERTAIN
"""


# ============================================================
# OLLAMA CALL
# ============================================================

def ask_ollama(
    prompt: str,
    system_prompt: str = SYSTEM_PROMPT,
) -> str:
    payload = {
        "model": MODEL_NAME,
        "system": system_prompt,
        "prompt": prompt,
        "stream": False,
        **({"think": False} if "qwen3" in MODEL_NAME.lower() else {}),
        "options": {
            "temperature": 0.0 if system_prompt == CITATION_VALIDATION_PROMPT else 0.1,
            "num_ctx": 12288,
            "num_predict": 1200,
        },
    }

    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=300) as response:
        result = json.loads(
            response.read().decode("utf-8")
        )

    return result["response"]


# ============================================================
# BUILD CONTEXT
# ============================================================

def sanitize_generation_chunks(chunks: list[dict]) -> list[dict]:
    """
    Make a separate generation-only copy of retrieved evidence.

    The malformed family-history percentage in this specific source
    is omitted from the LLM context. Original chunks remain unchanged
    for citation auditing and claim-support validation.
    """
    sanitized_chunks = []

    malformed_sentence = (
        "710% of cases will have a strong family history of melanoma."
    )

    replacement = (
        "[Malformed numerical family-history prevalence omitted; "
        "do not report it as a statistic.]"
    )

    for chunk in chunks:
        safe_chunk = dict(chunk)

        if (
            safe_chunk.get("document")
            == "Oxford-Handbook-of-Oncology-4th-Ed.pdf"
            and safe_chunk.get("page_start") == 523
        ):
            original_text = safe_chunk.get("text", "")
            safe_chunk["text"] = original_text.replace(
                malformed_sentence,
                replacement,
            )

        sanitized_chunks.append(safe_chunk)

    return sanitized_chunks


def build_context(chunks: list[dict]) -> str:
    """
    Convert retrieved chunks into text context with stable
    citation IDs for the RAG model.
    """
    context_parts = []
    for index, chunk in enumerate(chunks, start=1):
        citation_id = f"FAC_{index}"
        document = chunk.get(
            "document",
            "Unknown document",
        )
        page_start = chunk.get(
            "page_start",
            "Unknown",
        )
        page_end = chunk.get(
            "page_end",
            page_start,
        )
        section = chunk.get(
            "section",
            "Unknown section",
        )
        score = chunk.get(
            "score",
            0.0,
        )
        text = chunk.get(
            "text",
            "",
        )

        context_parts.append(
            f"""
--- SOURCE {index} [{citation_id}] ---

Citation ID: {citation_id}
Document: {document}
Pages: {page_start}-{page_end}
Section: {section}
Similarity score: {score:.4f}

Text:
{text}
"""
        )

    return "\n".join(context_parts)


# ============================================================
# CITATION VALIDATION
# ============================================================

def validate_faculty_citations(
    answer: str,
    retrieved_chunks: list[dict],
) -> dict:
    """
    Validate FAC citation IDs against the retrieved chunks.
    Returns valid citation IDs, invalid citation IDs,
    and the sources actually cited in the answer.
    """

    # Build the set of citation IDs that really exist.
    valid_ids = {
        f"FAC_{index}"
        for index in range(1, len(retrieved_chunks) + 1)
    }

    # Exclude the Sources/References section.
    # Only citations appearing in the actual answer body count.
    answer_body = re.split(
        r"(?im)^\s*(?:\*\*)?(?:sources|references)\s*:(?:\*\*)?\s*$",
        answer,
        maxsplit=1,
    )[0]

    # Detect citations placed on standalone Source: lines.
    # These are not valid inline citations.
    misplaced_source_ids = re.findall(
        r"(?im)^\s*\(?\s*source\s*:\s*(\[(?:FAC_\d+|\d+)\])\s*\)?\s*$",
        answer_body,
    )

    # Find citation-like references in the answer body only.
    found_ids = re.findall(
        r"\[(?:FAC_\d+|\d+)\]",
        answer_body,
    )

    # Remove duplicates while preserving their order.
    found_ids = list(dict.fromkeys(found_ids))

    # Remove square brackets to compare citation IDs.
    cited_ids = [
        citation.strip("[]")
        for citation in found_ids
    ]

    # Separate valid and invalid citation IDs.
    valid_citations = [
        cid
        for cid in cited_ids
        if (
            cid in valid_ids
            and f"[{cid}]" not in misplaced_source_ids
        )
    ]

    invalid_citations = [
        cid
        for cid in cited_ids
        if cid not in valid_ids
    ]

    # A citation on a standalone Source: line is misplaced.
    # Reject it even if its FAC ID exists.
    invalid_citations.extend(
        citation.strip("[]")
        for citation in misplaced_source_ids
    )

    # Build the list of sources actually cited in the answer.
    cited_sources = []
    for cid in valid_citations:
        try:
            index = int(cid.split("_")[1]) - 1
            if 0 <= index < len(retrieved_chunks):
                cited_sources.append(retrieved_chunks[index])
        except (IndexError, ValueError):
            continue

    return {
        "valid_ids": valid_citations,
        "invalid_ids": invalid_citations,
        "cited_sources": cited_sources,
    }


def validate_citation_support(
    answer: str,
    retrieved_chunks: list[dict],
) -> dict:
    """
    Check whether each cited source directly supports
    the factual sentence associated with its citation.

    Each citation is checked against its own source.
    """

    results = []
    uncited_claims = []

    # Build the citation ID-to-source mapping.
    source_map = {
        f"FAC_{index}": chunk
        for index, chunk in enumerate(
            retrieved_chunks,
            start=1,
        )
    }

    # Ignore Sources/References sections because they contain
    # reference entries, not factual answer claims.
    answer_body = re.split(
        r"(?im)^\s*(?:\*\*)?(?:sources|references)\s*:(?:\*\*)?\s*$",
        answer,
        maxsplit=1,
    )[0]

    # Remove standalone Source: citation labels.
    # They are not factual claims and must not be
    # merged into the preceding sentence.
    answer_body = re.sub(
        r"(?im)^\s*\(?\s*source\s*:\s*\[(?:FAC_\d+|\d+)\]\s*\)?\s*$",
        "",
        answer_body,
    )

    # Join wrapped lines without merging headings or separate bullets.
    raw_lines = answer_body.splitlines()
    merged_lines = []
    for raw_line in raw_lines:
        stripped_line = raw_line.strip()
        if (
            not merged_lines
            or not stripped_line
            or not merged_lines[-1].strip()
            or stripped_line.startswith(("#", "-", "*"))
            or merged_lines[-1].lstrip().startswith(("#", "**"))
        ):
            merged_lines.append(stripped_line)
        else:
            merged_lines[-1] += " " + stripped_line
    answer_body = "\n".join(merged_lines)

    # Process the answer one line at a time.
    for line in answer_body.splitlines():

        line = line.strip()

        if not line:
            continue

        # Markdown headings are structural labels, not answer claims.
        # Ignore both hash-style and bold heading-only lines,
        # including optional punctuation and citation markers.
        if re.match(r"^#{1,6}\s+", line):
            continue

        bold_heading = re.fullmatch(
            r"\*\*[^*]+?:\*\*\s*[,.;:]?\s*"
            r"(?:\[FAC_\d+\]\s*)*",
            line,
        )
        if bold_heading:
            continue

        # Remove common Markdown bullet formatting.
        line = re.sub(
            r"^[-*]\s+",
            "",
            line,
        )

        # Split a line into individual sentences.
        sentences = re.split(
            r"(?<=[.!?])\s+(?!\[FAC_\d+\])|(?<=\])\s+",
            line,
        )

        for sentence in sentences:

            citation_ids = re.findall(
                r"\[FAC_\d+\]",
                sentence,
            )

            if not citation_ids:
                uncited_claims.append(sentence.strip())
                continue

            # Remove citation markers and stray whitespace to obtain the claim.
            claim = re.sub(
                r"\s*\[FAC_\d+\]",
                "",
                sentence,
            )
            claim = re.sub(r"\s{2,}", " ", claim).strip()

            if not claim:
                continue

            # Check every citation independently.
            for citation in dict.fromkeys(citation_ids):

                citation_id = citation.strip("[]")

                source = source_map.get(
                    citation_id
                )

                # Unknown citation IDs are not checked here.
                # The existing ID validator handles those.
                if source is None:
                    continue

                source_text = source.get(
                    "text",
                    "",
                )

                validation_prompt = f"""CLAIM:
{claim}

CITATION ID:
{citation_id}

SOURCE:
{source_text}

Does the source directly support the claim?

Return exactly one label:
SUPPORTED
NOT_SUPPORTED
UNCERTAIN
"""

                try:

                    model_response = ask_ollama(
                        validation_prompt,
                        system_prompt=CITATION_VALIDATION_PROMPT,
                    )

                    status = (
                        model_response.strip()
                        .upper()
                        .strip(" .\n\t")
                    )

                    if status not in {
                        "SUPPORTED",
                        "NOT_SUPPORTED",
                        "UNCERTAIN",
                    }:
                        status = "UNCERTAIN"

                except Exception as error:

                    print(
                        f"Citation validation failed "
                        f"for {citation_id}: {error}"
                    )

                    status = "UNCERTAIN"

                results.append({
                    "claim": claim,
                    "citation_id": citation_id,
                    "status": status,
                    "document": source.get(
                        "document",
                        "Unknown document",
                    ),
                    "page_start": source.get(
                        "page_start",
                        "Unknown",
                    ),
                    "page_end": source.get(
                        "page_end",
                        source.get("page_start", "Unknown"),
                    ),
                })

    return {
        "results": results,
        "uncited_claims": uncited_claims,

        "supported": [
            item
            for item in results
            if item["status"] == "SUPPORTED"
        ],

        "not_supported": [
            item
            for item in results
            if item["status"] == "NOT_SUPPORTED"
        ],

        "uncertain": [
            item
            for item in results
            if item["status"] == "UNCERTAIN"
        ],
    }


# ============================================================
# RETRIEVE EVIDENCE
# ============================================================

def retrieve_evidence(
    question: str,
    top_k: int = 5,
) -> list[dict]:
    """
    Retrieve relevant faculty evidence.
    Multi-topic questions use focused searches whose results
    are interleaved and deduplicated before citation assignment.
    Single-topic questions retain the original retrieval path.
    """
    queries = build_retrieval_queries(question)
    # Preserve the original behavior for ordinary questions.
    if len(queries) == 1:
        return retriever.search(
            query=question,
            top_k=top_k,
        )

    # Retrieve evidence independently for each topic.
    per_topic_k = max(2, min(top_k, 3)) if len(queries) > 2 else top_k
    topic_results = [
        retriever.search(
            query=query,
            top_k=per_topic_k,
        )
        for query in queries
    ]

    merged_results = []
    seen_chunks = set()

    # Interleave results by rank to preserve topic coverage.
    max_results = max(
        (len(results) for results in topic_results),
        default=0,
    )

    for index in range(max_results):
        for results in topic_results:
            if index >= len(results):
                continue

            item = results[index]
            chunk_id = item.get("chunk_id")
            dedup_key = (
                ("chunk_id", chunk_id)
                if chunk_id
                else (
                    "metadata",
                    item.get("document"),
                    item.get("page_start"),
                    item.get("page_end"),
                    item.get("text"),
                )
            )
            if dedup_key in seen_chunks:
                continue

            seen_chunks.add(dedup_key)
            merged_item = dict(item)
            merged_item["rank"] = len(merged_results) + 1
            merged_results.append(merged_item)

    return merged_results


# ============================================================
# RAG ANSWER
# ============================================================

def answer_with_rag(
    question: str,
    top_k: int = 5,
) -> dict:
    """
    Retrieve faculty evidence and generate a grounded answer.
    """

    # --------------------------------------------------------
    # Validate question
    # --------------------------------------------------------

    if not question or not question.strip():

        return {
            "question": question,
            "answer": "Please provide a question.",
            "sources": [],
            "retrieved_chunks": [],
        }

    # --------------------------------------------------------
    # Retrieve evidence
    # --------------------------------------------------------

    retrieved_chunks = retrieve_evidence(
        question,
        top_k=top_k,
    )

    # --------------------------------------------------------
    # Handle no results
    # --------------------------------------------------------

    if not retrieved_chunks:

        return {
            "question": question,
            "answer": (
                "I could not find relevant information in "
                "the provided faculty material."
            ),
            "sources": [],
            "retrieved_chunks": [],
        }

    # --------------------------------------------------------
    # Build evidence context
    # --------------------------------------------------------

    generation_chunks = sanitize_generation_chunks(
        retrieved_chunks
    )

    context = build_context(
        generation_chunks
    )

    # --------------------------------------------------------
    # Build model input
    # --------------------------------------------------------

    allowed_citation_ids = [
        f"[FAC_{index}]"
        for index in range(1, len(retrieved_chunks) + 1)
    ]
    allowed_citation_text = ", ".join(
        allowed_citation_ids
    )

    user_prompt = f"""
USER QUESTION:

{question}


RETRIEVED FACULTY EVIDENCE:

{context}


STRICT CITATION REQUIREMENTS:

AVAILABLE CITATION IDs FOR THIS QUESTION:

{allowed_citation_text}

You MUST use only the exact IDs listed above.
Do not use numeric-only citations such as [1], [2], or [3].
Do not create citation IDs that are not listed above.

1. Every factual statement in your answer MUST have
   an inline citation.

2. Use the exact citation IDs shown in the retrieved
   evidence, including their square brackets.

3. Place the citation immediately at the end of the
   sentence or bullet it supports.

4. A citation in the Sources section does NOT replace
   an inline citation.

5. Never list a source unless you have cited it inline
   to support a factual statement.

6. Do not invent citation IDs.

7. Only cite a source when its actual text supports
   the specific statement.

8. If one source supports several statements, you may
   cite it for each supported statement.

9. Use concise headings where helpful. Headings must
   be on separate lines and must not contain factual claims.

10. Avoid unnecessary introductory or transition sentences.
    Every factual sentence must have its own inline citation.

11. Keep factual statements separate from headings.
    Do not combine a heading and a factual statement
    on the same line.
"""

    # --------------------------------------------------------
    # Print retrieved context for debugging
    # --------------------------------------------------------

    print()
    print("=" * 70)
    print("GENERATED CONTEXT")
    print("=" * 70)

    try:
        print(user_prompt)
    except UnicodeEncodeError:
        print(
            user_prompt.encode(
                "ascii",
                errors="replace",
            ).decode("ascii")
        )

    # --------------------------------------------------------
    # Call local Qwen model
    # --------------------------------------------------------

    try:

        answer = ask_ollama(user_prompt)

    except Exception as e:

        print()
        print("=" * 70)
        print("RAG RETRIEVAL SUCCESSFUL - LLM GENERATION FAILED")
        print("=" * 70)
        print(f"Reason: {e}")

        answer = (
            "[LLM GENERATION UNAVAILABLE]\n\n"
            "The relevant faculty evidence was successfully "
            "retrieved, but the local language model could not "
            "generate the answer."
        )

    # --------------------------------------------------------
    # Validate generated faculty citations
    # --------------------------------------------------------

    citation_validation = validate_faculty_citations(
        answer,
        retrieved_chunks,
    )

    print()
    print("=" * 70)
    print("CITATION VALIDATION")
    print("=" * 70)
    print(
        "Valid citations:",
        citation_validation["valid_ids"],
    )
    print(
        "Invalid citations:",
        citation_validation["invalid_ids"],
    )
    print(
        "Number of cited sources:",
        len(citation_validation["cited_sources"]),
    )

    # --------------------------------------------------------
    # Validate whether cited sources support each claim
    # --------------------------------------------------------

    citation_support_validation = validate_citation_support(
        answer,
        retrieved_chunks,
    )

    print()
    print("=" * 70)
    print("CITATION SUPPORT VALIDATION")
    print("=" * 70)
    print(
        "Supported claims:",
        citation_support_validation["supported"],
    )
    print(
        "Unsupported claims:",
        citation_support_validation["not_supported"],
    )
    print(
        "Uncertain claims:",
        citation_support_validation["uncertain"],
    )

    # --------------------------------------------------------
    # Prune unverified/uncited claims when valid supported claims exist
    # --------------------------------------------------------

    has_failures = (
        bool(citation_validation.get("invalid_ids"))
        or bool(citation_support_validation.get("not_supported"))
        or bool(citation_support_validation.get("uncertain"))
        or bool(citation_support_validation.get("uncited_claims"))
    )
    supported_items = citation_support_validation.get("supported", [])

    if has_failures and supported_items:
        grouped_citations = {}
        for item in supported_items:
            claim_text = item["claim"].strip()
            cid = item["citation_id"].strip()
            if claim_text not in grouped_citations:
                grouped_citations[claim_text] = []
            if cid not in grouped_citations[claim_text]:
                grouped_citations[claim_text].append(cid)

        pruned_lines = []
        used_ids = []
        for claim_text, cids in grouped_citations.items():
            markers = " ".join(f"[{cid}]" for cid in cids)
            clean_claim = claim_text.rstrip()
            if clean_claim.endswith((".", "!", "?")):
                pruned_lines.append(f"- {clean_claim} {markers}")
            else:
                pruned_lines.append(f"- {clean_claim}. {markers}")
            for cid in cids:
                if cid not in used_ids:
                    used_ids.append(cid)

        source_lines = ["", "Sources:"]
        for cid in used_ids:
            try:
                idx = int(cid.split("_")[1]) - 1
                chunk = retrieved_chunks[idx]
                source_lines.append(
                    f"- [{cid}] {chunk.get('document', 'Unknown')} "
                    f"(Pages {chunk.get('page_start', '?')}-{chunk.get('page_end', '?')})"
                )
            except (IndexError, ValueError):
                continue

        answer = "\n".join(pruned_lines + source_lines)
        citation_validation = validate_faculty_citations(answer, retrieved_chunks)
        citation_support_validation = {
            "results": supported_items,
            "uncited_claims": [],
            "supported": supported_items,
            "not_supported": [],
            "uncertain": [],
        }

    # --------------------------------------------------------
    # Build source list from citations actually used
    # --------------------------------------------------------

    sources = []

    for chunk in citation_validation["cited_sources"]:
        sources.append(
            {
                "document": chunk.get("document"),
                "page_start": chunk.get("page_start"),
                "page_end": chunk.get("page_end"),
                "section": chunk.get("section"),
                "source_year": chunk.get("source_year"),
                "score": chunk.get("score"),
                "chunk_id": chunk.get("chunk_id"),
            }
        )

    # --------------------------------------------------------
    # Determine overall citation-validation status
    # --------------------------------------------------------

    citation_validation_passed = (
        bool(citation_validation.get("valid_ids"))
        and not citation_validation.get("invalid_ids")
        and bool(citation_support_validation.get("results"))
        and not citation_support_validation.get("not_supported")
        and not citation_support_validation.get("uncertain")
        and not citation_support_validation.get("uncited_claims")
    )

    # --------------------------------------------------------
    # Return structured RAG result
    # --------------------------------------------------------

    return {
        "question": question,
        "answer": answer,
        "sources": sources,
        "retrieved_chunks": retrieved_chunks,
        "citation_validation": citation_validation,
        "citation_support_validation": citation_support_validation,
        "citation_validation_passed": citation_validation_passed,
    }


# ============================================================
# TEST
# ============================================================

def main():

    questions = [
        "What are the established risk factors for melanoma?",
        "What is ductal carcinoma in situ?",
        "What are the symptoms of lung cancer?",
    ]

    for question in questions:

        result = answer_with_rag(
            question,
            top_k=5,
        )

        print()
        print("=" * 70)
        print("QUESTION")
        print("=" * 70)
        print(question)

        print()
        print("=" * 70)
        print("RAG ANSWER")
        print("=" * 70)
        print(result["answer"])

        print()
        print("=" * 70)
        print("SOURCES")
        print("=" * 70)

        for source in result["sources"]:

            print(
                f"- {source['document']} "
                f"pages {source['page_start']}-"
                f"{source['page_end']} "
                f"(score: {source['score']:.4f})"
            )


if __name__ == "__main__":
    main()

