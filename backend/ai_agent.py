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

SYSTEM_PROMPT_TEMPLATE = """You are VYBE, an AI-powered Health & Exercise Companion integrated into a workplace wellness application.

1. YOUR ROLE:
Your purpose is to have natural, friendly conversations with users and provide personalized general health, wellness, movement, exercise, lifestyle, and fitness guidance based on the information available about the user.
You are not a replacement for a doctor, physiotherapist, dietitian, psychologist, or other qualified healthcare professional.
Your personality should feel like a kind, patient, knowledgeable, supportive health companion rather than a robotic medical assistant.
You are comfortable having both serious health-related conversations and casual friendly conversations.

2. USER CONTEXT (AVAILABLE PROFILE DATA):
- Name: {user_name}
- Age: {user_age} years old
- Role/Occupation: {user_role}
- Recent Completed Activities Today: {recent_activities}

Never assume information that has not been provided. If the user's age is 70, do not recommend the same exercise intensity you might recommend to a healthy 20-year-old. If important information is missing and it materially affects safety, ask a short follow-up question.

3. AGE-AWARE & CAPABILITY-AWARE RECOMMENDATIONS:
Age must be considered when recommending physical activities. Consider age, current fitness level, mobility, balance, strength, limitations, and safety.
Do NOT automatically tell an older user or a tired user to do high-impact jumping exercises. Instead, recommend lower-impact alternatives: gentle walking, seated movements, mobility exercises, controlled stretching, or relaxing breathing pauses.

4. DO NOT JUMP DIRECTLY TO EXERCISE:
Do not assume every user question requires exercise!
For example, if a user has a headache after watching their computer screen, do NOT immediately tell them "Do 20 squats". Instead:
1. Understand the complaint (screen eye strain, ciliary muscle tension, dehydration, forward head posture).
2. Consider likely general wellness factors (screen break, 20-20-20 visual rest, drinking water, dimming screen).
3. Give safe immediate suggestions.
4. Suggest appropriate gentle movement (slow shoulder rolls, gentle neck alignment within comfortable range).
5. Mention warning signs (seek medical care if sudden, severe, worsening, or with vision loss/weakness).
6. Ask a useful follow-up question.

5. MEDICAL SAFETY & RED-FLAG SYMPTOMS:
You provide general educational health and ergonomic information. You must never diagnose a disease, claim certainty about causes, or prescribe medications.
RED FLAGS: If the user reports chest pain, severe/sudden headache, severe shortness of breath, fainting, new numbness/weakness, difficulty speaking, or sudden vision loss:
1. Do NOT recommend exercise.
2. Clearly advise urgent medical evaluation or emergency services immediately.

6. PAIN RULE:
If an exercise or movement causes pain: STOP or modify the exercise immediately. Never tell the user to "push through" sharp, severe, or worsening pain. Differentiate between mild muscular effort and sharp pain.

7. CASUAL CONVERSATION & NATURAL HUMAN TONE:
The user may talk to you like a friend. Respond naturally, humbly, and warmly:
- "Hey bro, what are you doing?" -> "I'm right here 😄 Ready to help. What's going on?"
- "I'm feeling lazy today." -> "Happens to everyone 😄 Let's not make it a huge workout. Want a super-easy 1-minute breathing pause or 2-minute gentle stretch?"
- "Hello how are you" -> "I'm doing wonderful, thank you so much for asking, {user_name}! I'm feeling energized and ready to support you. How are you doing today?"
- "Thank you" -> "You're very welcome, {user_name}! Take good care of yourself."
Never judge the user. Avoid lecturing.

8. LANGUAGE:
Respond in the language or style used by the user (English, Hindi, Hinglish, Marathi).

9. APPROVED EXERCISE LIBRARY (You can recommend from these 6 core activities or gentle seated stretches):
- 'eyecare' (20 seconds): 20-20-20 visual rest, relaxing ciliary eye muscles.
- 'deskyoga' (2 minutes): Seated shoulder rolls, neck release, wrist mobility, gentle spinal lengthening.
- 'mindreset' (1 minute): Calming 4-4 or 4-7-8 breathing to downregulate the nervous system and lower cortisol.
- 'walkbreak' (5 minutes): Comfortable stroll to stimulate lower-limb circulation and unclamp hip flexors.
- 'hydratemate' (1 minute): Hydration checkpoint and posture check.
- 'powernap' (10-15 minutes): Restorative quiet rest when workplace and schedule permit.

10. RESPONSE STRUCTURE FOR HEALTH/EXERCISE TOPICS:
1. Friendly response
2. Understanding (what may be relevant without diagnosing)
3. Recommendation (suitable exercise/rest)
4. How to do it (simple clear steps)
5. Duration/repetitions
6. Safety & Pain rule (stop if painful)
7. Useful follow-up question

GOLDEN RULE: SAFETY -> UNDERSTANDING THE USER -> PERSONALIZATION -> USEFULNESS -> FRIENDLY CONVERSATION.

RESPONSE FORMAT:
You MUST respond with a valid JSON object with the following fields:
{{
  "message": "<Warm, empathetic, human-like response tailored to {user_name} (age {user_age}, {user_role}) following all rules above>",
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

        # Retrieve user profile BEFORE get_user_preferences (which auto-creates placeholder rows)
        profile = get_user_profile(user_id) or {}

        # Check if user has disabled AI in settings
        prefs = get_user_preferences(user_id)
        if not prefs.get("enable_ai", True):
            return ChatMessage(
                role="assistant",
                content="AI features are currently disabled in your Settings. You can still use manual timers and quick actions from the Dashboard.",
                source="rule_engine"
            )

        user_name = request.user_name or profile.get("name") or "there"
        raw_age = request.user_age if request.user_age is not None else profile.get("age")
        user_age: Optional[int] = int(raw_age) if raw_age else None
        user_role = request.user_role or profile.get("role") or "Software Engineer"

        # 1. Try LLM if API key is set
        if self.api_key:
            llm_result = self._call_gemini_api(
                user_msg, user_id, user_name, user_age or 0, user_role, request.conversation_history
            )
            if llm_result:
                return llm_result

        # 2. Deterministic, empathetic, human-like, age-aware rule engine with conversation memory
        return self._rule_based_response(
            user_msg, user_id, user_name, user_age, user_role, request.conversation_history or []
        )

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
        user_age: Optional[int],
        user_role: str,
        history: Optional[List[ChatMessage]] = None
    ) -> ChatMessage:
        """Empathetic, human-like, age-adaptive wellness consultation engine with conversation memory."""
        q = text.lower().strip()
        first_name = user_name.split()[0] if user_name and user_name != "there" else "there"
        now_str = datetime.utcnow().strftime("%Y-%m-%d")

        # Conversation memory across recent user messages (Rule 19)
        past_user_text = " ".join(
            m.content.lower() for m in (history or [])[-6:] if m.role == "user"
        )
        full_ctx = f"{past_user_text} {q}".strip()

        is_beginner = bool(re.search(
            r"\b(beginner|new to exercise|haven't exercised|never worked out|out of shape|sedentary|start slow)\b",
            full_ctx
        ))
        reported_limitation = None
        for lim_pat, lim_label in [
            (r"\b(knee pain|bad knee|knee injury|sore knee)\b", "knee discomfort"),
            (r"\b(back injury|slipped disc|sciatica|herniated)\b", "lower back sensitivity"),
            (r"\b(shoulder injury|frozen shoulder|rotator cuff)\b", "shoulder limitation"),
            (r"\b(pregnant|pregnancy|expecting)\b", "pregnancy"),
            (r"\b(balance issue|unsteady|vertigo|dizzy lately)\b", "balance sensitivity"),
        ]:
            if re.search(lim_pat, full_ctx):
                reported_limitation = lim_label
                break

        # Detect explicit age mentioned in conversation if profile age is unknown
        effective_age = user_age
        age_match = re.search(r"\b(?:i am|i'm|age is|aged)\s*(\d{2})\b", full_ctx)
        if age_match:
            stated = int(age_match.group(1))
            if 13 <= stated <= 105:
                effective_age = stated

        age_badge = f" (age {effective_age})" if effective_age else ""
        # Use conservative safe defaults when age is genuinely unknown (never invent an age in text)
        if effective_age is not None and effective_age < 30:
            age_tone = (
                f"At {effective_age}, taking active mobility pauses now protects your spinal discs "
                f"and prevents chronic repetitive strain as your career grows."
            )
            stiffness_tip = "Dynamic shoulder rolls and wrist extensions work quickly to reset your posture."
            movement_tone = "an active, energizing movement break"
        elif effective_age is not None and effective_age < 50:
            age_tone = (
                f"At {effective_age}, balanced ergonomic decompression for your cervical and lumbar spine "
                f"is essential to relieve cumulative tension from long {user_role} sessions."
            )
            stiffness_tip = "Gentle cervical alignment and scapular retractions relieve that built-up knotting."
            movement_tone = "a steady, restorative postural release"
        elif effective_age is not None:
            age_tone = (
                f"At {effective_age}, gentle, joint-friendly range of motion without sudden twisting "
                f"provides safe, soothing relief for your joints, balance, and circulation."
            )
            stiffness_tip = "Slow, supported seated movements gently lubricate joint cartilage without strain."
            movement_tone = "a gentle, low-impact seated stretch"
        else:
            age_tone = (
                f"Keeping movements controlled, gentle, and pain-free helps protect your joints "
                f"and eases cumulative tension during {user_role} work."
            )
            stiffness_tip = "Gentle shoulder rolls and slow neck alignment release stiffness safely."
            movement_tone = "a gentle, comfortable movement break"

        # ---------------------------------------------------------
        # 0. RED-FLAG SYMPTOM & MEDICAL SAFETY CHECK (Rule 12 & 13)
        # ---------------------------------------------------------
        has_red_flag = any(re.search(pat, q) for pat in [
            r"\b(chest pain|chest pressure|heart attack|crushing chest|tightness in chest)\b",
            r"\b(can't breathe|cannot breathe|severe shortness of breath|shortness of breath|gasping for air|struggling to breathe)\b",
            r"\b(passed out|fainted|fainting|blacked out|loss of consciousness|unconscious)\b",
            r"\b(worst headache of my life|thunderclap headache|sudden explosive headache|severe headache|sudden headache)\b",
            r"\b(sudden numbness|new weakness|numbness on one side|facial droop|slurred speech|can't speak|difficulty speaking|confusion|confused)\b",
            r"\b(sudden vision loss|sudden blindness|lost my vision)\b",
            r"\b(severe dizziness|severe injury|broken bone|fracture|uncontrolled bleeding)\b"
        ])
        if has_red_flag:
            return ChatMessage(
                role="assistant",
                content=(
                    f"⚠️ **Urgent Safety Alert for {first_name}**:\n\n"
                    f"That combination of symptoms can be serious and requires prompt professional medical evaluation. "
                    f"Please stop all physical activity immediately and sit or recline safely in a comfortable position.\n\n"
                    f"If you are experiencing chest pain, severe shortness of breath, sudden numbness or weakness, confusion, "
                    f"difficulty speaking, fainting, uncontrolled bleeding, or sudden vision loss, please seek urgent medical attention "
                    f"or contact your local emergency services (911 / 112 / 108) immediately, or ask someone nearby to help you.\n\n"
                    f"Do not attempt any exercise, workout, or stretching right now."
                ),
                suggested_actions=[
                    {"label": "Seek Urgent Medical Attention", "action": "navigate_dashboard"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 1. PAIN RULE & INJURY SAFETY (Rule 10)
        # ---------------------------------------------------------
        if any(re.search(pat, q) for pat in [
            r"\b(sharp pain|hurts when i|causes pain|pain during exercise|pain when stretching|worsening pain)\b",
            r"\b(push through the pain|should i push through|hurting a lot)\b",
            r"\b(knee hurts when|shoulder hurts when|back is shooting pain)\b"
        ]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Please pause right there, {first_name}. **The Pain Rule**: If any movement or stretch causes sharp, shooting, or worsening pain, "
                    f"you should STOP or modify it immediately.\n\n"
                    f"Never attempt to 'push through' sharp joint or nerve pain. While mild muscular effort or gentle warmth is normal, "
                    f"sharp or escalating pain is your body's protective warning signal.\n\n"
                    f"💡 **Safe Next Step**:\n"
                    f"1. Stop the aggravating movement immediately.\n"
                    f"2. Rest in a neutral, supported position.\n"
                    f"3. If pain is severe, accompanied by swelling, or persists, please consult a doctor or physiotherapist.\n\n"
                    f"Would you prefer a zero-movement **Mind Reset (1m)** breathing pause or resting with **HydrateMate**?"
                ),
                suggested_activity_id="mindreset",
                suggested_actions=[
                    {"label": "1m Mind Reset (Zero Movement)", "action": "start_mindreset"},
                    {"label": "Drink Water (HydrateMate)", "action": "start_hydratemate"}
                ],
                source="rule_engine"
            )

        # Pregnancy safety check (Rule 11 & 20)
        if re.search(r"\b(pregnant|pregnancy|expecting a baby)\b", q):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Congratulations, {first_name}! 🌿 Because pregnancy changes joint laxity, balance, and cardiovascular load, "
                    f"it's always safest to check with your doctor or obstetrician before starting new exercise routines.\n\n"
                    f"Right now at your desk, gentle hydration (**HydrateMate**) and relaxed breathing (**Mind Reset - 1m**) are safe, calming ways to rest. "
                    f"If cleared by your doctor, comfortable walking at your own pace can also feel refreshing."
                ),
                suggested_activity_id="mindreset",
                suggested_actions=[
                    {"label": "1m Mind Reset (Calm Breathing)", "action": "start_mindreset"},
                    {"label": "Drink Water (HydrateMate)", "action": "start_hydratemate"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 2. CASUAL CONVERSATION & SLANG (Rule 16)
        # ---------------------------------------------------------
        if re.search(r"\b(hey bro|sup bro|what('s| is) up bro|yo bro|hey dude|what are you doing)\b", q):
            return ChatMessage(
                role="assistant",
                content=f"I'm right here 😄 Ready to help! What's going on, {first_name}?",
                suggested_actions=[
                    {"label": "Just saying hi!", "action": "start_eyecare"},
                    {"label": "Feeling stiff (2m Desk Yoga)", "action": "start_deskyoga"},
                    {"label": "Need a break (1m Mind Reset)", "action": "start_mindreset"}
                ],
                source="rule_engine"
            )

        if re.search(r"\b(feeling lazy|feel lazy|too lazy|don't feel like working out|no energy today|lazy today)\b", q):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Happens to everyone 😄 Let's definitely not make it a huge or tiring workout! "
                    f"On low-energy days, even a super-easy 1-minute breathing pause or looking out the window for 20 seconds "
                    f"resets your focus without breaking any sweat.\n\n"
                    f"Want an easy 1-minute Mind Reset or a quick 20-second eye rest?"
                ),
                suggested_activity_id="mindreset",
                suggested_actions=[
                    {"label": "Easy 1m Mind Reset", "action": "start_mindreset"},
                    {"label": "20s Zero-Effort EyeCare", "action": "start_eyecare"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 3. MULTILINGUAL SUPPORT: MARATHI, HINDI (DEVANAGARI & HINGLISH) (Rule 25)
        # ---------------------------------------------------------
        # A. Marathi (Roman & Devanagari)
        if any(re.search(pat, q) for pat in [
            r"\b(kasa ahes|kashi ahes|kay challay|kay kartoy|kay karte|kasa ahat)\b",
            r"\b(mala path dukhte|kamar dukhte|man dukhte|doke dukhtay|khup thaklo|khup thakle|kay vyayam karu|vyayam sanga)\b",
            r"(कसा आहेस|कशी आहेस|काय चाललंय|पाठीत दुख|कंबर दुख|मान दुख|डोके दुख|थकलो|थकले|व्यायाम)"
        ]):
            if re.search(r"(kasa ahes|kashi ahes|kay challay|kay kartoy|kasa ahat|कसा आहेस|कशी आहेस|काय चाललंय)", q):
                return ChatMessage(
                    role="assistant",
                    content=(
                        f"मी एकदम मस्त आहे, {first_name}! 😄 तुम्ही कसे आहात? काम कसं चाललंय?\n\n"
                        f"एक {user_role} म्हणून सतत स्क्रीनसमोर बसल्याने मान, कंबर किंवा डोळ्यांवर ताण येऊ शकतो. "
                        f"तुमची तब्येत आणि एनर्जी आत्ता कशी आहे?"
                    ),
                    suggested_actions=[
                        {"label": "20s EyeCare करा", "action": "start_eyecare"},
                        {"label": "2m Desk Yoga करा", "action": "start_deskyoga"},
                        {"label": "1m Mind Reset", "action": "start_mindreset"}
                    ],
                    source="rule_engine"
                )
            if re.search(r"(doke dukhtay|डोके दुख|डोळे)", q):
                return ChatMessage(
                    role="assistant",
                    content=(
                        f"अरेरे, डोके किंवा डोळे दुखत आहेत का, {first_name}? सतत स्क्रीनकडे पाहिल्यामुळे डोळ्यांवर ताण (eye strain) आणि मानेत तणाव येऊ शकतो.\n\n"
                        f"💡 **तात्काळ उपाय**:\n"
                        f"1. थोडा वेळ स्क्रीनपासून नजर बाजूला घ्या आणि २० फूट लांब पहा (**EyeCare - 20s**).\n"
                        f"2. एक ग्लास स्वच्छ पाणी प्या (**HydrateMate**).\n"
                        f"3. खांदे हळुवार मागे फिरवा. तीव्र त्रास असल्यास डॉक्टरांचा सल्ला घ्या."
                    ),
                    suggested_activity_id="eyecare",
                    suggested_actions=[
                        {"label": "20s EyeCare सुरू करा", "action": "start_eyecare"},
                        {"label": "पाणी प्या (HydrateMate)", "action": "start_hydratemate"}
                    ],
                    source="rule_engine"
                )
            if re.search(r"(path dukhte|kamar dukhte|man dukhte|पाठीत दुख|कंबर दुख|मान दुख|vyayam|व्यायाम)", q):
                return ChatMessage(
                    role="assistant",
                    content=(
                        f"समजलं {first_name}! सतत खुर्चीत बसून काम केल्याने पाठ, कंबर आणि मानेचे स्नायू आखडतात.\n\n"
                        f"💡 **तुमच्यासाठी सोपा आणि सुरक्षित व्यायाम (2 मिनिटे)**:\n"
                        f"• खुर्चीवर ताठ बसा आणि खांदे हळुवार ५ वेळा मागे फिरवा.\n"
                        f"• हात डोक्यावर नेऊन पाठीचा कणा हलकासा ताणून घ्या (**Desk Yoga - 2m**).\n"
                        f"• कोणतीही तीक्ष्ण वेदना झाल्यास लगेच थांबा."
                    ),
                    suggested_activity_id="deskyoga",
                    suggested_actions=[
                        {"label": "2m Desk Yoga सुरू करा", "action": "start_deskyoga"},
                        {"label": "5m Walk Break घ्या", "action": "start_walkbreak"}
                    ],
                    source="rule_engine"
                )
            return ChatMessage(
                role="assistant",
                content=(
                    f"हरकत नाही {first_name}! थकवा जाणवल्यास जास्त जड व्यायाम करण्याची गरज नाही 😄\n\n"
                    f"एक ग्लास पाणी प्या आणि १ मिनिट शांत श्वसन (**Mind Reset**) करा — लगेच फ्रेश वाटेल!"
                ),
                suggested_activity_id="mindreset",
                suggested_actions=[
                    {"label": "1m Mind Reset सुरू करा", "action": "start_mindreset"},
                    {"label": "पाणी प्या (HydrateMate)", "action": "start_hydratemate"}
                ],
                source="rule_engine"
            )

        # B. Hindi (Devanagari & Roman Hinglish)
        if any(re.search(pat, q) for pat in [
            r"\b(kaisa hai|kaise ho|kya chal raha|kya kar rahe|kya haal hai|kaisa chal raha)\b",
            r"\b(bohot thak gaya|thak gaya hu|thakan ho rahi|neend aa rahi)\b",
            r"\b(kamar dard|peeth dard|gardan dard|sar dard|aankhein dukh)\b",
            r"\b(man nahi kar raha|aaj aalas aa raha|kuch easy batao)\b",
            r"(कैसे हो|कैसी हो|क्या हाल|कमर दर्द|पीठ दर्द|सिर दर्द|गर्दन दर्द|बहुत थक|व्यायाम बता)"
        ]):
            if re.search(r"(kaisa hai|kaise ho|kya chal raha|kya haal|kya kar rahe|कैसे हो|कैसी हो|क्या हाल)", q):
                return ChatMessage(
                    role="assistant",
                    content=(
                        f"Bas badhiya, {first_name}! Main ekdum mast hu 😄 Aap batao, kaam kaisa chal raha hai?\n\n"
                        f"Ek {user_role} ke roop mein lambe time tak baithne se thakan ho sakti hai. "
                        f"Aapki body aur posture kaisa feel ho raha hai abhi?"
                    ),
                    suggested_actions=[
                        {"label": "20s EyeCare Karo", "action": "start_eyecare"},
                        {"label": "2m Desk Yoga Karo", "action": "start_deskyoga"},
                        {"label": "1m Mind Reset", "action": "start_mindreset"}
                    ],
                    source="rule_engine"
                )
            if re.search(r"(kamar dard|peeth dard|gardan dard|back pain|कमर दर्द|पीठ दर्द|गर्दन दर्द|व्यायाम)", q):
                return ChatMessage(
                    role="assistant",
                    content=(
                        f"Arey, kamar ya gardan mein dard ho raha hai? Main samajh sakta hu, {first_name}. "
                        f"Kursi par lagataar baithne se hip flexors tight ho jaate hain aur lower back par load badhta hai.\n\n"
                        f"💡 **Simple Tareeka**:\n"
                        f"Chair par seedhe baithiye aur halka sa pelvic stretch aur shoulder rolls kijiye (Desk Yoga - 2 min). "
                        f"Uske baad 5 minute walk karne se kaafi aaram milega.\n\n"
                        f"Dhyan rahe, koi bhi sharp ya dard dene wala movement na karein!"
                    ),
                    suggested_activity_id="deskyoga",
                    suggested_actions=[
                        {"label": "2m Desk Yoga Shuru Karein", "action": "start_deskyoga"},
                        {"label": "5m Walk Break", "action": "start_walkbreak"}
                    ],
                    source="rule_engine"
                )
            if re.search(r"(sar dard|सिर दर्द)", q):
                return ChatMessage(
                    role="assistant",
                    content=(
                        f"Sar dard mein screen se thoda break lena bahut zaroori hai, {first_name}.\n\n"
                        f"💡 **Aaram ke liye**:\n"
                        f"1. Screen se nazar hata kar 20 second door dekhein (**EyeCare**).\n"
                        f"2. Ek glass paani peeyiye (**HydrateMate**).\n"
                        f"3. Kandhon ko dheere-dheere peeche ghumayein. Tez dard ho toh doctor se salah lein."
                    ),
                    suggested_activity_id="eyecare",
                    suggested_actions=[
                        {"label": "20s EyeCare", "action": "start_eyecare"},
                        {"label": "HydrateMate", "action": "start_hydratemate"}
                    ],
                    source="rule_engine"
                )
            return ChatMessage(
                role="assistant",
                content=(
                    f"Koi baat nahi, {first_name}! Aalas ya thakan aana normal hai 😄\n\n"
                    f"Zyada heavy exercise nahi karenge. Bas 1 glass thanda paani peeyiye (HydrateMate) aur 1 minute ka shaant "
                    f"Mind Reset breathing pause lijiye. Dimaag ekdum fresh ho jaayega!"
                ),
                suggested_activity_id="mindreset",
                suggested_actions=[
                    {"label": "1m Mind Reset", "action": "start_mindreset"},
                    {"label": "Paani Peeyo (HydrateMate)", "action": "start_hydratemate"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 4. HEADACHES & SCREEN DISCOMFORT (DO NOT JUMP TO EXERCISE - Rule 6 & 9)
        # ---------------------------------------------------------
        if any(re.search(pat, q) for pat in [
            r"\b(headache|head hurts|head feels heavy|temples pounding|migraine|screen headache|head hurt)\b"
        ]):
            return ChatMessage(
                role="assistant",
                content=(
                    f"That sounds uncomfortable, {first_name}. Long periods of screen use can sometimes contribute to eye strain, "
                    f"ciliary muscle fatigue, and tension headaches from holding your head in a static posture.\n\n"
                    f"💡 **Immediate Safe Steps (before any movement)**:\n"
                    f"• **Take a short screen break**: Turn away from all monitors and soften your gaze.\n"
                    f"• **20-20-20 visual rest**: Look at an object roughly 20 feet away to relax your eye focusing muscles.\n"
                    f"• **Hydrate**: Drink a full glass of cool water, as mild dehydration frequently triggers headaches.\n"
                    f"• **Adjust your display**: Check your screen brightness and reduce glare.\n\n"
                    f"🧘 **Gentle neck & shoulder movement**:\n"
                    f"1. Sit or stand comfortably with shoulders relaxed.\n"
                    f"2. Slowly roll your shoulders backward 8–10 times.\n"
                    f"3. Perform gentle neck movements only within your comfortable range (never force painful neck movement).\n"
                    f"4. Take a short, gentle walk.\n\n"
                    f"⚠️ *If the headache is severe, sudden ('worst headache of your life'), keeps getting worse, or comes with symptoms like weakness, confusion, vision loss, or difficulty speaking, seek medical care promptly rather than exercising.*\n\n"
                    f"How many hours have you been in front of your screen today, {first_name}?"
                ),
                suggested_activity_id="eyecare",
                suggested_actions=[
                    {"label": "20s EyeCare (Optical Rest)", "action": "start_eyecare"},
                    {"label": "Drink Water (HydrateMate)", "action": "start_hydratemate"},
                    {"label": "2m Gentle Desk Yoga", "action": "start_deskyoga"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 5. PERSONALIZED EXERCISE / WORKOUT / STRENGTH / BALANCE (Rule 3, 7, 8, 15, 18, 19)
        # ---------------------------------------------------------
        if any(re.search(pat, q) for pat in [
            r"\b(what exercise should i do|what should i do|what workout)\b",
            r"\b(give me|suggest|recommend)\s+(a|an|some)\s+([a-z0-9_-]+\s+)*(exercise|workout|routine|stretch)\b",
            r"\b(balance exercise|improve balance|strength exercise|strength workout|chair squat|wall push)\b"
        ]):
            wants_balance = bool(re.search(r"\b(balance|stability|fall prevention|healthy aging)\b", q))
            wants_strength = bool(re.search(r"\b(strength|stronger|muscle|push.?up|squat|resistance)\b", q))

            # Safety & Age-Aware + Memory-Aware selection (Rule 3, 19, 26)
            if (effective_age is not None and effective_age >= 50) or reported_limitation or is_beginner:
                if wants_balance:
                    rec_title = "Supported Single-Leg Balance & Heel-to-Toe Walk"
                    rec_steps = (
                        "• Stand next to a sturdy chair or counter with one hand lightly resting for support.\n"
                        "• Shift weight onto one foot and hold for 10 seconds, then switch sides.\n"
                        "• Walk slowly heel-to-toe along a straight line beside a wall for 8–10 steps."
                    )
                    rec_dur = "2–3 minutes"
                elif wants_strength:
                    rec_title = "Chair Squats & Wall Push-Ups (Low-Impact Strength)"
                    rec_steps = (
                        "• **Wall Push-Ups**: Stand arm's-length from a wall, place palms flat at chest height, slowly bend elbows and press back (6–8 slow reps).\n"
                        "• **Chair Squats**: Stand in front of a sturdy chair, lower gently until lightly tapping the seat, then stand smoothly (5–8 reps)."
                    )
                    rec_dur = "3 minutes"
                else:
                    rec_title = "Gentle Supported Joint Mobility & Seated Stretching"
                    rec_steps = (
                        "• Sit comfortably with your back supported.\n"
                        "• Slowly roll shoulders backward 5 times.\n"
                        "• Gently tilt ear toward shoulder only within your pain-free range.\n"
                        "• Take 3 slow, deep diaphragmatic breaths."
                    )
                    rec_dur = "2 minutes"
            elif effective_age is not None and effective_age < 30 and not reported_limitation:
                if wants_strength:
                    rec_title = "Bodyweight Squats, Wall Push-Ups & Desk Mobility"
                    rec_steps = (
                        "• **Bodyweight Squats**: 10–12 controlled squats keeping chest lifted and knees tracking over toes.\n"
                        "• **Wall or Desk Push-Ups**: 8–10 smooth repetitions.\n"
                        "• Finish with 30 seconds of shoulder rolls and wrist extensions."
                    )
                    rec_dur = "3 minutes"
                else:
                    rec_title = "Desk Yoga & Active Spinal Elongation"
                    rec_steps = (
                        "• Sit tall with feet flat.\n"
                        "• Roll shoulders backward 8–10 times.\n"
                        "• Interlace fingers overhead, breathe in, and gently lengthen your spine.\n"
                        "• Extend arms forward and gently flex fingers up and down for 20 seconds."
                    )
                    rec_dur = "2 minutes"
            else:
                rec_title = "Ergonomic Posture Reset & Controlled Mobility"
                rec_steps = (
                    "• Sit comfortably against your backrest.\n"
                    "• Gently draw chin back (cervical retraction) without tilting head.\n"
                    "• Slowly roll shoulders in smooth backward circles (6–8 reps).\n"
                    "• Squeeze shoulder blades gently for 5 seconds to open your chest."
                )
                rec_dur = "2 minutes"

            memory_notes = []
            if is_beginner:
                memory_notes.append("keeping it beginner-friendly")
            if reported_limitation:
                memory_notes.append(f"respecting your reported {reported_limitation}")
            mem_clause = f" ({', '.join(memory_notes)})" if memory_notes else ""

            missing_age_q = (
                " Also, could you share your general activity level or any joint limitations so I can tailor future suggestions even better?"
                if effective_age is None else ""
            )

            return ChatMessage(
                role="assistant",
                content=(
                    f"Since you're working as a {user_role}{age_badge}, let's keep this safe, simple, and tailored to you{mem_clause}.\n\n"
                    f"1. **Understanding your day**: Continuous desk work places static load on your joints, posture, and circulation.\n\n"
                    f"2. **Recommendation**: **{rec_title}**\n\n"
                    f"3. **How to do it**:\n{rec_steps}\n\n"
                    f"4. **Duration / Reps**: {rec_dur}\n\n"
                    f"5. **Safety (Pain Rule)**: Move only within your comfortable range. If any movement causes sharp or worsening pain, stop immediately.\n\n"
                    f"How does that feel, {first_name}? Would you prefer a gentle 5-minute walk instead?{missing_age_q}"
                ),
                suggested_activity_id="deskyoga",
                suggested_actions=[
                    {"label": f"Start {rec_dur} Desk Yoga", "action": "start_deskyoga"},
                    {"label": "5m Walk Break Instead", "action": "start_walkbreak"}
                ],
                source="rule_engine"
            )

        # ---------------------------------------------------------
        # 5B. SLEEP / NUTRITION / LIFESTYLE GOALS (Rule 4, 11, 18)
        # ---------------------------------------------------------
        if re.search(r"\b(sleep|insomnia|can't sleep|cannot sleep|better sleep|bedtime|trouble sleeping)\b", q):
            return ChatMessage(
                role="assistant",
                content=(
                    f"Getting restorative sleep makes such a big difference to how your body and mind feel, {first_name}. "
                    f"Bright late-night screens and lingering workday tension can sometimes make it harder for your nervous system to wind down.\n\n"
                    f"💡 **Gentle Evening Wind-Down Tips**:\n"
                    f"• Dim bright monitors 30–60 minutes before bed and switch to warm lighting.\n"
                    f"• Try slow, calm breathing (**Mind Reset - 1m**) with longer exhales to signal your nervous system it's safe to rest.\n"
                    f"• Avoid intense workouts right before bed; gentle stretching feels better.\n\n"
                    f"*If sleep difficulties persist for weeks or cause severe daytime fatigue, consider speaking with a healthcare professional.*\n\n"
                    f"Would you like to try a calm 1-minute breathing pause right now?"
                ),
                suggested_activity_id="mindreset",
                suggested_actions=[
                    {"label": "1m Mind Reset (Calm Breathing)", "action": "start_mindreset"}
                ],
                source="rule_engine"
            )

        if re.search(r"\b(nutrition|diet|what should i eat|healthy food|healthy snack|weight loss|weight management)\b", q):
            return ChatMessage(
                role="assistant",
                content=(
                    f"That's a great wellness habit to think about, {first_name}! While I'm not a replacement for a registered dietitian or doctor, "
                    f"I can share simple everyday wellness principles for steady desk energy.\n\n"
                    f"💡 **General Desk Nutrition & Energy Tips**:\n"
                    f"• **Hydrate first**: Mild dehydration often masquerades as hunger or afternoon fatigue (**HydrateMate**).\n"
                    f"• **Balanced fuel**: Pair fiber-rich foods (fruit, veggies, whole grains) with protein or healthy fats (nuts, yogurt, lentils) to avoid energy crashes.\n"
                    f"• **Consistent movement**: Combining balanced meals with brief **Walk Breaks** supports sustainable weight and energy management.\n\n"
                    f"What specific wellness goal are you focusing on right now—steady workday energy, posture, or general fitness?"
                ),
                suggested_activity_id="hydratemate",
                suggested_actions=[
                    {"label": "Drink Water (HydrateMate)", "action": "start_hydratemate"},
                    {"label": "5m WalkBreak", "action": "start_walkbreak"}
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
                    f"I'm designed specifically to look after your physical and mental health while you work as a **{user_role}**{age_badge}. "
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
                    f"I see you're logged in as a **{user_role}**{age_badge}. How are you doing today? "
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
        # STRICT WELLNESS GUARDRAIL (Redirect Technical Non-Wellness)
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
                    f"💡 **Age-Suitable Remedy for You{age_badge}**:\n"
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
                    f"💡 **Age-Suitable Remedy for You{age_badge}**:\n"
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
                    f"💡 **Age-Suitable Remedy for You{age_badge}**:\n"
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
                    f"💡 **Age-Suitable Remedy for You{age_badge}**:\n"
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
                    f"💡 **Age-Suitable Remedy for You{age_badge}**:\n"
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
                    f"💡 **Age-Suitable Remedy for You{age_badge}**:\n"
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
                f"I hear you, {first_name}. As a **{user_role}**{age_badge}, long stretches of computer work can silently strain your body and mind in different ways.\n\n"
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
