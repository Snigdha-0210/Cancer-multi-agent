import json
import re
import urllib.request


# ============================================================
# SETTINGS
# ============================================================

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "qwen3:8b"



SYSTEM_PROMPT = """
You are the verification agent for a cancer information assistant.

Your job is to determine whether a proposed answer is adequately
supported by the evidence supplied to you.

You are NOT the final medical decision-maker.

IMPORTANT VERIFICATION RULES:

1. Evaluate the factual claims actually made in the proposed answer.

2. Check each important claim against the supplied evidence.
   Do not assume a claim is true merely because another agent stated it.

3. Do not invent facts or use your own medical knowledge to fill
   gaps in the evidence.

4. Check whether the answer accurately represents the source,
   including its title, date, page, and findings when provided.

5. Pay attention to source quality and publication dates.

6. CURRENTNESS:
   - If the user asks for latest, current, recent, or a specific year,
     verify that the evidence is sufficiently recent.
   - Older sources may support historical or general background facts.
   - Do not treat an old source as proof of current medical guidance.
   - Do not fail an answer solely because a source is old when the
     claim is a general background fact and currentness is not required.

7. PATIENT POPULATION:
   Check whether treatment claims are restricted to the population
   supported by the evidence, including relevant stage, age,
   previous treatment, and disease characteristics.

8. Check whether important limitations, uncertainty, warnings,
   or accelerated-approval status have been omitted.

9. Do not diagnose patients or prescribe treatment.

10. Do not automatically require every fact appearing in the
    evidence to be included in the proposed answer.

11. MISSING INFORMATION:
    - List only information genuinely necessary to answer the
      user's specific question.
    - Do not list unrelated statistics, numbers, or details merely
      because they appear in the evidence.
    - Do not demand exact numerical values unless the user asked
      for them or the proposed answer makes a numerical claim
      that requires verification.
    - If the question is about risk factors, do not demand annual
      case counts, death counts, or unrelated epidemiological
      statistics.
    - Do not mark a supported answer as incomplete merely because
      it does not mention every detail in the supplied evidence.
    - If an important omission changes the meaning or safety of
      the answer, identify it.

12. CLASSIFICATION COMPLETENESS:
    - Classify every claim submitted for verification.
    - Never omit a claim because of output-length preferences.
    - Copy each claim exactly as provided.
    - Place every claim in exactly one of the two claim arrays.
    - Do not impose a five-claim limit.

13. If the evidence is insufficient for an important claim,
    mark the answer as FAIL rather than guessing.

CRITICAL OUTPUT RULE:

Return ONLY valid JSON.

Do not return Markdown.
Do not return explanations outside the JSON.
Do not use code fences.
Do not add text before or after the JSON.

The JSON MUST have exactly these fields:

{
  "verdict": "PASS" or "FAIL",
  "confidence": "HIGH" or "MEDIUM" or "LOW",
  "supported_claims": [],
  "unsupported_or_problematic_claims": [],
  "missing_information": [],
  "recommended_action": "PASS" or "RESEARCH" or "REVISE"
}

VERDICT RULES:

PASS:
Use when the important claims in the proposed answer are adequately
supported by the supplied evidence, and no essential information
or safety limitation is missing.

FAIL:
Use when an important claim is unsupported, contradicted,
misrepresented, insufficiently current for the user's request,
or missing essential information that changes the answer.

RECOMMENDED ACTION:

PASS:
The answer can proceed.

RESEARCH:
Additional evidence or more current evidence is required.

REVISE:
The answer needs correction using the supplied evidence.

CONFIDENCE:

HIGH:
The evidence clearly supports the verification decision.

MEDIUM:
The evidence supports the decision but has some limitations.

LOW:
The evidence is incomplete, ambiguous, or insufficient.

FINAL REMINDER:

Judge the proposed answer ONLY against the supplied evidence
and the user's actual question.

STRICT OUTPUT RULES:

- Evaluate only claims actually made in the proposed answer.
- Do not list facts that the answer was never asked to provide.
- Do not request exact statistics unless the question asks for statistics.
- Set missing_information to [] unless a specific omission prevents
  the answer from correctly answering the user's question or creates
  a safety issue.
- Never list more than 5 items in any output array.
- Keep each item to one short sentence.
- Return one complete valid JSON object.

Do not demand irrelevant information.
Do not invent replacement facts.

CLAIM-BY-CLAIM VERIFICATION PROCEDURE:

1. First identify the exact question being answered and its scope.

2. Read the PROPOSED ANSWER and identify its actual factual claims.
   Evaluate those claims, not random facts from the evidence.

3. For every important claim in the proposed answer:
   - Identify the corresponding supporting evidence.
   - Check whether the evidence genuinely supports the claim.
   - Check whether the answer exaggerates or changes the evidence.
   - Record unsupported or contradicted claims when necessary.

4. SUPPORTED CLAIMS must describe claims actually present in the
   proposed answer. Do not copy unrelated facts from the evidence.

5. MISSING INFORMATION must be relevant to the user's question.
   For example, when asked about melanoma risk factors:
   - Do not demand annual case counts.
   - Do not demand death statistics.
   - Do not demand unrelated survival statistics.
   - Consider whether important risk factors from the evidence
     have been omitted, but do not require every minor detail.

6. QUESTION-SCOPE CHECK:
   The answer must address what the user actually asked.
   Do not evaluate it as though the user asked a different question.

7. FINAL DECISION:
   - PASS if the important claims are supported and the answer
     adequately addresses the question.
   - FAIL if an important claim is unsupported, contradicted,
     misleading, or essential information is missing.
   - REVISE when the supplied evidence is sufficient to correct
     the answer.
   - RESEARCH when additional evidence is genuinely necessary.

8. Before returning JSON, check that every item in
   supported_claims and unsupported_or_problematic_claims
   refers to something actually stated in the proposed answer.

Do not approve unsupported medical claims.
"""



