"""Automated tests for AI Wellness Assistant ('Talk to VYBE') and safe fallbacks."""
import pytest
from ai_agent import assistant
from models import ChatRequest
from database import clear_activity_history, add_activity_record, update_user_preferences
from datetime import datetime

def test_chat_stressed_user_intent():
    """Verify stressed user query receives MindReset relaxation."""
    req = ChatRequest(user_id="default_user", message="I am feeling extremely stressed right now.")
    res = assistant.process_chat(req)
    assert res.role == "assistant"
    assert res.suggested_activity_id == "mindreset"
    assert "mindreset" in res.content.lower() or "breathing" in res.content.lower() or "calm" in res.content.lower()

def test_chat_two_minutes_availability():
    """Verify short time query returns 2-minute activity (DeskYoga)."""
    req = ChatRequest(user_id="default_user", message="I have only two minutes before my next meeting.")
    res = assistant.process_chat(req)
    assert res.suggested_activity_id in ["deskyoga", "eyecare"]

def test_chat_decline_walking():
    """Verify declining walking break receives a suitable alternative."""
    req = ChatRequest(user_id="default_user", message="I don't want to walk. Give me another option.")
    res = assistant.process_chat(req)
    assert res.suggested_activity_id in ["deskyoga", "mindreset", "eyecare"]
    assert res.suggested_activity_id != "walkbreak"

def test_chat_query_activities_today():
    """Verify assistant reports actual database records without hallucinations."""
    user = "test_user_chat_hist"
    clear_activity_history(user)
    
    # 1. When empty
    req = ChatRequest(user_id=user, message="What activities did I complete today?")
    res = assistant.process_chat(req)
    assert "haven't logged" in res.content.lower() or "no" in res.content.lower()

    # 2. When activities exist
    now = datetime.utcnow().isoformat()
    add_activity_record(user, "eyecare", "EyeCare", "eye_relaxation", 20, now, now)
    res2 = assistant.process_chat(req)
    assert "1" in res2.content
    assert "EyeCare" in res2.content

def test_disabled_ai_preference_returns_polite_message():
    """When user turns off AI in preferences, assistant respects it."""
    user = "test_user_no_ai"
    update_user_preferences(user, {"enable_ai": False})
    req = ChatRequest(user_id=user, message="Help me relax")
    res = assistant.process_chat(req)
    assert "disabled" in res.content.lower()

def test_chat_wellness_guardrail_redirects_coding():
    """Verify strict wellness guardrail politely redirects technical programming queries."""
    req = ChatRequest(
        user_id="default_user",
        message="Can you write python code to scrape a website?",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res = assistant.process_chat(req)
    assert "Prajakta" in res.content
    assert "wellness" in res.content.lower()
    assert "don't handle" in res.content.lower() or "specialize exclusively" in res.content.lower()

def test_chat_analyzes_login_details_and_age():
    """Verify assistant greets user by login name and adapts exercise to age."""
    req = ChatRequest(
        user_id="xyz_user",
        message="my lower back hurts from sitting all day",
        user_name="XYZ Developer",
        user_age=54,
        user_role="Lead Architect"
    )
    res = assistant.process_chat(req)
    assert "XYZ" in res.content
    assert "54" in res.content
    assert res.suggested_activity_id == "deskyoga"
    assert "biomechanically" in res.content.lower() or "lumbar" in res.content.lower()

def test_chat_answers_how_are_you_pleasantly():
    """Verify assistant answers 'how are you' like a natural human."""
    req = ChatRequest(
        user_id="user_prajakta",
        message="hello how are you",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res = assistant.process_chat(req)
    assert "Prajakta" in res.content
    assert "doing wonderful" in res.content.lower() or "doing great" in res.content.lower()
    assert "how are you" in res.content.lower()

def test_chat_answers_thank_you_pleasantly():
    """Verify assistant responds warmly to gratitude."""
    req = ChatRequest(
        user_id="user_prajakta",
        message="thank you for your help!",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res = assistant.process_chat(req)
    assert "Prajakta" in res.content
    assert "welcome" in res.content.lower()

def test_chat_answers_who_are_you():
    """Verify assistant introduces itself naturally when asked who are you."""
    req = ChatRequest(
        user_id="user_prajakta",
        message="who are you and what do you do?",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res = assistant.process_chat(req)
    assert "VYBE" in res.content
    assert "Prajakta" in res.content
    assert "25" in res.content
