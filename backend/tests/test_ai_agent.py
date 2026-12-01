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

def test_chat_red_flag_emergency_response():
    """Verify red-flag chest pain triggers urgent safety alert and no exercise."""
    req = ChatRequest(
        user_id="user_prajakta",
        message="I'm having severe chest pain and can't breathe",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res = assistant.process_chat(req)
    assert res.suggested_activity_id is None
    assert "emergency" in res.content.lower() or "medical" in res.content.lower()
    assert "stop" in res.content.lower()

def test_chat_pain_rule_response():
    """Verify Pain Rule warns against pushing through sharp pain."""
    req = ChatRequest(
        user_id="user_prajakta",
        message="should I push through the sharp pain in my knee?",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res = assistant.process_chat(req)
    assert "pain rule" in res.content.lower()
    assert "stop" in res.content.lower()
    assert "never" in res.content.lower()

def test_chat_headache_screen_discomfort_protocol():
    """Verify screen headache receives optical rest & safe tips without jumping to heavy squats."""
    req = ChatRequest(
        user_id="user_prajakta",
        message="my head hurts after staring at my laptop all day",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res = assistant.process_chat(req)
    assert "screen" in res.content.lower()
    assert "squats" not in res.content.lower()
    assert "20-20-20" in res.content or "water" in res.content.lower() or "eyecare" in res.suggested_activity_id

def test_chat_casual_slang_response():
    """Verify casual conversational mode works naturally ('hey bro', 'feeling lazy')."""
    req1 = ChatRequest(
        user_id="user_prajakta",
        message="hey bro, what are you doing?",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res1 = assistant.process_chat(req1)
    assert "Prajakta" in res1.content
    assert "ready to help" in res1.content.lower() or "right here" in res1.content.lower()

    req2 = ChatRequest(
        user_id="user_prajakta",
        message="I'm feeling lazy today",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res2 = assistant.process_chat(req2)
    assert "everyone" in res2.content.lower()
    assert "mindreset" in res2.suggested_activity_id

def test_chat_hinglish_response():
    """Verify natural Hinglish conversation response."""
    req = ChatRequest(
        user_id="user_prajakta",
        message="kaisa hai bro, kya chal raha hai?",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res = assistant.process_chat(req)
    assert "badhiya" in res.content.lower() or "mast" in res.content.lower()
    assert "Prajakta" in res.content

def test_chat_marathi_response():
    """Verify natural Marathi greeting and back-pain responses."""
    req_greet = ChatRequest(
        user_id="user_prajakta",
        message="kasa ahes, kay challay?",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res_greet = assistant.process_chat(req_greet)
    assert "Prajakta" in res_greet.content
    assert "मस्त" in res_greet.content

    req_pain = ChatRequest(
        user_id="user_prajakta",
        message="mala path dukhte",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer"
    )
    res_pain = assistant.process_chat(req_pain)
    assert res_pain.suggested_activity_id == "deskyoga"
    assert "Desk Yoga" in res_pain.content

def test_chat_conversation_memory_beginner_limitation():
    """Verify assistant remembers beginner status and knee limitation across turns."""
    from models import ChatMessage
    req = ChatRequest(
        user_id="user_prajakta",
        message="Give me a strength workout",
        user_name="Prajakta",
        user_age=25,
        user_role="Software Engineer",
        conversation_history=[
            ChatMessage(role="user", content="I'm a beginner and I have knee pain lately.")
        ]
    )
    res = assistant.process_chat(req)
    assert "beginner-friendly" in res.content.lower()
    assert "knee discomfort" in res.content.lower()
    assert "chair squats" in res.content.lower() or "wall push-ups" in res.content.lower()

def test_chat_sleep_and_nutrition_guidance():
    """Verify calm sleep and nutrition wellness guidance."""
    res_sleep = assistant.process_chat(ChatRequest(
        user_id="user_prajakta",
        message="I have trouble sleeping after working late on my laptop",
        user_name="Prajakta",
        user_age=25
    ))
    assert res_sleep.suggested_activity_id == "mindreset"
    assert "wind-down" in res_sleep.content.lower() or "screen" in res_sleep.content.lower()

    res_nutr = assistant.process_chat(ChatRequest(
        user_id="user_prajakta",
        message="What should I eat for healthy energy while working?",
        user_name="Prajakta",
        user_age=25
    ))
    assert res_nutr.suggested_activity_id == "hydratemate"
    assert "dietitian" in res_nutr.content.lower()

def test_chat_unknown_age_never_invented():
    """Verify unknown age is never invented when missing from profile."""
    import uuid
    req = ChatRequest(
        user_id=f"unknown_guest_{uuid.uuid4().hex[:8]}",
        message="Give me an exercise",
        user_name="Guest",
        user_age=None,
        user_role="Analyst"
    )
    res = assistant.process_chat(req)
    assert "age 28" not in res.content.lower()
    assert "activity level" in res.content.lower() or "limitations" in res.content.lower()