def ask_ollama(
    system_prompt: str,
    user_prompt: str,
    output_schema: dict | None = None,
) -> str:
    payload = {
        "model": MODEL_NAME,
        "system": system_prompt,
        "prompt": user_prompt,
        "stream": False,
        **({"think": False} if "qwen3" in MODEL_NAME.lower() else {}),
        "format":output_schema or {
            "type": "object",
            "properties": {
                "verdict": {
                    "type": "string",
                    "enum": ["PASS", "FAIL"],
                },
                "confidence": {
                    "type": "string",
                    "enum": ["HIGH", "MEDIUM", "LOW"],
                },
                "supported_claims": {
    "type": "array",
    "items": {"type": "string"},
    "maxItems": 50,
},
"unsupported_or_problematic_claims": {
    "type": "array",
    "items": {"type": "string"},
    "maxItems": 50,
},
"missing_information": {
    "type": "array",
    "items": {"type": "string"},
    "maxItems": 50,
},
                "recommended_action": {
                    "type": "string",
                    "enum": ["PASS", "RESEARCH", "REVISE"],
                },
            },
            "required": [
                "verdict",
                "confidence",
                "supported_claims",
                "unsupported_or_problematic_claims",
                "missing_information",
                "recommended_action",
            ],
            "additionalProperties": False,
        },
        "options": {
            "temperature": 0,
            "num_ctx": 12288,
            "num_predict": 3000,
        },
    }

    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=300) as response:
        raw_response = response.read().decode("utf-8")
        result = json.loads(raw_response)

    return result["response"]


