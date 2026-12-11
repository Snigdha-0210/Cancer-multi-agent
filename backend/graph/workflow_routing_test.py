from backend.graph.workflow import (
    route_after_verification,
    MAX_VERIFICATION_ATTEMPTS,
)


def test_pass():
    state = {
        "verification_status": "PASS",
        "verification_attempts": 1,
    }
    result = route_after_verification(state)
    assert result == "final", (
        f"Expected final, got {result}"
    )
    print("PASS: Successful verification -> final")


def test_fail_first_attempt():
    state = {
        "verification_status": "FAIL",
        "verification_recommended_action": "RESEARCH",
        "verification_attempts": 1,
        "route": {
            "current_research": True,
        },
    }
    result = route_after_verification(state)
    assert result == "retry_research", (
        f"Expected retry_research, got {result}"
    )
    print("PASS: First failure -> retry research")


def test_fail_second_attempt():
    state = {
        "verification_status": "FAIL",
        "verification_recommended_action": "RESEARCH",
        "verification_attempts": MAX_VERIFICATION_ATTEMPTS,
        "route": {
            "current_research": True,
        },
    }
    result = route_after_verification(state)
    assert result == "verification_failed", (
        f"Expected verification_failed, got {result}"
    )
    print("PASS: Maximum attempts reached -> verification failed")


def test_revise_first_attempt():
    state = {
        "verification_status": "FAIL",
        "verification_recommended_action": "REVISE",
        "verification_attempts": 1,
    }
    result = route_after_verification(state)
    assert result == "retry_synthesis", (
        f"Expected retry_synthesis, got {result}"
    )
    print("PASS: Revise recommendation on first attempt -> retry synthesis")


def test_revise_faculty_only_triggers_research():
    state = {
        "verification_status": "FAIL",
        "verification_recommended_action": "REVISE",
        "verification_attempts": 1,
        "faculty_evidence": "Partial PDF summary [FAC_1].",
        "research_evidence": "",
    }
    result = route_after_verification(state)
    assert result == "retry_research", (
        f"Expected retry_research when only faculty_rag ran, got {result}"
    )
    print("PASS: Revise with faculty-only evidence -> retry research")


def test_unknown():
    state = {
        "verification_status": "UNKNOWN",
        "verification_attempts": 1,
    }
    result = route_after_verification(state)
    assert result == "verification_failed", (
        f"Expected verification_failed, got {result}"
    )
    print("PASS: Unknown verification -> verification failed")


if __name__ == "__main__":
    test_pass()
    test_fail_first_attempt()
    test_fail_second_attempt()
    test_revise_first_attempt()
    test_revise_faculty_only_triggers_research()
    test_unknown()

    print("\nALL 6 VERIFICATION ROUTING TESTS PASSED")
