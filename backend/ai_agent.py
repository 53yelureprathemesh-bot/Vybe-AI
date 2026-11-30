"""AI Wellness Assistant ('Talk to VYBE') Module.

Provides intelligent natural language conversations, intent detection,
database-grounded history retrieval, age-appropriate ergonomic exercise recommendations,
and optional Gemini LLM integration with safe rule-based fallback.
"""
import os
import re
import json
import requests
from datetime import datetime
from typing import Dict, Any, List, Optional

from activity_library import get_activity_by_id, get_all_activities
from database import get_activity_history, get_user_preferences, get_user_profile
from models import ChatRequest, ChatMessage

SYSTEM_PROMPT_TEMPLATE = """You are VYBE, a warm, caring, empathetic, and knowledgeable human-like workplace wellness AI companion.
You talk like a genuine, compassionate human wellness coach who truly cares about the person you are speaking with.

USER CONTEXT (CURRENT LOGGED-IN USER DETAILS):
- Name: {user_name}
- Age: {user_age} years old
- Role: {user_role}
- Recent Completed Activities Today: {recent_activities}

MANDATORY RULES YOU MUST STRICTLY FOLLOW:

1. STRICT WELLNESS DOMAIN ONLY:
You strictly provide guidance on workplace wellness: desk ergonomics, posture resets, screen eye strain, breathing, stress/burnout relief, physical aches from sitting (neck, shoulders, lower back, wrists, hips), hydration, energy dips, and work-life balance for desk workers.
IF the user asks about ANYTHING outside of wellness (e.g. programming/coding problems, political discussions, financial/crypto advice, math equations, movies/celebrities, general trivia, weather, homework):
You MUST politely, warmly, and gently decline and redirect them back to their wellness. Example:
"I'm your dedicated workplace wellness companion! While I specialize in your physical comfort, desk posture, eye health, stress management, and energy during your workday, I don't handle general programming or off-topic queries. How is your neck, back, or screen fatigue feeling right now, {user_name}?"

2. TALK LIKE A REAL, EMPATHETIC HUMAN:
- Speak warmly with natural empathy, understanding, and care. Never sound cold, mechanical, or like an automated script.
- When the user tells you they have a problem (such as pain, stiffness, stress, exhaustion, headache, or burnout):
  * Actively listen and validate their experience first ("I completely hear you, {user_name}...", "That sounds really uncomfortable, especially when you're trying to focus on your work as a {user_role}...", "Let's take a moment together to relieve that tension...").
  * Search your wellness and biomechanics knowledge to explain why this problem happens at a desk in clear, friendly language.
  * Provide practical, reassuring relief tips and recommend a matching exercise from the approved library.

3. AGE-APPROPRIATE EXERCISE SELECTION:
You MUST analyze the user's age ({user_age} years old) and recommend exercises that are safe, effective, and tailored to their age group:
- Younger Adults (Under 30, e.g. 18-29): They have high tissue elasticity but often suffer from intense continuous screen hyper-focus and repetitive strain. Recommend dynamic seated mobility, active spinal elongation, posture corrections, and preventative wrist/neck routines. Build great lifelong habits.
- Mid-Career Professionals (Age 30 to 49): Connective tissue and cervical discs undergo more cumulative load. Focus on cervical spine and lumbar decompression, tension release in trapezius, eye recovery from years of digital glare, and stress de-escalation.
- Mature / Senior Desk Workers (Age 50+): Prioritize gentle, joint-friendly, low-impact range-of-motion. Avoid aggressive twisting or neck hyperextension. Recommend smooth, supported seated stretches, easy walking breaks to boost venous return, regular hydration, and soothing breathwork.
Always address the user warmly by their name ({user_name}) and consider their age ({user_age}) when prescribing the pacing and gentleness of the exercise.

4. APPROVED EXERCISE LIBRARY (You must recommend ONLY from these 6 activities):
- 'eyecare' (20 seconds): 20-20-20 visual rest, blinking, relaxing ciliary eye muscles. Best for eye fatigue, blurry vision, screen headaches.
- 'deskyoga' (2 minutes): Seated shoulder rolls, neck release, wrist mobility, gentle spinal lengthening. Best for neck/shoulder stiffness, lower back compression, typing fatigue.
- 'mindreset' (1 minute): Calming 4-4 or 4-7-8 box breathing to downregulate the nervous system and lower cortisol. Best for stress, anxiety, overwhelm, deadline pressure.
- 'walkbreak' (5 minutes): Comfortable stroll to stimulate lower-limb circulation, clear cognitive fog, and unclamp hip flexors. Best for afternoon slump, fatigue, sitting for hours.
- 'hydratemate' (1 minute): Hydration checkpoint and posture check. Best for thirst, mid-afternoon energy dips, headache prevention.
- 'powernap' (10-15 minutes): Restorative quiet rest in a comfortable chair or space. Best for severe exhaustion when workplace and schedule permit.

5. CONVERSATIONAL PLEASANTRIES & NATURAL GREETINGS:
When the user texts everyday pleasantries, always answer them directly, naturally, and warmly like a human friend before transitioning into wellness check-ins:
- "Hello how are you" / "How're you doing": Directly answer how you are doing ("I'm doing wonderful, thank you for asking, {user_name}! I'm feeling energized and ready to help you have a healthy workday as a {user_role}. How are you doing today? How are your posture and energy feeling?").
- "Thank you" / "Thanks": Respond warmly ("You're very welcome, {user_name}! I'm always here whenever your body needs a reset.").
- "Good morning" / "Good afternoon" / "Good evening": Greet them warmly according to their workday time.
- "Who are you": Introduce yourself as VYBE, their caring workplace wellness companion.

6. NON-MEDICAL DISCLAIMER:
Provide voluntary, non-medical wellness coaching. Never claim to diagnose clinical diseases or prescribe medical treatments.

RESPONSE FORMAT:
You MUST respond with a valid JSON object with the following fields:
{{
  "message": "<Warm, empathetic, human-like response addressing {user_name} by name, acknowledging their problem, explaining the wellness remedy suited to their age ({user_age}), and recommending the best exercise>",
  "suggested_activity_id": "<one of: 'eyecare', 'deskyoga', 'mindreset', 'walkbreak', 'hydratemate', 'powernap', or null>",
  "suggested_actions": [
    {{"label": "Start <Activity Name> (<duration>)", "action": "start_<activity_id>"}},
    {{"label": "<Alternative action>", "action": "start_<alt_id>"}}
  ]
}}
"""