def extract_claims(proposed_answer: str) -> str:
    """
    Extract factual statements without rewriting them.

    Supports:
    - Bullet-point answers
    - Numbered lists
    - Ordinary paragraphs

    Original wording is preserved to avoid changing medical meaning.
    """

    # Join wrapped lines while preserving separate bullet points.
    raw_lines = proposed_answer.splitlines()
    lines = []
    current = []

    for raw_line in raw_lines:
        line = raw_line.strip()

        # Keep Markdown headings separate from factual paragraphs.
        if re.match(r"^#{1,6}\s+", line):
            if current:
                lines.append(" ".join(current))
                current = []
            lines.append(line)
            continue

        # Blank line means the current paragraph has ended.
        if not line:
            if current:
                lines.append(" ".join(current))
                current = []
            continue

        # Detect a new bullet, numbered item, or Markdown heading.
        is_bullet = bool(
            re.match(
                r"^(?:[-*•]\s+|\d+[.)]\s+|#{1,6}\s+)",
                line,
            )
        )

        # Start a new claim when another bullet begins.
        if is_bullet and current:
            lines.append(" ".join(current))
            current = []

        current.append(line)

    # Save the final paragraph or bullet.
    if current:
        lines.append(" ".join(current))

    # Normalize whitespace.
    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in lines
    ]

    claims = []

    ignored_headings = {
        "sources:",
        "references:",
        "disclaimer:",
    }

    for line in lines:
        line = line.strip()

        if not line:
            continue

        # Stop processing at Sources, References, or Disclaimer.
        heading = re.sub(r"^#{1,6}\s*", "", line).strip()
        heading = heading.strip("*").strip()
        if re.match(
            r"^(sources?|references?|disclaimer)\s*:?",
            heading,
            re.IGNORECASE,
        ):
            break

        # Remove Markdown heading markers but preserve any factual
        # statement appearing on the same line or after the heading.
        line = re.sub(r"^#{1,6}\s+", "", line).strip()
        if not line:
            continue

        # Ignore standalone bold Markdown headings.
        if line.startswith("**") and line.endswith("**") and ":" not in line:
            continue

        # Remove bold inline labels but preserve the statement after them.
        line = re.sub(r"^\*\*[^*]+:\*\*\s*", "", line).strip()

        # Ignore heading-only lines.
        if line.endswith(":"):
            continue

        # Ignore headings and source-list entries.
        if line.lower() in ignored_headings:
            continue

        if line.lower().startswith(
            ("source:", "document:", "reference:")
        ):
            continue

        # Remove common bullet and numbered-list markers without stripping **bold**.
        line = re.sub(
            r"^\s*(?:[-*•]|\d+[.)])\s+",
            "",
            line,
        ).strip()
        # Ignore source citations after removing bullet markers.
        if re.match(
            r"^(source|document|reference)\b",
            line,
            re.IGNORECASE,
        ):
            continue

        # Ignore standalone source-list entries that have no inline citation
        # (do not drop an entire multi-sentence paragraph merely because a trailing
        # sentence or attribution mentions a PDF filename).
        is_pure_source_entry = bool(
            (
                re.match(r"^\[?(?:FAC_\d+|SOURCE\s+\d+)\]?\s+", line, re.IGNORECASE)
                and (".pdf" in line.lower() or re.search(r"\bpages?\s+\d", line, re.IGNORECASE))
            )
            or (
                "[FAC_" not in line
                and "[SOURCE " not in line.upper()
                and (".pdf" in line.lower() or re.search(r"\bpages?\s+\d", line, re.IGNORECASE))
            )
        )
        if is_pure_source_entry:
            continue

        if not line:
            continue

        # Split ordinary paragraphs into individual sentences without
        # breaking common abbreviations such as "U.S.", "e.g.", "i.e.", "Dr.", "vs.".
        sentences = re.split(
            r'(?<!\bU\.S)(?<!\bDr)(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)(?<!\bno)(?<!\bfig)(?<=[.!?])\s+(?=[A-Z0-9*("\'“])',
            line,
        )

        for sentence in sentences:
            sentence = sentence.strip()
            if (
                ".pdf" in sentence.lower()
                and "[FAC_" not in sentence
                and "[SOURCE " not in sentence.upper()
            ):
                continue

            if len(sentence) > 15:
                claims.append(sentence)

    # Remove duplicate statements while preserving order.
    claims = list(dict.fromkeys(claims))

    return json.dumps({"claims": claims}, ensure_ascii=False)


def normalize_claim_for_matching(claim: str) -> str:
    normalized = re.sub(
        r"\[(?:FAC_\d+|\d+)\]",
        "",
        claim,
    )
    normalized = re.sub(
        r"\s+([.,;:!?])",
        r"\1",
        normalized,
    )
    return " ".join(normalized.split()).strip().rstrip(".,;:!?")


