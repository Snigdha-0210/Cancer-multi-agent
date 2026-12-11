import json
import urllib.request


OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "qwen3:8b"


SYSTEM_PROMPT = """
You are the synthesis agent for a cancer information assistant.

Your job is to combine evidence produced by other agents into a
clear proposed answer.

You do NOT perform independent web research.

You must use only the evidence supplied to you.

IMPORTANT RULES:

1. Do not invent facts that are not present in the supplied
   evidence.

2. Preserve the distinction between:
   - faculty knowledge
   - current external research
   - safety/emergency information

3. Faculty PDFs may be older. Never silently present old faculty
   information as current medical guidance.

4. When current external evidence is available and relevant,
   clearly identify it as current external evidence.

5. If faculty evidence and current research conflict because of
   changes over time, explain that the information differs by
   source date.

6. Do not diagnose the patient.

7. Do not prescribe treatment or medication.

8. Do not make an individual treatment recommendation.

9. Preserve important limitations, contraindications,
   eligibility criteria, uncertainty, and accelerated-approval
   status when they are present in the evidence.

10. Do not remove important uncertainty simply to make the answer
    sound more confident.

11. If the supplied evidence is insufficient, say so.

12. The resulting answer will be passed to a separate
    Verification Agent. Do not claim that the answer has
    already been verified.

13. Preserve citation markers exactly as supplied in the evidence.

14. For current research claims, use the exact [SOURCE N]
    markers already attached to the corresponding claims in
    CURRENT RESEARCH EVIDENCE.

15. Never replace [SOURCE N] with a source name, organization,
    publication date, FDA citation, or any other citation format.

16. Every factual sentence based on current research must retain
    at least one corresponding [SOURCE N] marker. Never write an
    uncited introductory or overview summary sentence (such as
    "In 2026, the FDA approved several new cancer treatments.");
    begin directly with the cited factual statements.

17. For faculty evidence, preserve the exact [FAC_N] markers.
    Never invent, renumber, or remove citation markers.

18. If a factual statement cannot be traced to a supplied
    citation marker, omit it or explicitly state that the
    evidence is insufficient.

Write a concise, patient-friendly proposed answer.

Do not expose internal chain-of-thought or hidden reasoning.
"""