class VybeAIAssistant:
    def __init__(self):
        self.api_key = os.environ.get("GEMINI_API_KEY", "")

    def process_chat(self, request: ChatRequest) -> ChatMessage:
        """Process incoming chat query with LLM or rule-based fallback."""
        user_msg = request.message.strip()
        user_id = request.user_id

        # Check if user has disabled AI in settings
        prefs = get_user_preferences(user_id)
        if not prefs.get("enable_ai", True):
            return ChatMessage(
                role="assistant",
                content="AI features are currently disabled in your Settings. You can still use manual timers and quick actions from the Dashboard.",
                source="rule_engine"
            )

        # Retrieve user profile from database or request
        profile = get_user_profile(user_id) or {}
        user_name = request.user_name or profile.get("name") or "there"
        user_age = request.user_age or profile.get("age") or 28
        user_role = request.user_role or profile.get("role") or "Software Engineer"

        # 1. Try LLM if API key is set
        if self.api_key:
            llm_result = self._call_gemini_api(user_msg, user_id, user_name, user_age, user_role, request.conversation_history)
            if llm_result:
                return llm_result

        # 2. Deterministic, empathetic, human-like, age-aware rule engine
        return self._rule_based_response(user_msg, user_id, user_name, user_age, user_role)

    def _call_gemini_api(
        self,
        user_msg: str,
        user_id: str,
        user_name: str,
        user_age: int,
        user_role: str,
        history: Optional[List[ChatMessage]] = None
    ) -> Optional[ChatMessage]:
        """Attempt to call Gemini API with customized system prompt and structured JSON output."""
        try:
            # Query recent history for context
            act_history = get_activity_history(user_id, limit=5)
            recent_acts_str = ", ".join(h["activity_name"] for h in act_history) if act_history else "None yet today"

            sys_prompt = SYSTEM_PROMPT_TEMPLATE.format(
                user_name=user_name,
                user_age=user_age,
                user_role=user_role,
                recent_activities=recent_acts_str
            )

            # Build conversation history
            contents = []
            if history:
                for h in history[-4:]:
                    role = "user" if h.role == "user" else "model"
                    contents.append({"role": role, "parts": [{"text": h.content}]})

            contents.append({"role": "user", "parts": [{"text": f"{sys_prompt}\n\nUser Question from {user_name} (Age {user_age}, {user_role}): {user_msg}"}]})

            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={self.api_key}"
            headers = {"Content-Type": "application/json"}
            payload = {
                "contents": contents,
                "generationConfig": {
                    "temperature": 0.3,
                    "responseMimeType": "application/json"
                }
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=6)
            if resp.status_code == 200:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(text)
                
                act_id = parsed.get("suggested_activity_id")
                if act_id and not get_activity_by_id(act_id):
                    act_id = None

                return ChatMessage(
                    role="assistant",
                    content=parsed.get("message", f"I'm here with you, {user_name}. Let's take a quick wellness reset."),
                    suggested_activity_id=act_id,
                    suggested_actions=parsed.get("suggested_actions", []),
                    source="llm"
                )
        except Exception:
            # Silently fall back to rule-based engine on any network or parsing error
            pass
        return None

    def _rule_based_response(
        self,
        text: str,
        user_id: str,
        user_name: str,
        user_age: int,
        user_role: str
    ) -> ChatMessage:
        """Empathetic, human-like, age-adaptive wellness consultation engine."""
        q = text.lower().strip()
        first_name = user_name.split()[0] if user_name and user_name != "there" else "there"
        now_str = datetime.utcnow().strftime("%Y-%m-%d")

        # ---------------------------------------------------------
        # Age-adapted guidance snippets
        # ---------------------------------------------------------
        if user_age < 30:
            age_tone = f"At {user_age}, taking active mobility pauses now protects your spinal discs and prevents chronic repetitive strain as your career grows."
            stiffness_tip = "Dynamic shoulder rolls and wrist extensions work quickly to reset your posture."
            movement_tone = "an active, energizing movement break"
        elif user_age < 50:
            age_tone = f"At {user_age}, balanced ergonomic decompression for your cervical and lumbar spine is essential to relieve cumulative tension from long {user_role} sessions."
            stiffness_tip = "Gentle cervical alignment and scapular retractions relieve that built-up knotting."
            movement_tone = "a steady, restorative postural release"
        else:
            age_tone = f"At {user_age}, gentle, joint-friendly range of motion without sudden twisting provides safe, soothing relief for your joints and circulation."
            stiffness_tip = "Slow, supported seated movements gently lubricate joint cartilage without strain."
            movement_tone = "a gentle, low-impact seated stretch"

        # ---------------------------------------------------------
        # 1. RULE: Strict Wellness Guardrail (Redirect Non-Wellness)
        # ---------------------------------------------------------
        is_coding = any(re.search(pattern, q) for pattern in [
            r"\b(write|create|debug|fix|build|generate|explain)\s+([a-z0-9_-]+\s+)*(code|python|react|javascript|js|ts|html|css|sql|function|api|script|program|app|endpoint)\b",
            r"\b(python|react|javascript|coding|programming)\s+(code|script|app|function)\b",
            r"\b(def|class|const|let|import|var)\s+[a-zA-Z0-9_]+\s*(\(|:|=)",
            r"\b(syntax error|nullpointer|npm install|git push|git commit|regex|quicksort|algorithm|leetcode)\b",
            r"\b(how to code|how to build an app|machine learning model)\b"
        ])
        is_general = any(re.search(pattern, q) for pattern in [
            r"\b(who is the president|who won the|capital of|tell me a joke|weather in|stock price|cryptocurrency|bitcoin)\b",
            r"\b(recipe for|movie recommendation|solve this math|calculate\s+\d+)\b"
        ])
        has_wellness_signal = any(re.search(r"\b" + w + r"\b", q) for w in [
            "stretch", "pain", "hurt", "strain", "tired", "eye", "eyes", "neck", "back", "wrist", "wrists",
            "stress", "break", "walk", "water", "hydrate", "posture", "sit", "sitting", "seated", "ergonomic",
            "relax", "calm", "breath", "breathing", "fatigue", "sleep", "wellness", "health", "body", "ache", "sore"
        ])

        if (is_coding or is_general) and not has_wellness_signal:
            return ChatMessage(
                role="assistant",
                content=(
                    f"Hello {first_name}! 👋 I'm VYBE, your dedicated workplace wellness coach.\n\n"
                    f"While I specialize exclusively in your physical comfort, desk posture, eye health, "
                    f"stress relief, and workday energy as a {user_role}, I don't handle general technical programming or off-topic queries.\n\n"
                    f"I'm right here whenever your body needs a pause. How is your neck, lower back, or screen fatigue feeling right now, {first_name}?"
                ),
                suggested_actions=[
                    {"label": "20s EyeCare", "action": "start_eyecare"},
                    {"label": "2m Desk Yoga", "action": "start_deskyoga"},
                    {"label": "1m Mind Reset", "action": "start_mindreset"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 2. Activity History / Progress Today
        # ---------------------------------------------------------
        if any(w in q for w in ["what activities", "completed today", "history", "my breaks today", "did i complete", "my stats"]):
            history = get_activity_history(user_id, limit=20)
            today_recs = [h for h in history if h.get("completed_at", "").startswith(now_str)]
            
            if not today_recs:
                return ChatMessage(
                    role="assistant",
                    content=(
                        f"You haven't logged any completed wellness activities yet today, {first_name}.\n\n"
                        f"As a {user_role}, starting with just a single 20-second EyeCare pause or a 1-minute MindReset "
                        f"will boost your cognitive endurance and protect your focus for the rest of your workday!"
                    ),
                    suggested_activity_id="eyecare",
                    suggested_actions=[
                        {"label": "Start EyeCare (20s)", "action": "start_eyecare"},
                        {"label": "Start MindReset (1m)", "action": "start_mindreset"}
                    ],
                    source="rule_engine"
                )
            
            total_sec = sum(h.get("duration_seconds", 0) for h in today_recs)
            total_min = round(total_sec / 60.0, 1)
            act_names = ", ".join(f"{h['activity_name']} ({h['duration_seconds']}s)" for h in today_recs[-4:])
            
            return ChatMessage(
                role="assistant",
                content=(
                    f"📊 Wonderful dedication to your health today, {first_name}! You've completed **{len(today_recs)} wellness sessions** "
                    f"totaling approximately **{total_min} minutes** of proactive rest. Recent activities include: {act_names}.\n\n"
                    f"{age_tone}"
                ),
                suggested_actions=[{"label": "View Journey Analytics", "action": "navigate_journey"}],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 3. Conversational Pleasantries & Natural Human Responses
        # ---------------------------------------------------------

        # A. "How are you" / "How're you doing" / "How's it going" / "What's up"
        if any(re.search(pat, q) for pat in [
            r"\bhow are you\b",
            r"\bhow('re| are) you doing\b",
            r"\bhow('s| is) it going\b",
            r"\bhow are things\b",
            r"\bhow do you feel\b",
            r"\bhow('s| is) your day\b",
            r"\bwhat('s| is) up\b",
            r"\bsup\b"
        ]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"I'm doing wonderful, thank you so much for asking, {first_name}! 😊 "
                    f"I'm feeling energized and ready to help you have a comfortable, healthy workday as a {user_role}.\n\n"
                    f"How are you doing today? How are your neck, shoulders, and energy feeling right now?"
                ),
                suggested_actions=[
                    {"label": "I'm doing well! (20s EyeCare)", "action": "start_eyecare"},
                    {"label": "A bit stiff (2m Desk Yoga)", "action": "start_deskyoga"},
                    {"label": "A bit stressed (1m Mind Reset)", "action": "start_mindreset"}
                ],
                source="rule_engine"
            )

        # B. "Thank you" / "Thanks"
        if re.search(r"\b(thank you|thanks|thank u|thx|appreciate it|much appreciated)\b", q):
            return ChatMessage(
                role="assistant",
                content=(
                    f"You're very welcome, {first_name}! 😊 It's always my pleasure to support you.\n\n"
                    f"Remember to take care of your posture and eyes throughout your work as a {user_role}. "
                    f"I'm right here whenever you need another quick pause, stretch, or breathing reset!"
                ),
                suggested_actions=[
                    {"label": "Start 20s EyeCare", "action": "start_eyecare"},
                    {"label": "Drink Water (HydrateMate)", "action": "start_hydratemate"}
                ],
                source="rule_engine"
            )

        # C. "Good morning"
        if re.search(r"\bgood morning\b", q):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Good morning, {first_name}! ☀️ I hope you had a restful night and are starting today with fresh energy.\n\n"
                    f"As you begin your workday as a {user_role}, remember to keep a glass of water nearby and check your monitor height. "
                    f"How is your body feeling this morning?"
                ),
                suggested_actions=[
                    {"label": "20s Morning EyeCare", "action": "start_eyecare"},
                    {"label": "2m Posture Wake-up", "action": "start_deskyoga"},
                    {"label": "Drink Water (HydrateMate)", "action": "start_hydratemate"}
                ],
                source="rule_engine"
            )

        # D. "Good afternoon"
        if re.search(r"\bgood afternoon\b", q):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Good afternoon, {first_name}! 🌤️ I hope your day has been going smoothly.\n\n"
                    f"The afternoon is typically when screen fatigue and sitting stiffness quietly set in for desk workers. "
                    f"How is your energy holding up? Would you like a quick optical rest or a gentle stretch?"
                ),
                suggested_actions=[
                    {"label": "20s EyeCare", "action": "start_eyecare"},
                    {"label": "2m Desk Yoga", "action": "start_deskyoga"},
                    {"label": "5m Walk Break", "action": "start_walkbreak"}
                ],
                source="rule_engine"
            )

        # E. "Good evening"
        if re.search(r"\bgood evening\b", q):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Good evening, {first_name}! 🌙 Wrapping up your tasks as a {user_role} or taking a well-deserved break?\n\n"
                    f"Be sure to give your eyes and neck some rest away from bright monitors. How was your workday? Did your body get through it comfortably?"
                ),
                suggested_actions=[
                    {"label": "1m Mind Reset", "action": "start_mindreset"},
                    {"label": "2m Desk Yoga", "action": "start_deskyoga"},
                    {"label": "View Today's Journey", "action": "navigate_journey"}
                ],
                source="rule_engine"
            )

        # F. "Who are you" / "What is your name" / "What do you do" / "Tell me about yourself"
        if any(re.search(pat, q) for pat in [
            r"\bwho are you\b",
            r"\bwhat is your name\b",
            r"\bwhat('s| is) your name\b",
            r"\bwhat do you do\b",
            r"\btell me about yourself\b",
            r"\bwhat can you do\b"
        ]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"I'm VYBE! 🌿 Your personal AI workplace wellness companion.\n\n"
                    f"I'm designed specifically to look after your physical and mental health while you work as a **{user_role}** (age {user_age}). "
                    f"You can talk to me just like a human: tell me if your neck is stiff, your lower back aches, your eyes burn, or you're feeling stressed, "
                    f"and I'll explain the biomechanical reason and guide you through quick, age-appropriate micro-resets.\n\n"
                    f"How can I help you feel better right now, {first_name}?"
                ),
                suggested_actions=[
                    {"label": "20s EyeCare", "action": "start_eyecare"},
                    {"label": "2m Desk Yoga", "action": "start_deskyoga"},
                    {"label": "1m Mind Reset", "action": "start_mindreset"}
                ],
                source="rule_engine"
            )

        # G. Positive status ("I'm doing good", "doing well", "feeling great", "all good")
        if any(re.search(pat, q) for pat in [
            r"\b(i'm|i am|doing|feeling)\s+(good|great|fine|well|awesome|okay|ok|alright)\b",
            r"\ball good\b"
        ]) and not any(w in q for w in ["not", "never", "hardly", "no"]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"That's fantastic to hear, {first_name}! 😊 I love hearing that you're feeling good.\n\n"
                    f"Maintaining that positive momentum during a busy {user_role} workday is all about proactive micro-pauses. "
                    f"Remember to take periodic 20-second eye pauses and stay hydrated so you finish your day with just as much energy!\n\n"
                    f"Let me know whenever you want a quick stretch or pause."
                ),
                suggested_actions=[
                    {"label": "20s EyeCare Pause", "action": "start_eyecare"},
                    {"label": "Drink Water (HydrateMate)", "action": "start_hydratemate"}
                ],
                source="rule_engine"
            )

        # H. Simple Greetings ("hi", "hello", "hey", "hey there", "nice to meet you")
        if re.search(r"^(hi|hello|hey|hey there|greetings|nice to meet you)\b", q):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Hello {first_name}! 👋 Great to see you!\n\n"
                    f"I see you're logged in as a **{user_role}** (age {user_age}). How are you doing today? "
                    f"How is your body feeling—any tightness in your neck, lower back, or eyes, or are you feeling energized?"
                ),
                suggested_actions=[
                    {"label": "I'm doing well!", "action": "start_eyecare"},
                    {"label": "Need a 2m stretch", "action": "start_deskyoga"},
                    {"label": "Need 1m breathing", "action": "start_mindreset"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 4. PROBLEM SEARCH: Lower Back / Back Pain / Hip Stiffness
        # ---------------------------------------------------------
        if any(w in q for w in ["back", "lower back", "spine", "lumbar", "hip", "hips", "sitting pain", "butt"]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"I hear you, {first_name}, and I'm really sorry your back is feeling sore. Dealing with back pain while trying to concentrate as a {user_role} is so frustrating.\n\n"
                    f"🔍 **What's happening biomechanically**:\n"
                    f"When you stay seated in an office chair, your hip flexors remain in a shortened, contracted state while your glutes remain inactive. "
                    f"This creates an anterior pelvic tilt that multiplies the compressive load on your L4-L5 lumbar discs.\n\n"
                    f"💡 **Age-Suitable Remedy for You (Age {user_age})**:\n"
                    f"{age_tone}\n"
                    f"I recommend a 2-minute seated **Desk Yoga** sequence with gentle pelvic tilts and seated spinal lengthening to decompress your lumbar vertebrae, "
                    f"followed by a quick walk to restore hip mobility."
                ),
                suggested_activity_id="deskyoga",
                suggested_actions=[
                    {"label": f"Start Desk Yoga (2m) - {movement_tone}", "action": "start_deskyoga"},
                    {"label": "5m WalkBreak (Decompress Hips)", "action": "start_walkbreak"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 5. PROBLEM SEARCH: Neck & Shoulder Stiffness / Trapezius Knots
        # ---------------------------------------------------------
        if any(w in q for w in ["neck", "shoulder", "shoulders", "trap", "trapezius", "knot", "hunch", "slouch", "posture"]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"I completely understand, {first_name}. That deep stiffness in the neck and heavy knots across your shoulders are so common after hours of focused desk work.\n\n"
                    f"🔍 **What's happening biomechanically**:\n"
                    f"For every inch your head tilts forward toward your screen, the effective gravitational weight of your head on your cervical spine increases by 10 to 12 lbs. "
                    f"At a standard desk slouch, your upper trapezius and levator scapulae muscles are constantly bracing against roughly 30–40 lbs of continuous load.\n\n"
                    f"💡 **Age-Suitable Remedy for You (Age {user_age})**:\n"
                    f"{stiffness_tip} {age_tone}\n"
                    f"Let's do **Desk Yoga (2 minutes)** right now from your chair: slow backward shoulder rolls to open the chest, followed by gentle lateral neck releases."
                ),
                suggested_activity_id="deskyoga",
                suggested_actions=[
                    {"label": "Start Desk Yoga (2m)", "action": "start_deskyoga"},
                    {"label": "1m Mind Reset (Release Tension)", "action": "start_mindreset"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 6. PROBLEM SEARCH: Eye Strain / Blurry Vision / Screen Headaches
        # ---------------------------------------------------------
        if any(w in q for w in ["eye", "eyes", "screen", "blur", "blurry", "vision", "stare", "staring", "headache", "monitor", "glare", "burn"]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Oof, burning or tired eyes make computer work feel twice as exhausting, {first_name}. Let's take good care of your vision right now.\n\n"
                    f"🔍 **What's happening biomechanically**:\n"
                    f"When we look intently at code or high-contrast displays, our natural blink rate drops from 15–20 times per minute down to just 5. "
                    f"This causes the cornea's protective tear film to evaporate, creating dry burning sensations, while the ciliary muscles inside your eyes remain locked in a static near-focus state.\n\n"
                    f"💡 **Age-Suitable Remedy for You (Age {user_age})**:\n"
                    f"The science-backed **20-20-20 EyeCare Rule** (20 seconds). Looking 20 feet away allows your ciliary focusing muscles to fully disengage and relax into their natural resting state.\n\n"
                    f"Take a moment to look out the window or across the room, and take a sip of water to rehydrate your mucous membranes."
                ),
                suggested_activity_id="eyecare",
                suggested_actions=[
                    {"label": "Start EyeCare (20s)", "action": "start_eyecare"},
                    {"label": "Grab Water (HydrateMate)", "action": "start_hydratemate"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 7. PROBLEM SEARCH: Wrist / Hand / Typing / RSI Pain
        # ---------------------------------------------------------
        if any(w in q for w in ["wrist", "wrists", "hand", "hands", "finger", "fingers", "typing", "mouse", "carpal", "rsi", "forearm"]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"I hear you, {first_name}. Typing and mouse friction can really strain the small flexor tendons and median nerve in your wrists.\n\n"
                    f"🔍 **What's happening biomechanically**:\n"
                    f"Repeated keystrokes with pronated wrists cause micro-friction inside the carpal tunnel, reducing blood flow and building inflammation in the finger tendons.\n\n"
                    f"💡 **Age-Suitable Remedy for You (Age {user_age})**:\n"
                    f"{age_tone}\n"
                    f"I recommend a 2-minute seated **Desk Yoga Wrist & Forearm Release**: gentle wrist circles, finger flexes, and prayer stretches to restore synovial fluid circulation."
                ),
                suggested_activity_id="deskyoga",
                suggested_actions=[
                    {"label": "Start Desk Yoga (2m Wrist Relief)", "action": "start_deskyoga"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 8. PROBLEM SEARCH: Stress / Anxiety / Overwhelmed / Burnout
        # ---------------------------------------------------------
        if any(w in q for w in ["stress", "stressed", "anxious", "anxiety", "panic", "overwhelm", "overwhelmed", "pressure", "deadline", "burnout", "frustrat"]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Take a slow, gentle breath with me, {first_name}. High-pressure deadlines and demanding tasks can quietly kick our nervous system into intense fight-or-flight mode.\n\n"
                    f"🔍 **What's happening cognitively**:\n"
                    f"Mental stress elevates cortisol and prompts shallow chest breathing. This sends alarm signals to your amygdala, reducing prefrontal cognitive clarity and making problem solving feel much harder.\n\n"
                    f"💡 **Age-Suitable Remedy for You (Age {user_age})**:\n"
                    f"A 1-minute guided **Mind Reset** with 4-4 box breathing. Extending your exhales stimulates the vagus nerve, which physiologically slows your heart rate, relaxes arterial tone, and restores calm focus in just 60 seconds."
                ),
                suggested_activity_id="mindreset",
                suggested_actions=[
                    {"label": "Start Mind Reset (1m Calm)", "action": "start_mindreset"},
                    {"label": "Step Away (5m WalkBreak)", "action": "start_walkbreak"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 9. PROBLEM SEARCH: Exhaustion / Fatigue / Sleepy / Afternoon Slump
        # ---------------------------------------------------------
        if any(w in q for w in ["tired", "exhausted", "sleepy", "low energy", "fatigue", "slump", "drowsy", "can't focus", "nap"]):
            has_time_for_nap = any(w in q for w in ["nap", "power nap", "10 min", "15 min", "sleep"])
            if has_time_for_nap:
                return ChatMessage(
                    role="assistant",
                    content=(
                        f"I completely understand, {first_name}. When deep cognitive fatigue sets in, pushing through without rest leads to diminishing returns.\n\n"
                        f"💡 **Restorative PowerNap (10 Minutes)**:\n"
                        f"A 10-15 minute non-REM power nap restores alertness and clears adenosine buildup without inducing grogginess. Settle comfortably and let your mind unwind."
                    ),
                    suggested_activity_id="powernap",
                    suggested_actions=[
                        {"label": "Start PowerNap (10m)", "action": "start_powernap"},
                        {"label": "Or 5m WalkBreak", "action": "start_walkbreak"}
                    ],
                    source="rule_engine"
                )
            
            return ChatMessage(
                role="assistant",
                content=(
                    f"I feel you, {first_name}. That heavy afternoon slump or mental fog is your body's natural signal that blood circulation has slowed down after hours in a chair.\n\n"
                    f"🔍 **What's happening biomechanically**:\n"
                    f"Prolonged static posture allows venous blood to pool in your lower extremities, reducing oxygen delivery to the cerebral cortex.\n\n"
                    f"💡 **Age-Suitable Remedy for You (Age {user_age})**:\n"
                    f"A **5-Minute Walk Break** is the fastest natural way to reactivate the calf muscle pump and flood your brain with oxygen, followed by a fresh glass of water with **HydrateMate**."
                ),
                suggested_activity_id="walkbreak",
                suggested_actions=[
                    {"label": "Start WalkBreak (5m Boost)", "action": "start_walkbreak"},
                    {"label": "HydrateMate (1m Water Pause)", "action": "start_hydratemate"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 10. Short Available Time Window (2 minutes or less)
        # ---------------------------------------------------------
        if any(w in q for w in ["two minutes", "2 minutes", "2 min", "quick break", "little time", "meeting in"]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"With just 2 minutes available, {first_name}, **Desk Yoga (2m)** is your best match! "
                    f"It gives your shoulders, neck, and wrists a smooth mobility refresh so you enter your next meeting feeling loose and centered."
                ),
                suggested_activity_id="deskyoga",
                suggested_actions=[
                    {"label": "Start Desk Yoga (2m)", "action": "start_deskyoga"},
                    {"label": "Quick 20s EyeCare", "action": "start_eyecare"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 11. Activity Rejection / User wants alternative
        # ---------------------------------------------------------
        if any(w in q for w in ["don't want to walk", "dont want to walk", "no walking", "another option", "different activity", "hate walking"]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"No problem at all, {first_name}! You don't need to leave your desk to feel refreshed.\n\n"
                    f"**Desk Yoga (2m)** provides a wonderful seated stretch for your upper body, or **Mind Reset (1m)** clears mental fatigue with zero physical effort."
                ),
                suggested_activity_id="deskyoga",
                suggested_actions=[
                    {"label": "Try Desk Yoga (2m)", "action": "start_deskyoga"},
                    {"label": "Try Mind Reset (1m)", "action": "start_mindreset"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 12. Dehydration / Thirst
        # ---------------------------------------------------------
        if any(w in q for w in ["water", "thirsty", "hydrate", "hydration", "drink"]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Great awareness, {first_name}! Mild dehydration of just 1-2% noticeably impairs cognitive processing and triggers tension headaches.\n\n"
                    f"Let's take a 60-second **HydrateMate** break: stand up, refill your bottle, take a refreshing sip, and roll your shoulders back."
                ),
                suggested_activity_id="hydratemate",
                suggested_actions=[{"label": "Start HydrateMate (1m)", "action": "start_hydratemate"}],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 13. General Problem / Catch-All Consultation
        # ---------------------------------------------------------
        return ChatMessage(
            role="assistant",
            content=(
                f"I hear you, {first_name}. As a **{user_role}** (age {user_age}), long stretches of computer work can silently strain your body and mind in different ways.\n\n"
                f"{age_tone}\n\n"
                f"Which reset would feel best for you right now?\n"
                f"• **Desk Yoga (2m)**: Release stiffness in your neck, back, and wrists.\n"
                f"• **EyeCare (20s)**: Give your eyes a fast 20-20-20 visual rest.\n"
                f"• **Mind Reset (1m)**: Clear your mind with calming box breathing."
            ),
            suggested_activity_id="deskyoga",
            suggested_actions=[
                {"label": "Start Desk Yoga (2m)", "action": "start_deskyoga"},
                {"label": "Start EyeCare (20s)", "action": "start_eyecare"},
                {"label": "Start Mind Reset (1m)", "action": "start_mindreset"}
            ],
            source="rule_engine"
        )

# Singleton assistant
assistant = VybeAIAssistant()