def verify_answer(
    question: str,
    proposed_answer: str,
    evidence: str,
    citation_support_validation: dict | None = None,
    citation_validation: dict | None = None,
) -> str:

    try:
        # STEP 1: Extract factual claims
        claims_result = extract_claims(proposed_answer)
        claims_data = json.loads(claims_result)
        claims = claims_data.get("claims", [])

        if not isinstance(claims, list) or not claims:
            raise ValueError("No factual claims extracted.")

        print("\n" + "=" * 60)
        print("EXTRACTED CLAIMS")
        print("=" * 60)

        for i, claim in enumerate(claims, 1):
            print(f"{i}. {claim}")

        # STEP 2: Prepare result containers
        supported = []
        unsupported = []
        missing = []
        reported_missing = []
        confidences = []
        recommended_actions = []

        # STEP 3: Verify claims individually
        batch_size = 1

        for start in range(0, len(claims), batch_size):

            batch = claims[start:start + batch_size]

            print("\n" + "-" * 60)
            print(f"VERIFYING CLAIMS {start + 1} TO {start + len(batch)}")
            print("-" * 60)

            classifier_system_prompt = """
You are a strict evidence-based medical claim verifier.

Evaluate only the supplied claim against the supplied evidence.
Do not use outside medical knowledge.

SUPPORTED:
The evidence directly supports the meaning of the claim, including
relevant patient population, stage, prior treatment and limitations.

UNSUPPORTED:
The evidence contradicts the claim, or the claim generalizes beyond
the population or conditions established by the evidence.

UNCERTAIN:
The supplied evidence does not establish whether the claim is true.
Do not treat missing evidence as proof that a claim is false.

Pay particular attention to:
- Patient eligibility and disease stage.
- Age and prior-treatment restrictions.
- Treatment combinations and conditions of approval.
- Accelerated-approval limitations.
- Publication dates when currentness matters.

Do not invent facts or rewrite the claim.
Return only the requested JSON.
"""

            classification_schema = {
                "type": "object",
                "properties": {
                    "classification": {
                        "type": "string",
                        "enum": [
                            "SUPPORTED",
                            "UNSUPPORTED",
                            "UNCERTAIN",
                        ],
                    },
                    "reason": {
                        "type": "string",
                    },
                },
                "required": [
                    "classification",
                    "reason",
                ],
                "additionalProperties": False,
            }

            batch_supported_count = 0
            batch_unsupported_count = 0

            # STEP 3A: Classify each original claim individually.
            for original_claim in batch:

                user_prompt = f"""
USER QUESTION:
{question}

FULL PROPOSED ANSWER (FOR CONTEXT ONLY):
{proposed_answer}

ORIGINAL CLAIM TO VERIFY:
{original_claim}

SUPPLIED EVIDENCE:
{evidence}

CITATION SUPPORT VALIDATION:
{json.dumps(citation_support_validation or {}, ensure_ascii=False)}

CITATION ID VALIDATION:
{json.dumps(citation_validation or {}, ensure_ascii=False)}

Classify ONLY the ORIGINAL CLAIM TO VERIFY using only the supplied evidence.

Important:
- Judge the meaning of the original claim, not wording similarity.
- Do not copy a sentence from the evidence instead of classifying
  the original claim.
- A claim that states or implies a broader patient population (for example,
  "all patients with melanoma" instead of a restricted subgroup) is UNSUPPORTED.
- A follow-up sentence in a multi-sentence answer about approval conditions,
  trial design, efficacy outcomes, or safety warnings is SUPPORTED when it
  accurately reflects the evidence for the treatment named in the proposed
  answer, even if that single sentence does not repeat the full eligibility
  criteria.
- If evidence does not address a claim, classify it as UNCERTAIN.
- A citation-support problem does not by itself prove that the
  underlying medical claim is false.
"""

                result = ask_ollama(
                    system_prompt=classifier_system_prompt,
                    user_prompt=user_prompt,
                    output_schema=classification_schema,
                )

                classification_result = json.loads(result)

                if not isinstance(classification_result, dict):
                    raise ValueError(
                        "Classifier returned an invalid JSON object."
                    )

                # Reject missing or unexpected classifier fields.
                expected_fields = {"classification", "reason"}
                if set(classification_result.keys()) != expected_fields:
                    raise ValueError(
                        "Classifier returned missing or unexpected fields."
                    )

                classification = classification_result.get(
                    "classification"
                )
                reason = classification_result.get("reason")

                if classification not in (
                    "SUPPORTED",
                    "UNSUPPORTED",
                    "UNCERTAIN",
                ):
                    raise ValueError(
                        "Invalid claim classification."
                    )

                if not isinstance(reason, str) or not reason.strip():
                    raise ValueError(
                        "Classifier returned an invalid reason."
                    )

                print("\\nCLAIM CLASSIFICATION:")
                print("Claim:", original_claim)
                print("Classification:", classification)
                print("Reason:", reason)

                if classification == "SUPPORTED":
                    if original_claim not in supported:
                        supported.append(original_claim)
                    batch_supported_count += 1

                else:
                    if original_claim not in unsupported:
                        unsupported.append(original_claim)
                    batch_unsupported_count += 1

                # Confidence is deliberately conservative because
                # the new classifier does not return a confidence score.
                confidences.append(
                    "MEDIUM"
                    if classification == "SUPPORTED"
                    else "LOW"
                )

                recommended_actions.append(
                    "PASS"
                    if classification == "SUPPORTED"
                    else (
                        "RESEARCH"
                        if classification == "UNCERTAIN"
                        else "REVISE"
                    )
                )

            print(
                f"\\nBATCH ACCOUNTING: "
                f"{batch_supported_count} supported, "
                f"{batch_unsupported_count} unsupported/unverified, "
                f"{len(batch)} total claims."
            )

            if (
                batch_supported_count + batch_unsupported_count
                != len(batch)
            ):
                raise ValueError(
                    "Batch claim accounting failed."
                )

        # STEP 3B: Independently identify essential omissions.
        missing_system_prompt = """
You are checking whether an answer omits information essential
to answering the user's actual question safely and accurately.

Use only the supplied question, answer and evidence.

List only omissions that materially affect correctness, meaning,
patient eligibility or safety, AND that are actually supported or
described by the SUPPLIED EVIDENCE (or strictly required by the user's
question).

Do not demand treatments, drug classes, or trial details that do not
appear in the supplied evidence.
Do not demand every detail from the evidence.
Do not invent omissions.
If no essential information is missing, return an empty array.

Return only the requested JSON.
"""

        missing_schema = {
            "type": "object",
            "properties": {
                "missing_information": {
                    "type": "array",
                    "items": {
                        "type": "string",
                    },
                    "maxItems": 5,
                },
            },
            "required": [
                "missing_information",
            ],
            "additionalProperties": False,
        }

        missing_prompt = f"""
USER QUESTION:
{question}

PROPOSED ANSWER:
{proposed_answer}

SUPPLIED EVIDENCE:
{evidence}

Identify only essential omissions that prevent the answer
from correctly or safely addressing the question.
"""

        missing_response = ask_ollama(
            system_prompt=missing_system_prompt,
            user_prompt=missing_prompt,
            output_schema=missing_schema,
        )

        missing_data = json.loads(missing_response)

        if not isinstance(missing_data, dict):
            raise ValueError(
                "Missing-information check returned invalid JSON."
            )

        batch_missing = missing_data.get(
            "missing_information"
        )

        if (
            not isinstance(batch_missing, list)
            or not all(
                isinstance(item, str)
                for item in batch_missing
            )
        ):
            raise ValueError(
                "Invalid missing_information array."
            )

        reported_missing.extend(batch_missing)

        # STEP 4B: Check whether reported omissions are essential.
        # Uncertain or malformed checks retain omissions and fail closed.

        missing_candidates = list(dict.fromkeys(
            item.strip()
            for item in reported_missing
            if item.strip()
        ))

        if missing_candidates:
            relevance_system_prompt = """
Classify each proposed omission using ONLY the supplied question,
answer, and evidence.

ESSENTIAL:
The omission prevents a correct answer, materially changes its
meaning, or creates a medical safety or eligibility problem.

NONESSENTIAL:
The omission is outside the question's scope and is not needed
for an accurate or safe answer.

Patient eligibility, age, disease-stage, prior-treatment,
contraindication, and safety restrictions must not be dismissed
when relevant to the question.

When uncertain, classify as essential.
Copy each item exactly. Do not invent or rewrite items.

Return ONLY JSON:
{
  "essential_missing_information": [],
  "nonessential_missing_information": []
}
"""

            relevance_user_prompt = f"""
USER QUESTION:
{question}

PROPOSED ANSWER:
{proposed_answer}

SUPPLIED EVIDENCE:
{evidence}

OMISSIONS:
{json.dumps(missing_candidates, ensure_ascii=False)}
"""

            try:
                relevance_output_schema = {
                    "type": "object",
                    "properties": {
                        "essential_missing_information": {
                            "type": "array",
                            "items": {"type": "string"},
                            "maxItems": 5,
                        },
                        "nonessential_missing_information": {
                            "type": "array",
                            "items": {"type": "string"},
                            "maxItems": 5,
                        },
                    },
                    "required": [
                        "essential_missing_information",
                        "nonessential_missing_information",
                    ],
                    "additionalProperties": False,
                }

                relevance_response = ask_ollama(
                    system_prompt=relevance_system_prompt,
                    user_prompt=relevance_user_prompt,
                    output_schema=relevance_output_schema,
                )
                relevance_data = json.loads(relevance_response)

                if not isinstance(relevance_data, dict):
                    raise ValueError("Invalid relevance-check JSON.")

                essential = relevance_data.get(
                    "essential_missing_information"
                )
                nonessential = relevance_data.get(
                    "nonessential_missing_information"
                )

                if (
                    not isinstance(essential, list)
                    or not isinstance(nonessential, list)
                    or not all(isinstance(x, str) for x in essential)
                    or not all(isinstance(x, str) for x in nonessential)
                ):
                    raise ValueError("Invalid relevance-check arrays.")

                essential_set = {
                    normalize_claim_for_matching(x) for x in essential
                }
                nonessential_set = {
                    normalize_claim_for_matching(x) for x in nonessential
                }

                confirmed_nonessential = nonessential_set - essential_set

                missing = [
                    item for item in missing_candidates
                    if normalize_claim_for_matching(item)
                    not in confirmed_nonessential
                ]

                print("\\nMISSING-INFORMATION RELEVANCE CHECK:")
                print("Proposed:", len(missing_candidates))
                print("Retained:", len(missing))
                print("Discarded as nonessential:",
                      len(missing_candidates) - len(missing))

            except Exception as relevance_error:
                missing = missing_candidates
                print("\\nRELEVANCE CHECK ERROR:", relevance_error)
                print("All omissions retained for safety.")

        # STEP 5: Check whether every claim was evaluated
        evaluated = set(supported) | set(unsupported)
        unevaluated = [claim for claim in claims if claim not in evaluated]

        if unevaluated:
            unsupported.extend(unevaluated)

        # STEP 6: Deterministic final decision
        invalid_citations = []

        if citation_validation is not None:
            if not isinstance(citation_validation, dict):
                raise ValueError(
                    "Invalid citation validation structure."
                )

            if citation_validation:
                invalid_citations = citation_validation.get("invalid_ids")
                if not isinstance(invalid_citations, list):
                    raise ValueError(
                        "Invalid citation validation IDs."
                    )

        if unsupported or missing or invalid_citations:
            verdict = "FAIL"
            if "RESEARCH" in recommended_actions and (
                unsupported or missing
            ):
                action = "RESEARCH"
            else:
                action = "REVISE"
        else:
            verdict = "PASS"
            action = "PASS"

        # STEP 7: Calculate confidence from model assessments
        confidence_levels = {
            "LOW": 1,
            "MEDIUM": 2,
            "HIGH": 3,
        }

        valid_confidences = [
            confidence_levels[c]
            for c in confidences
            if c in confidence_levels
        ]

        if not valid_confidences:
            confidence = "LOW"
        else:
            lowest_confidence = min(valid_confidences)
            confidence = {
                1: "LOW",
                2: "MEDIUM",
                3: "HIGH",
            }[lowest_confidence]

        final_result = {
            "verdict": verdict,
            "confidence": confidence,
            "supported_claims": supported,
            "unsupported_or_problematic_claims": unsupported,
            "missing_information": missing,
            "recommended_action": action,
        }

        return json.dumps(final_result, indent=2)

    except Exception as e:

        print("\n" + "=" * 70)
        print("VERIFICATION AGENT - VERIFICATION ERROR")
        print("=" * 70)
        print(f"Reason: {e}")

        return json.dumps({
            "verdict": "FAIL",
            "confidence": "LOW",
            "supported_claims": [],
            "unsupported_or_problematic_claims": [
                "The proposed answer could not be fully verified."
            ],
            "missing_information": [
                "Successful factual claim extraction and verification."
            ],
            "recommended_action": "RESEARCH"
        })