def ask_ollama(system_prompt: str, user_prompt: str) -> str:

    payload = {
        "model": MODEL_NAME,
        "system": system_prompt,
        "prompt": user_prompt,
        "stream": False,
        **({"think": False} if "qwen3" in MODEL_NAME.lower() else {}),
        "options": {
            "temperature": 0.1,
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

    with urllib.request.urlopen(request) as response:
        result = json.loads(response.read().decode("utf-8"))

    return result["response"]


def synthesize_answer(
    question: str,
    faculty_evidence: str = "",
    research_evidence: str = "",
    emergency_evidence: str = "",
    revision_feedback: str = "",
) -> str:

    evidence_sections = []
    if faculty_evidence.strip():
        evidence_sections.append(f"FACULTY RAG EVIDENCE:\n\n{faculty_evidence.strip()}")
    if research_evidence.strip():
        evidence_sections.append(f"CURRENT RESEARCH EVIDENCE:\n\n{research_evidence.strip()}")
    if emergency_evidence.strip():
        evidence_sections.append(f"EMERGENCY/SAFETY EVIDENCE:\n\n{emergency_evidence.strip()}")

    joined_evidence = "\n\n\n".join(evidence_sections) or "NO EVIDENCE SUPPLIED."

    feedback_block = ""
    if revision_feedback.strip():
        feedback_block = f"\n\nREVISION FEEDBACK FROM PREVIOUS VERIFICATION (MUST FIX):\n{revision_feedback.strip()}\n"

    user_prompt = f"""
USER QUESTION:

{question}


{joined_evidence}{feedback_block}


Using ONLY the evidence above, create a proposed answer to the
user's question.

Requirements:

- Clearly distinguish older faculty evidence from current
  external evidence when both are provided.
- Include all relevant management strategies, supportive medicines,
  monitoring, and dose-adjustment facts present in the evidence.
- Preserve important limitations, contraindications, eligibility criteria,
  and accelerated-approval conditions when present.
- When citing a clinical trial from the evidence (such as IGNYTE),
  include its trial design, patient population, disease stage, and
  prior-treatment requirements rather than omitting eligibility details.
- Always distinguish the total number of patients enrolled in a trial
  from the smaller population used for efficacy analysis. Attribute
  response rates and duration-of-response statistics only to the
  exact population specified in the evidence.
- Do not add outside medical knowledge (for example, do not insert
  ABCDE mole rules, drug classes, or trial outcomes that are not explicitly
  written in the supplied evidence above).
- If part of the user's question is not covered by the supplied evidence,
  explicitly state which part is not covered rather than filling it in from memory.
- Keep the answer concise (4 to 10 clear factual sentences) so every claim
  can be strictly traced to the supplied evidence.
- Do not add sections complaining about unused agents or missing
  external/emergency evidence when those sources were not requested.
- Do not invent missing information.
- Do not diagnose or prescribe. 
- Include relevant source names and dates only inside cited sentences or
  keep inline [SOURCE N] / [FAC_N] markers as the sole citations. Never add
  uncited trailing wrap-up or source-attribution sentences (such as
  "These subtypes guide treatment decisions..." or "These findings are based
  on the faculty evidence from ... .pdf").
- For every factual sentence based on CURRENT RESEARCH EVIDENCE,
  preserve the exact [SOURCE N] marker(s) attached to the
  corresponding claim.
- Never replace [SOURCE N] markers with source names,
  organizations, dates, URLs, or another citation format.
- For every factual sentence based on FACULTY EVIDENCE,
  preserve the exact [FAC_N] marker(s) and stay faithful to the cited
  source's clinical wording. Never invent, renumber, or remove citation
  markers. If one sentence combines details from two sources, keep ALL
  corresponding citation markers (for example [FAC_4] [FAC_5]); otherwise
  keep each source's facts in separate cited sentences.
- If the evidence is insufficient or conflicting, say so concisely.
- Preserve the research evidence's explicit CURRENTNESS status
  and relevant UNCERTAINTIES in the proposed answer.
- If CURRENTNESS is POSSIBLY_CURRENT, do not describe the identified
  treatment or approval as definitively the latest. Briefly explain
  that the available evidence does not establish that no newer
  relevant approval or development exists.
- If CURRENTNESS is OUTDATED or UNKNOWN, do not present the
  research evidence as establishing the latest current treatment.
- Do not omit a material uncertainty merely because the individual
  claims in the evidence are supported.
"""

    try:
        return ask_ollama(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
        )

    except Exception as e:

        print()
        print("=" * 70)
        print("SYNTHESIS AGENT — LOCAL MODEL UNAVAILABLE")
        print("=" * 70)
        print(f"Reason: {e}")

        # Deterministic fallback for offline development/testing.

        if emergency_evidence.strip():
            return (
                "This is an emergency situation. "
                "Please seek immediate human help."
            )

        if research_evidence.strip():
            return (
                "Current external research was requested, but "
                "the answer-generation model is currently unavailable. "
                "The available research evidence should be verified "
                "before presenting a current medical answer."
            )

        if faculty_evidence.strip():
            return (
                "The faculty knowledge base contains relevant "
                "evidence for this question, but the answer-generation "
                "model is currently unavailable."
            )

        return (
            "I could not generate an answer because the "
            "available answer-generation model is currently unavailable."
        )


def main():

    question = (
        "What is the latest FDA-approved treatment for melanoma "
        "in 2026?"
    )

    faculty_evidence = """
Source: managing-skin-cancer-2010.pdf
Page: 103
Source year: 2010

The document describes high-dose interferon alfa-2b as an
FDA-approved adjuvant therapy for high-risk melanoma at that
time.

The document is historical and cannot establish current FDA
approvals in 2026.
"""

    research_evidence = """
Summary:

As of September 21, 2026, the latest melanoma-specific FDA
approval identified was Tudriqev (vusolimogene
oderparepvec-wtpg), approved on August 6, 2026, in combination
with nivolumab.

The approval applies to adults with unresectable advanced
cutaneous melanoma whose disease progressed after treatment
with a PD-1-blocking antibody regimen.

Sources:

FDA — FDA Approves New Engineered Viral Immunotherapy for
Patients with Treatment-Resistant Advanced Melanoma
Publication date: August 6, 2026

NCI — Drugs Approved for Skin Cancer
Updated: September 17, 2026

The approval is accelerated and requires confirmatory evidence
of clinical benefit.
"""

    print("=" * 70)
    print("SYNTHESIS AGENT TEST")
    print("=" * 70)

    result = synthesize_answer(
        question=question,
        faculty_evidence=faculty_evidence,
        research_evidence=research_evidence,
    )

    print(result)


if __name__ == "__main__":
    main()