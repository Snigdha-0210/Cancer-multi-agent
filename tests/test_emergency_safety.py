from backend.agents.emergency_agent import handle_emergency
from backend.graph.emergency_node import emergency_node
from backend.safety.emergency_rules import detect_emergency_keywords


def test_caregiver_breathing_confusion_detected():
    msg = (
        "My father with cancer is confused, struggling to breathe, "
        "and becoming difficult to wake. What should we do?"
    )
    detection = detect_emergency_keywords(msg)
    assert detection["emergency"] is True
    assert detection["medical_emergency"] is True

    result = handle_emergency(msg)
    assert result.emergency is True
    assert result.emergency_type == "medical_emergency"
    assert "No emergency indicators" not in result.response


def test_non_emergency_confusion_question_not_falsely_triggered():
    msg = "I am confused about my pathology report terminology."
    detection = detect_emergency_keywords(msg)
    assert detection["emergency"] is False


def test_emergency_node_honors_router_flag_for_novel_phrasing():
    state = {
        "question": "My relative just collapsed on the floor after chemo.",
        "route": {"emergency": True},
        "errors": [],
    }
    updated = emergency_node(state)
    assert updated["emergency_type"] == "medical_emergency"
    assert "No emergency indicators" not in updated["emergency_response"]