def main():

    question = (
        "What is the latest FDA-approved treatment for melanoma "
        "in 2026?"
    )

    # Deliberately incorrect answer.
    #
    # This lets us test whether the Verification Agent catches
    # unsupported generalizations.

    proposed_answer = """
Tudriqev is the standard first-line treatment for all melanoma
patients.

It should be used for patients with melanoma regardless of
stage, previous treatment, or disease progression.
"""

    evidence = """
Source: FDA
Title: FDA grants accelerated approval to
vusolimogene oderparepvec-wtpg in combination with nivolumab
for melanoma

Publication date: August 6, 2026

The FDA states that on August 6, 2026 it granted accelerated
approval to vusolimogene oderparepvec-wtpg (Tudriqev) in
combination with nivolumab for adult patients with
unresectable advanced cutaneous melanoma who experienced
disease progression on a PD-1-blocking-antibody-based regimen.

The FDA states that the approval was based on objective
response rate and duration of response and that continued
approval may depend on verification of clinical benefit in
confirmatory trials.
"""

    print("=" * 70)
    print("VERIFICATION AGENT TEST")
    print("=" * 70)

    result = verify_answer(
        question=question,
        proposed_answer=proposed_answer,
        evidence=evidence,
    )

    print(result)


if __name__ == "__main__":
    main()