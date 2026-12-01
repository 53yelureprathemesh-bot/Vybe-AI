import { ChatMessage, UserProfile } from '../types';

interface ConversationAnalysis {
  symptoms: string[];
  cognitiveState: string[];
  timeLimitSeconds: number | null;
  declinedActivities: string[];
  intent: string;
}

export function analyzeConversation(
  message: string,
  history: ChatMessage[] = []
): ConversationAnalysis {
  const q = message.toLowerCase();

  // Combine current message with previous user messages to catch multi-turn context
  const pastUserMsgs = history
    .filter((m) => m.role === 'user')
    .slice(-3)
    .map((m) => m.content.toLowerCase())
    .join(' ');
  const fullContext = `${pastUserMsgs} ${q}`;

  const symptoms: string[] = [];
  const cognitiveState: string[] = [];
  const declinedActivities: string[] = [];
  let timeLimitSeconds: number | null = null;
  let intent = 'general_advice';

  // 1. Time constraints
  if (/(\b30\s*s(ec)?|half\s*a?\s*minute|quick\s*second)/.test(q)) {
    timeLimitSeconds = 30;
  } else if (/(\b1\s*m(in)?|one\s*minute|sixty\s*second)/.test(q)) {
    timeLimitSeconds = 60;
  } else if (/(\b2\s*m(in)?|two\s*minute|couple\s*minutes|meeting\s*(in|soon))/.test(q)) {
    timeLimitSeconds = 120;
  } else if (/(\b5\s*m(in)?|five\s*minute)/.test(q)) {
    timeLimitSeconds = 300;
  } else if (/(\b10|15)\s*m(in)?|lunch|long\s*break/.test(q)) {
    timeLimitSeconds = 600;
  }

  // 2. Physical Symptoms
  if (/(eye|eyes|screen|blur|vision|staring|monitor|glare|headache|temple|forehead|optical)/.test(fullContext)) {
    symptoms.push('eye_strain');
  }
  if (/(neck|shoulder|trap|slouch|hunch|posture|upper back|spine|stiff)/.test(fullContext)) {
    symptoms.push('neck_shoulder_tension');
  }
  if (/(wrist|hand|finger|carpal|typing|mouse|keyboard|rsi|forearm)/.test(fullContext)) {
    symptoms.push('wrist_repetitive_strain');
  }
  if (/(lower back|backache|hip|legs|sitting all day|seated too long)/.test(fullContext)) {
    symptoms.push('lower_body_fatigue');
  }
  if (/(thirsty|water|dehydrat|dry mouth|drink)/.test(fullContext)) {
    symptoms.push('dehydration');
  }

  // 3. Cognitive / Emotional State
  if (/(stress|anxious|anxiety|panic|overwhelm|pressure|deadline|bug|stuck|frustrat|burnout|angry)/.test(fullContext)) {
    cognitiveState.push('high_stress');
  }
  if (/(tired|sleepy|exhaust|low energy|drowsy|slump|fatigue|yawn|coffee|brain fog|can't focus|unfocused)/.test(fullContext)) {
    cognitiveState.push('mental_fatigue');
  }

  // 4. Activity Rejections / Declines
  if (/(don't want to walk|dont want to walk|no walking|can't leave|cannot leave|hate walking)/.test(q)) {
    declinedActivities.push('walkbreak');
  }
  if (/(no yoga|not yoga|don't want to stretch|hate stretching|can't stretch)/.test(q)) {
    declinedActivities.push('deskyoga');
  }
  if (/(no breathing|not breathing|don't like meditation)/.test(q)) {
    declinedActivities.push('mindreset');
  }

  // 5. High-level intent classification
  if (/(what did i do|completed today|history|my activities|my progress|screen time today|my stats)/.test(q)) {
    intent = 'query_history';
  } else if (/(plan|schedule|break planner|routine|agenda|organize my day)/.test(q)) {
    intent = 'plan_workday';
  } else if (/^(hi|hello|hey|good morning|good afternoon|good evening|who are you|how are you|help|what can you do)/.test(q.trim())) {
    intent = 'greeting';
  } else if (/(another option|different option|something else|what else)/.test(q)) {
    intent = 'request_alternative';
  } else if (symptoms.length > 0 || cognitiveState.length > 0) {
    intent = 'symptom_relief';
  }

  return {
    symptoms,
    cognitiveState,
    timeLimitSeconds,
    declinedActivities,
    intent
  };
}

export function generateChatResponse(
  userMsg: string,
  history: ChatMessage[] = [],
  profile?: UserProfile | null
): ChatMessage {
  const analysis = analyzeConversation(userMsg, history);
  const rawAge = profile?.age ?? null;
  const userName = profile?.name ? profile.name.split(' ')[0] : 'there';
  const userRole = profile?.role || 'Software Engineer';
  const q = userMsg.toLowerCase().trim();

  // Conversation memory across recent user messages (Rule 19)
  const pastUserText = history
    .filter((m) => m.role === 'user')
    .slice(-6)
    .map((m) => m.content.toLowerCase())
    .join(' ');
  const fullCtx = `${pastUserText} ${q}`.trim();

  const isBeginner = /\b(beginner|new to exercise|haven't exercised|never worked out|out of shape|sedentary|start slow)\b/i.test(
    fullCtx
  );
  let reportedLimitation: string | null = null;
  if (/\b(knee pain|bad knee|knee injury|sore knee)\b/i.test(fullCtx)) reportedLimitation = 'knee discomfort';
  else if (/\b(back injury|slipped disc|sciatica|herniated)\b/i.test(fullCtx)) reportedLimitation = 'lower back sensitivity';
  else if (/\b(shoulder injury|frozen shoulder|rotator cuff)\b/i.test(fullCtx)) reportedLimitation = 'shoulder limitation';
  else if (/\b(pregnant|pregnancy|expecting)\b/i.test(fullCtx)) reportedLimitation = 'pregnancy';
  else if (/\b(balance issue|unsteady|vertigo|dizzy lately)\b/i.test(fullCtx)) reportedLimitation = 'balance sensitivity';

  let effectiveAge: number | null = rawAge && rawAge > 0 ? rawAge : null;
  const ageMatch = fullCtx.match(/\b(?:i am|i'm|age is|aged)\s*(\d{2})\b/i);
  if (ageMatch) {
    const stated = parseInt(ageMatch[1], 10);
    if (stated >= 13 && stated <= 105) effectiveAge = stated;
  }
  const ageBadge = effectiveAge ? ` (age ${effectiveAge})` : '';

  // Age-adapted guidance snippets (never invent unknown age)
  let ageTone = '';
  let stiffnessTip = '';
  let movementTone = '';
  if (effectiveAge !== null && effectiveAge < 30) {
    ageTone = `At ${effectiveAge}, taking active mobility pauses now protects your spinal discs and prevents chronic repetitive strain as your career grows.`;
    stiffnessTip = 'Dynamic shoulder rolls and wrist extensions work quickly to reset your posture.';
    movementTone = 'an active, energizing movement break';
  } else if (effectiveAge !== null && effectiveAge < 50) {
    ageTone = `At ${effectiveAge}, balanced ergonomic decompression for your cervical and lumbar spine is essential to relieve cumulative tension from long ${userRole} sessions.`;
    stiffnessTip = 'Gentle cervical alignment and scapular retractions relieve that built-up knotting.';
    movementTone = 'a steady, restorative postural release';
  } else if (effectiveAge !== null) {
    ageTone = `At ${effectiveAge}, gentle, joint-friendly range of motion without sudden twisting provides safe, soothing relief for your joints, balance, and circulation.`;
    stiffnessTip = 'Slow, supported seated movements gently lubricate joint cartilage without strain.';
    movementTone = 'a gentle, low-impact seated stretch';
  } else {
    ageTone = `Keeping movements controlled, gentle, and pain-free helps protect your joints and eases cumulative tension during ${userRole} work.`;
    stiffnessTip = 'Gentle shoulder rolls and slow neck alignment release stiffness safely.';
    movementTone = 'a gentle, comfortable movement break';
  }

  // ---------------------------------------------------------
  // 0. RED-FLAG SYMPTOM & MEDICAL SAFETY CHECK (Rule 12 & 13)
  // ---------------------------------------------------------
  const hasRedFlag = /\b(chest pain|chest pressure|heart attack|crushing chest|tightness in chest|can't breathe|cannot breathe|severe shortness of breath|shortness of breath|gasping for air|struggling to breathe|passed out|fainted|fainting|blacked out|loss of consciousness|unconscious|worst headache of my life|thunderclap headache|sudden explosive headache|severe headache|sudden headache|sudden numbness|new weakness|numbness on one side|facial droop|slurred speech|can't speak|difficulty speaking|confusion|confused|sudden vision loss|sudden blindness|lost my vision|severe dizziness|severe injury|broken bone|fracture|uncontrolled bleeding)\b/i.test(
    q
  );
  if (hasRedFlag) {
    return {
      role: 'assistant',
      content: `⚠️ **Urgent Safety Alert for ${userName}**:

That combination of symptoms can be serious and requires prompt professional medical evaluation. Please stop all physical activity immediately and sit or recline safely in a comfortable position.

If you are experiencing chest pain, severe shortness of breath, sudden numbness or weakness, confusion, difficulty speaking, fainting, uncontrolled bleeding, or sudden vision loss, please seek urgent emergency medical care or contact your local emergency services (911 / 112 / 108) immediately, or ask someone nearby to assist you right now.

Do not attempt any exercise, workout, or stretching right now.`,
      suggested_actions: [
        { label: 'Seek Urgent Medical Attention', action: 'navigate_journey' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 1. PAIN RULE & INJURY SAFETY (Rule 10)
  // ---------------------------------------------------------
  if (
    /\b(sharp pain|hurts when i|causes pain|pain during exercise|pain when stretching|worsening pain|push through the pain|should i push through|hurting a lot|knee hurts when|shoulder hurts when|back is shooting pain)\b/i.test(
      q
    )
  ) {
    return {
      role: 'assistant',
      content: `Please pause right there, ${userName}. **The Pain Rule**: If any movement or stretch causes sharp, shooting, or worsening pain, you should STOP or modify it immediately.

Never attempt to 'push through' sharp joint or nerve pain. While mild muscular effort or gentle warmth is normal, sharp or escalating pain is your body's protective warning signal.

💡 **Safe Next Step**:
1. Stop the aggravating movement immediately.
2. Rest in a neutral, supported position.
3. If pain is severe, accompanied by swelling, or persists, please consult a doctor or physiotherapist.

Would you prefer a zero-movement **Mind Reset (1m)** breathing pause or resting with **HydrateMate**?`,
      suggested_activity_id: 'mindreset',
      suggested_actions: [
        { label: '1m Mind Reset (Zero Movement)', action: 'start_mindreset' },
        { label: 'Drink Water (HydrateMate)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // Pregnancy safety check (Rule 11 & 20)
  if (/\b(pregnant|pregnancy|expecting a baby)\b/i.test(q)) {
    return {
      role: 'assistant',
      content: `Congratulations, ${userName}! 🌿 Because pregnancy changes joint laxity, balance, and cardiovascular load, it's always safest to check with your doctor or obstetrician before starting new exercise routines.

Right now at your desk, gentle hydration (**HydrateMate**) and relaxed breathing (**Mind Reset - 1m**) are safe, calming ways to rest. If cleared by your doctor, comfortable walking at your own pace can also feel refreshing.`,
      suggested_activity_id: 'mindreset',
      suggested_actions: [
        { label: '1m Mind Reset (Calm Breathing)', action: 'start_mindreset' },
        { label: 'Drink Water (HydrateMate)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 2. CASUAL CONVERSATION & SLANG (Rule 16)
  // ---------------------------------------------------------
  if (/\b(hey bro|sup bro|what('s| is) up bro|yo bro|hey dude|what are you doing)\b/i.test(q)) {
    return {
      role: 'assistant',
      content: `I'm right here 😄 Ready to help! What's going on, ${userName}?`,
      suggested_actions: [
        { label: 'Just saying hi!', action: 'start_eyecare' },
        { label: 'Feeling stiff (2m Desk Yoga)', action: 'start_deskyoga' },
        { label: 'Need a break (1m Mind Reset)', action: 'start_mindreset' }
      ],
      source: 'rule_engine'
    };
  }

  if (/\b(feeling lazy|feel lazy|too lazy|don't feel like working out|no energy today|lazy today)\b/i.test(q)) {
    return {
      role: 'assistant',
      content: `Happens to everyone 😄 Let's definitely not make it a huge or tiring workout! On low-energy days, even a super-easy 1-minute breathing pause or looking out the window for 20 seconds resets your focus without breaking any sweat.

Want an easy 1-minute Mind Reset or a quick 20-second eye rest?`,
      suggested_activity_id: 'mindreset',
      suggested_actions: [
        { label: 'Easy 1m Mind Reset', action: 'start_mindreset' },
        { label: '20s Zero-Effort EyeCare', action: 'start_eyecare' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 3. MARATHI, HINDI (DEVANAGARI) & HINGLISH SUPPORT (Rule 25)
  // ---------------------------------------------------------
  if (
    /\b(kasa ahes|kashi ahes|kay challay|kay kartoy|kay karte|kasa ahat|mala path dukhte|kamar dukhte|man dukhte|doke dukhtay|khup thaklo|khup thakle|kay vyayam karu|vyayam sanga)\b/i.test(q) ||
    /(कसा आहेस|कशी आहेस|काय चाललंय|पाठीत दुख|कंबर दुख|मान दुख|डोके दुख|थकलो|थकले|व्यायाम)/.test(q)
  ) {
    if (/(kasa ahes|kashi ahes|kay challay|kay kartoy|kasa ahat|कसा आहेस|कशी आहेस|काय चाललंय)/i.test(q)) {
      return {
        role: 'assistant',
        content: `मी एकदम मस्त आहे, ${userName}! 😄 तुम्ही कसे आहात? काम कसं चाललंय?

एक ${userRole} म्हणून सतत स्क्रीनसमोर बसल्याने मान, कंबर किंवा डोळ्यांवर ताण येऊ शकतो. तुमची तब्येत आणि एनर्जी आत्ता कशी आहे?`,
        suggested_actions: [
          { label: '20s EyeCare करा', action: 'start_eyecare' },
          { label: '2m Desk Yoga करा', action: 'start_deskyoga' },
          { label: '1m Mind Reset', action: 'start_mindreset' }
        ],
        source: 'rule_engine'
      };
    }
    if (/(doke dukhtay|डोके दुख|डोळे)/i.test(q)) {
      return {
        role: 'assistant',
        content: `अरेरे, डोके किंवा डोळे दुखत आहेत का, ${userName}? सतत स्क्रीनकडे पाहिल्यामुळे डोळ्यांवर ताण (eye strain) आणि मानेत तणाव येऊ शकतो.

💡 **तात्काळ उपाय**:
1. थोडा वेळ स्क्रीनपासून नजर बाजूला घ्या आणि २० फूट लांब पहा (**EyeCare - 20s**).
2. एक ग्लास स्वच्छ पाणी प्या (**HydrateMate**).
3. खांदे हळुवार मागे फिरवा. तीव्र त्रास असल्यास डॉक्टरांचा सल्ला घ्या.`,
        suggested_activity_id: 'eyecare',
        suggested_actions: [
          { label: '20s EyeCare सुरू करा', action: 'start_eyecare' },
          { label: 'पाणी प्या (HydrateMate)', action: 'start_hydratemate' }
        ],
        source: 'rule_engine'
      };
    }
    if (/(path dukhte|kamar dukhte|man dukhte|पाठीत दुख|कंबर दुख|मान दुख|vyayam|व्यायाम)/i.test(q)) {
      return {
        role: 'assistant',
        content: `समजलं ${userName}! सतत खुर्चीत बसून काम केल्याने पाठ, कंबर आणि मानेचे स्नायू आखडतात.

💡 **तुमच्यासाठी सोपा आणि सुरक्षित व्यायाम (2 मिनिटे)**:
• खुर्चीवर ताठ बसा आणि खांदे हळुवार ५ वेळा मागे फिरवा.
• हात डोक्यावर नेऊन पाठीचा कणा हलकासा ताणून घ्या (**Desk Yoga - 2m**).
• कोणतीही तीक्ष्ण वेदना झाल्यास लगेच थांबा.`,
        suggested_activity_id: 'deskyoga',
        suggested_actions: [
          { label: '2m Desk Yoga सुरू करा', action: 'start_deskyoga' },
          { label: '5m Walk Break घ्या', action: 'start_walkbreak' }
        ],
        source: 'rule_engine'
      };
    }
    return {
      role: 'assistant',
      content: `हरकत नाही ${userName}! थकवा जाणवल्यास जास्त जड व्यायाम करण्याची गरज नाही 😄

एक ग्लास पाणी प्या आणि १ मिनिट शांत श्वसन (**Mind Reset**) करा — लगेच फ्रेश वाटेल!`,
      suggested_activity_id: 'mindreset',
      suggested_actions: [
        { label: '1m Mind Reset सुरू करा', action: 'start_mindreset' },
        { label: 'पाणी प्या (HydrateMate)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  if (
    /\b(kaisa hai|kaise ho|kya chal raha|kya kar rahe|kya haal hai|kaisa chal raha|bohot thak gaya|thak gaya hu|thakan ho rahi|neend aa rahi|kamar dard|peeth dard|gardan dard|sar dard|aankhein dukh|man nahi kar raha|aaj aalas aa raha|kuch easy batao)\b/i.test(q) ||
    /(कैसे हो|कैसी हो|क्या हाल|कमर दर्द|पीठ दर्द|सिर दर्द|गर्दन दर्द|बहुत थक|व्यायाम बता)/.test(q)
  ) {
    if (/(kaisa hai|kaise ho|kya chal raha|kya haal|kya kar rahe|कैसे हो|कैसी हो|क्या हाल)/i.test(q)) {
      return {
        role: 'assistant',
        content: `Bas badhiya, ${userName}! Main ekdum mast hu 😄 Aap batao, kaam kaisa chal raha hai?

Ek ${userRole} ke roop mein lambe time tak baithne se thakan ho sakti hai. Aapki body aur posture kaisa feel ho raha hai abhi?`,
        suggested_actions: [
          { label: '20s EyeCare Karo', action: 'start_eyecare' },
          { label: '2m Desk Yoga Karo', action: 'start_deskyoga' },
          { label: '1m Mind Reset', action: 'start_mindreset' }
        ],
        source: 'rule_engine'
      };
    }
    if (/(kamar dard|peeth dard|gardan dard|back pain|कमर दर्द|पीठ दर्द|गर्दन दर्द|व्यायाम)/i.test(q)) {
      return {
        role: 'assistant',
        content: `Arey, kamar ya gardan mein dard ho raha hai? Main samajh sakta hu, ${userName}. Kursi par lagataar baithne se hip flexors tight ho jaate hain aur lower back par load badhta hai.

💡 **Simple Tareeka**:
Chair par seedhe baithiye aur halka sa pelvic stretch aur shoulder rolls kijiye (Desk Yoga - 2 min). Uske baad 5 minute walk karne se kaafi aaram milega.

Dhyan rahe, koi bhi sharp ya dard dene wala movement na karein!`,
        suggested_activity_id: 'deskyoga',
        suggested_actions: [
          { label: '2m Desk Yoga Shuru Karein', action: 'start_deskyoga' },
          { label: '5m Walk Break', action: 'start_walkbreak' }
        ],
        source: 'rule_engine'
      };
    }
    if (/(sar dard|सिर दर्द)/i.test(q)) {
      return {
        role: 'assistant',
        content: `Sar dard mein screen se thoda break lena bahut zaroori hai, ${userName}.

💡 **Aaram ke liye**:
1. Screen se nazar hata kar 20 second door dekhein (**EyeCare**).
2. Ek glass paani peeyiye (**HydrateMate**).
3. Kandhon ko dheere-dheere peeche ghumayein. Tez dard ho toh doctor se salah lein.`,
        suggested_activity_id: 'eyecare',
        suggested_actions: [
          { label: '20s EyeCare', action: 'start_eyecare' },
          { label: 'HydrateMate', action: 'start_hydratemate' }
        ],
        source: 'rule_engine'
      };
    }
    return {
      role: 'assistant',
      content: `Koi baat nahi, ${userName}! Aalas ya thakan aana normal hai 😄

Zyada heavy exercise nahi karenge. Bas 1 glass thanda paani peeyiye (HydrateMate) aur 1 minute ka shaant Mind Reset breathing pause lijiye. Dimaag ekdum fresh ho jaayega!`,
      suggested_activity_id: 'mindreset',
      suggested_actions: [
        { label: '1m Mind Reset', action: 'start_mindreset' },
        { label: 'Paani Peeyo (HydrateMate)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 4. HEADACHES & SCREEN DISCOMFORT (DO NOT JUMP TO EXERCISE - Rule 6 & 9)
  // ---------------------------------------------------------
  if (
    /\b(headache|head hurts|head feels heavy|temples pounding|migraine|screen headache|head hurt)\b/i.test(
      q
    )
  ) {
    return {
      role: 'assistant',
      content: `That sounds uncomfortable, ${userName}. Long periods of screen use can sometimes contribute to eye strain, ciliary muscle fatigue, and tension headaches from holding your head in a static posture.

💡 **Immediate Safe Steps (before any movement)**:
• **Take a short screen break**: Turn away from all monitors and soften your gaze.
• **20-20-20 visual rest**: Look at an object roughly 20 feet away to relax your eye focusing muscles.
• **Hydrate**: Drink a full glass of cool water, as mild dehydration frequently triggers headaches.
• **Adjust your display**: Check your screen brightness and reduce glare.

🧘 **Gentle neck & shoulder movement**:
1. Sit or stand comfortably with shoulders relaxed.
2. Slowly roll your shoulders backward 8–10 times.
3. Perform gentle neck movements only within your comfortable range (never force painful neck movement).
4. Take a short, gentle walk.

⚠️ *If the headache is severe, sudden ('worst headache of your life'), keeps getting worse, or comes with symptoms like weakness, confusion, vision loss, or difficulty speaking, seek medical care promptly rather than exercising.*

How many hours have you been in front of your screen today, ${userName}?`,
      suggested_activity_id: 'eyecare',
      suggested_actions: [
        { label: '20s EyeCare (Optical Rest)', action: 'start_eyecare' },
        { label: 'Drink Water (HydrateMate)', action: 'start_hydratemate' },
        { label: '2m Gentle Desk Yoga', action: 'start_deskyoga' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 5. PERSONALIZED EXERCISE / WORKOUT / STRENGTH / BALANCE (Rule 3, 7, 8, 15, 18, 19)
  // ---------------------------------------------------------
  if (
    /\b(what exercise should i do|what should i do|what workout|balance exercise|improve balance|strength exercise|strength workout|chair squat|wall push)\b/i.test(
      q
    ) ||
    /\b(give me|suggest|recommend)\s+(a|an|some)\s+([a-z0-9_-]+\s+)*(exercise|workout|routine|stretch)\b/i.test(
      q
    )
  ) {
    const wantsBalance = /\b(balance|stability|fall prevention|healthy aging)\b/i.test(q);
    const wantsStrength = /\b(strength|stronger|muscle|push.?up|squat|resistance)\b/i.test(q);

    let recTitle = 'Ergonomic Posture Reset & Controlled Mobility';
    let recSteps =
      '• Sit comfortably against your backrest.\n• Gently draw chin back (cervical retraction) without tilting head.\n• Slowly roll shoulders in smooth backward circles (6–8 reps).\n• Squeeze shoulder blades gently for 5 seconds to open your chest.';
    let recDur = '2 minutes';

    if ((effectiveAge !== null && effectiveAge >= 50) || reportedLimitation || isBeginner) {
      if (wantsBalance) {
        recTitle = 'Supported Single-Leg Balance & Heel-to-Toe Walk';
        recSteps =
          '• Stand next to a sturdy chair or counter with one hand lightly resting for support.\n• Shift weight onto one foot and hold for 10 seconds, then switch sides.\n• Walk slowly heel-to-toe along a straight line beside a wall for 8–10 steps.';
        recDur = '2–3 minutes';
      } else if (wantsStrength) {
        recTitle = 'Chair Squats & Wall Push-Ups (Low-Impact Strength)';
        recSteps =
          "• **Wall Push-Ups**: Stand arm's-length from a wall, place palms flat at chest height, slowly bend elbows and press back (6–8 slow reps).\n• **Chair Squats**: Stand in front of a sturdy chair, lower gently until lightly tapping the seat, then stand smoothly (5–8 reps).";
        recDur = '3 minutes';
      } else {
        recTitle = 'Gentle Supported Joint Mobility & Seated Stretching';
        recSteps =
          '• Sit comfortably with back fully supported.\n• Slowly roll shoulders backward 5 times.\n• Gently tilt ear toward shoulder only within your pain-free range.\n• Take 3 slow, deep diaphragmatic breaths.';
        recDur = '2 minutes';
      }
    } else if (effectiveAge !== null && effectiveAge < 30 && !reportedLimitation) {
      if (wantsStrength) {
        recTitle = 'Bodyweight Squats, Wall Push-Ups & Desk Mobility';
        recSteps =
          '• **Bodyweight Squats**: 10–12 controlled squats keeping chest lifted and knees tracking over toes.\n• **Wall or Desk Push-Ups**: 8–10 smooth repetitions.\n• Finish with 30 seconds of shoulder rolls and wrist extensions.';
        recDur = '3 minutes';
      } else {
        recTitle = 'Desk Yoga & Active Spinal Elongation';
        recSteps =
          '• Sit tall with feet flat.\n• Roll shoulders backward 8–10 times.\n• Interlace fingers overhead, breathe in, and gently lengthen your spine.\n• Extend arms forward and gently flex fingers up and down for 20 seconds.';
        recDur = '2 minutes';
      }
    }

    const memNotes: string[] = [];
    if (isBeginner) memNotes.push('keeping it beginner-friendly');
    if (reportedLimitation) memNotes.push(`respecting your reported ${reportedLimitation}`);
    const memClause = memNotes.length ? ` (${memNotes.join(', ')})` : '';
    const missingAgeQ =
      effectiveAge === null
        ? ' Also, could you share your general activity level or any joint limitations so I can tailor future suggestions even better?'
        : '';

    return {
      role: 'assistant',
      content: `Since you're working as a ${userRole}${ageBadge}, let's keep this safe, simple, and tailored to you${memClause}.

1. **Understanding your day**: Continuous desk work places static load on your joints, posture, and circulation.

2. **Recommendation**: **${recTitle}**

3. **How to do it**:
${recSteps}

4. **Duration / Reps**: ${recDur}

5. **Safety (Pain Rule)**: Move only within your comfortable range. If any movement causes sharp or worsening pain, stop immediately.

How does that feel, ${userName}? Would you prefer a gentle 5-minute walk instead?${missingAgeQ}`,
      suggested_activity_id: 'deskyoga',
      suggested_actions: [
        { label: `Start ${recDur} Desk Yoga`, action: 'start_deskyoga' },
        { label: '5m Walk Break Instead', action: 'start_walkbreak' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 5B. SLEEP / NUTRITION / LIFESTYLE GOALS (Rule 4, 11, 18)
  // ---------------------------------------------------------
  if (/\b(sleep|insomnia|can't sleep|cannot sleep|better sleep|bedtime|trouble sleeping)\b/i.test(q)) {
    return {
      role: 'assistant',
      content: `Getting restorative sleep makes such a big difference to how your body and mind feel, ${userName}. Bright late-night screens and lingering workday tension can sometimes make it harder for your nervous system to wind down.

💡 **Gentle Evening Wind-Down Tips**:
• Dim bright monitors 30–60 minutes before bed and switch to warm lighting.
• Try slow, calm breathing (**Mind Reset - 1m**) with longer exhales to signal your nervous system it's safe to rest.
• Avoid intense workouts right before bed; gentle stretching feels better.

*If sleep difficulties persist for weeks or cause severe daytime fatigue, consider speaking with a healthcare professional.*

Would you like to try a calm 1-minute breathing pause right now?`,
      suggested_activity_id: 'mindreset',
      suggested_actions: [
        { label: '1m Mind Reset (Calm Breathing)', action: 'start_mindreset' }
      ],
      source: 'rule_engine'
    };
  }

  if (/\b(nutrition|diet|what should i eat|healthy food|healthy snack|weight loss|weight management)\b/i.test(q)) {
    return {
      role: 'assistant',
      content: `That's a great wellness habit to think about, ${userName}! While I'm not a replacement for a registered dietitian or doctor, I can share simple everyday wellness principles for steady desk energy.

💡 **General Desk Nutrition & Energy Tips**:
• **Hydrate first**: Mild dehydration often masquerades as hunger or afternoon fatigue (**HydrateMate**).
• **Balanced fuel**: Pair fiber-rich foods (fruit, veggies, whole grains) with protein or healthy fats (nuts, yogurt, lentils) to avoid energy crashes.
• **Consistent movement**: Combining balanced meals with brief **Walk Breaks** supports sustainable weight and energy management.

What specific wellness goal are you focusing on right now—steady workday energy, posture, or general fitness?`,
      suggested_activity_id: 'hydratemate',
      suggested_actions: [
        { label: 'Drink Water (HydrateMate)', action: 'start_hydratemate' },
        { label: '5m WalkBreak', action: 'start_walkbreak' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 2. QUERY TODAY'S STATS & ACTIVITY HISTORY
  // ---------------------------------------------------------
  if (analysis.intent === 'query_history') {
    let completedCount = 0;
    let totalMinutes = 0;
    try {
      const savedHist = localStorage.getItem(`vybe_hist_${profile?.user_id || 'default_user'}`);
      if (savedHist) {
        const records = JSON.parse(savedHist);
        const todayStr = new Date().toISOString().slice(0, 10);
        const todayRecords = records.filter((r: any) => r.completed_at?.startsWith(todayStr));
        completedCount = todayRecords.length;
        const totalSec = todayRecords.reduce((acc: number, r: any) => acc + (r.duration_seconds || 0), 0);
        totalMinutes = Math.round(totalSec / 60);
      }
    } catch {}

    if (completedCount === 0) {
      return {
        role: 'assistant',
        content: `You haven't logged any completed wellness sessions yet today, ${userName}.

As a ${userRole}, starting with just a single 20-second EyeCare pause or a 1-minute MindReset will boost your cognitive endurance and protect your focus for the rest of your workday!`,
        suggested_activity_id: 'eyecare',
        suggested_actions: [
          { label: 'Start 20s EyeCare', action: 'start_eyecare' },
          { label: 'Start 1m MindReset', action: 'start_mindreset' }
        ],
        source: 'rule_engine'
      };
    }

    return {
      role: 'assistant',
      content: `📊 Great dedication to your wellness today, ${userName}!

You've completed **${completedCount} wellness sessions** totaling approximately **${totalMinutes} minutes** of proactive rest. Taking these deliberate micro-breaks protects your neural stamina and prevents end-of-day burnout.

${ageTone}`,
      suggested_actions: [
        { label: 'View Journey Analytics', action: 'navigate_journey' },
        { label: 'Take Next Break', action: 'start_deskyoga' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 3. WORKDAY PLANNER INQUIRY
  // ---------------------------------------------------------
  if (analysis.intent === 'plan_workday') {
    return {
      role: 'assistant',
      content: `I recommend a rhythmic 50/10 workflow, ${userName}:

• **50 Minutes Deep Focus**: Uninterrupted engineering and problem solving.
• **5 Minutes Micro-Reset**: Alternating between optical recovery (20-20-20), biomechanical posture stretches, and hydration.
• **Protected Quiet Lunch**: All alerts are automatically silenced during your lunch block.

Would you like to open the interactive Smart Break Planner to customize your workday schedule?`,
      suggested_actions: [
        { label: 'Open Break Planner', action: 'navigate_planner' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 4. USER DECLINED AN ACTIVITY / WANTS ALTERNATIVE
  // ---------------------------------------------------------
  if (analysis.intent === 'request_alternative' || analysis.declinedActivities.length > 0) {
    if (analysis.declinedActivities.includes('walkbreak') || /walk/.test(q)) {
      return {
        role: 'assistant',
        content: `Understood, ${userName}! You don't need to leave your workstation.

A seated rhythm reset works wonders without disrupting your current setup. I recommend either **Desk Yoga (2m)** for gentle seated posture release, or **Mind Reset (1m)** for clear breathing.`,
        suggested_activity_id: 'deskyoga',
        suggested_actions: [
          { label: 'Start Desk Yoga (2m)', action: 'start_deskyoga' },
          { label: 'Start Mind Reset (1m)', action: 'start_mindreset' }
        ],
        source: 'rule_engine'
      };
    }

    if (analysis.declinedActivities.includes('deskyoga') || /yoga|stretch/.test(q)) {
      return {
        role: 'assistant',
        content: `No physical stretching needed! Let's do a zero-effort optical or breathing reset:

• **20-20-20 EyeCare (20s)**: Simply look out the window to relax your vision.
• **Mind Reset (1m)**: Guided 4-7-8 breathing to clear mental fatigue.`,
        suggested_activity_id: 'eyecare',
        suggested_actions: [
          { label: 'Start EyeCare (20s)', action: 'start_eyecare' },
          { label: 'Mind Reset (1m)', action: 'start_mindreset' }
        ],
        source: 'rule_engine'
      };
    }
  }

  // ---------------------------------------------------------
  // 5. CONVERSATIONAL PLEASANTRIES & NATURAL HUMAN RESPONSES
  // ---------------------------------------------------------

  // A. "How are you" / "How're you doing" / "How's it going" / "What's up"
  if (
    /\b(how are you|how('re| are) you doing|how('s| is) it going|how are things|how do you feel|how('s| is) your day|what('s| is) up|sup)\b/i.test(
      q
    )
  ) {
    return {
      role: 'assistant',
      content: `I'm doing wonderful, thank you so much for asking, ${userName}! 😊 I'm feeling energized and ready to help you have a comfortable, healthy workday as a ${userRole}.

How are you doing today? How are your neck, shoulders, and energy feeling right now?`,
      suggested_actions: [
        { label: "I'm doing well! (20s EyeCare)", action: 'start_eyecare' },
        { label: 'A bit stiff (2m Desk Yoga)', action: 'start_deskyoga' },
        { label: 'A bit stressed (1m Mind Reset)', action: 'start_mindreset' }
      ],
      source: 'rule_engine'
    };
  }

  // B. "Thank you" / "Thanks"
  if (/\b(thank you|thanks|thank u|thx|appreciate it|much appreciated)\b/i.test(q)) {
    return {
      role: 'assistant',
      content: `You're very welcome, ${userName}! 😊 It's always my pleasure to support you.

Remember to take care of your posture and eyes throughout your work as a ${userRole}. I'm right here whenever your body needs another quick pause, stretch, or breathing reset!`,
      suggested_actions: [
        { label: 'Start 20s EyeCare', action: 'start_eyecare' },
        { label: 'Drink Water (HydrateMate)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // C. "Good morning"
  if (/\bgood morning\b/i.test(q)) {
    return {
      role: 'assistant',
      content: `Good morning, ${userName}! ☀️ I hope you had a restful night and are starting today with fresh energy.

As you begin your workday as a ${userRole}, remember to keep a glass of water nearby and check your monitor height. How is your body feeling this morning?`,
      suggested_actions: [
        { label: '20s Morning EyeCare', action: 'start_eyecare' },
        { label: '2m Posture Wake-up', action: 'start_deskyoga' },
        { label: 'Drink Water (HydrateMate)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // D. "Good afternoon"
  if (/\bgood afternoon\b/i.test(q)) {
    return {
      role: 'assistant',
      content: `Good afternoon, ${userName}! 🌤️ I hope your day has been going smoothly.

The afternoon is typically when screen fatigue and sitting stiffness quietly set in for desk workers. How is your energy holding up? Would you like a quick optical rest or a gentle stretch?`,
      suggested_actions: [
        { label: '20s EyeCare', action: 'start_eyecare' },
        { label: '2m Desk Yoga', action: 'start_deskyoga' },
        { label: '5m Walk Break', action: 'start_walkbreak' }
      ],
      source: 'rule_engine'
    };
  }

  // E. "Good evening"
  if (/\bgood evening\b/i.test(q)) {
    return {
      role: 'assistant',
      content: `Good evening, ${userName}! 🌙 Wrapping up your tasks as a ${userRole} or taking a well-deserved break?

Be sure to give your eyes and neck some rest away from bright monitors. How was your workday? Did your body get through it comfortably?`,
      suggested_actions: [
        { label: '1m Mind Reset', action: 'start_mindreset' },
        { label: '2m Desk Yoga', action: 'start_deskyoga' },
        { label: 'View Today\'s Journey', action: 'navigate_journey' }
      ],
      source: 'rule_engine'
    };
  }

  // F. "Who are you" / "What is your name" / "What do you do"
  if (
    /\b(who are you|what is your name|what('s| is) your name|what do you do|tell me about yourself|what can you do)\b/i.test(
      q
    )
  ) {
    return {
      role: 'assistant',
      content: `I'm VYBE! 🌿 Your personal AI workplace wellness companion.

I'm designed specifically to look after your physical and mental health while you work as a **${userRole}**${ageBadge}. You can talk to me just like a human: tell me if your neck is stiff, your lower back aches, your eyes burn, or you're feeling stressed, and I'll explain the biomechanical reason and guide you through quick, age-appropriate micro-resets.

How can I help you feel better right now, ${userName}?`,
      suggested_actions: [
        { label: '20s EyeCare', action: 'start_eyecare' },
        { label: '2m Desk Yoga', action: 'start_deskyoga' },
        { label: '1m Mind Reset', action: 'start_mindreset' }
      ],
      source: 'rule_engine'
    };
  }

  // G. Positive status ("I'm doing good", "doing well", "feeling great", "all good")
  if (
    /\b((i'm|i am|doing|feeling)\s+(good|great|fine|well|awesome|okay|ok|alright)|all good)\b/i.test(
      q
    ) &&
    !/\b(not|never|hardly|no)\b/i.test(q)
  ) {
    return {
      role: 'assistant',
      content: `That's fantastic to hear, ${userName}! 😊 I love hearing that you're feeling good.

Maintaining that positive momentum during a busy ${userRole} workday is all about proactive micro-pauses. Remember to take periodic 20-second eye pauses and stay hydrated so you finish your day with just as much energy!

Let me know whenever you want a quick stretch or pause.`,
      suggested_actions: [
        { label: '20s EyeCare Pause', action: 'start_eyecare' },
        { label: 'Drink Water (HydrateMate)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // H. Simple Greetings ("hi", "hello", "hey", "hey there", "nice to meet you")
  if (/^(hi|hello|hey|hey there|greetings|nice to meet you)\b/i.test(q)) {
    return {
      role: 'assistant',
      content: `Hello ${userName}! 👋 Great to see you!

I see you're logged in as a **${userRole}**${ageBadge}. How are you doing today? How is your body feeling—any tightness in your neck, lower back, or eyes, or are you feeling energized?`,
      suggested_actions: [
        { label: "I'm doing well!", action: 'start_eyecare' },
        { label: 'Need a 2m stretch', action: 'start_deskyoga' },
        { label: 'Need 1m breathing', action: 'start_mindreset' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // STRICT WELLNESS GUARDRAIL (Redirect Technical Non-Wellness)
  // ---------------------------------------------------------
  const isCoding = /(\b(write|create|debug|fix|build|generate|explain)\s+([a-z0-9_-]+\s+)*(code|python|react|javascript|js|ts|html|css|sql|function|api|script|program|app|endpoint)\b)|(\b(python|react|javascript|coding|programming)\s+(code|script|app|function)\b)|(\b(def|class|const|let|import|var)\s+[a-zA-Z0-9_]+\s*(\(|:|=))|(\b(syntax error|nullpointer|npm install|git push|git commit|regex|quicksort|algorithm|leetcode)\b)|(\b(how to code|how to build an app|machine learning model)\b)/i.test(q);
  const isGeneral = /(\b(who is the president|who won the|capital of|tell me a joke|weather in|stock price|cryptocurrency|bitcoin)\b)|(\b(recipe for|movie recommendation|solve this math|calculate\s+\d+)\b)/i.test(q);
  const hasWellnessSignal = /\b(stretch|pain|hurt|strain|tired|eye|eyes|neck|back|wrist|wrists|stress|break|walk|water|hydrate|posture|sit|sitting|seated|ergonomic|relax|calm|breath|breathing|fatigue|sleep|wellness|health|body|ache|sore)\b/i.test(q);

  if ((isCoding || isGeneral) && !hasWellnessSignal) {
    return {
      role: 'assistant',
      content: `Hello ${userName}! 👋 I'm VYBE, your dedicated workplace wellness coach.

While I specialize exclusively in your physical comfort, desk posture, eye health, stress relief, and workday energy as a ${userRole}, I don't handle general technical programming or off-topic queries.

I'm right here whenever your body needs a pause. How is your neck, lower back, or screen fatigue feeling right now, ${userName}?`,
      suggested_actions: [
        { label: '20s EyeCare', action: 'start_eyecare' },
        { label: '2m Desk Yoga', action: 'start_deskyoga' },
        { label: '1m Mind Reset', action: 'start_mindreset' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 6. SPECIFIC SYMPTOM & PROBLEM DIAGNOSIS (EMPIRICAL & EMPATHETIC)
  // ---------------------------------------------------------

  // A. LOWER BACK / BACK PAIN / HIP STIFFNESS
  if (analysis.symptoms.includes('lower_body_fatigue') || /(back|lower back|spine|lumbar|hip|hips|sitting pain|butt)/i.test(q)) {
    return {
      role: 'assistant',
      content: `I hear you, ${userName}, and I'm really sorry your back is feeling sore. Dealing with back pain while trying to concentrate as a ${userRole} is so frustrating.

🔍 **What's happening biomechanically**:
When you stay seated in an office chair, your hip flexors remain in a shortened, contracted state while your glutes remain inactive. This creates an anterior pelvic tilt that multiplies the compressive load on your L4-L5 lumbar discs.

💡 **Age-Suitable Remedy for You${ageBadge}**:
${ageTone}
I recommend a 2-minute seated **Desk Yoga** sequence with gentle pelvic tilts and seated spinal lengthening to decompress your lumbar vertebrae, followed by a quick walk to restore hip mobility.`,
      suggested_activity_id: 'deskyoga',
      suggested_actions: [
        { label: `Start Desk Yoga (2m) - ${movementTone}`, action: 'start_deskyoga' },
        { label: '5m WalkBreak (Decompress Hips)', action: 'start_walkbreak' }
      ],
      source: 'rule_engine'
    };
  }

  // B. NECK, SHOULDER, OR POSTURE TENSION / TRAPEZIUS KNOTS
  if (analysis.symptoms.includes('neck_shoulder_tension') || /(neck|shoulder|shoulders|trap|trapezius|knot|hunch|slouch|posture)/i.test(q)) {
    return {
      role: 'assistant',
      content: `I completely understand, ${userName}. That deep stiffness in the neck and heavy knots across your shoulders are so common after hours of focused desk work.

🔍 **What's happening biomechanically**:
For every inch your head tilts forward toward your screen, the effective gravitational weight of your head on your cervical spine increases by 10 to 12 lbs. At a standard desk slouch, your upper trapezius and levator scapulae muscles are constantly bracing against roughly 30–40 lbs of continuous load.

💡 **Age-Suitable Remedy for You${ageBadge}**:
${stiffnessTip} ${ageTone}
Let's do **Desk Yoga (2 minutes)** right now from your chair: slow backward shoulder rolls to open the chest, followed by gentle lateral neck releases.`,
      suggested_activity_id: 'deskyoga',
      suggested_actions: [
        { label: 'Start Desk Yoga (2m)', action: 'start_deskyoga' },
        { label: '1m Mind Reset (Release Tension)', action: 'start_mindreset' }
      ],
      source: 'rule_engine'
    };
  }

  // C. EYE STRAIN & MONITOR FATIGUE / BLURRY VISION
  if (analysis.symptoms.includes('eye_strain') || /(eye|eyes|screen|blur|blurry|vision|stare|staring|headache|monitor|glare|burn)/i.test(q)) {
    return {
      role: 'assistant',
      content: `Oof, burning or tired eyes make computer work feel twice as exhausting, ${userName}. Let's take good care of your vision right now.

🔍 **What's happening biomechanically**:
When we look intently at code or high-contrast displays, our natural blink rate drops from 15–20 times per minute down to just 5. This causes the cornea's protective tear film to evaporate, creating dry burning sensations, while the ciliary muscles inside your eyes remain locked in a static near-focus state.

💡 **Age-Suitable Remedy for You${ageBadge}**:
The science-backed **20-20-20 EyeCare Rule** (20 seconds). Looking 20 feet away allows your ciliary focusing muscles to fully disengage and relax into their natural resting state.

Take a moment to look out the window or across the room, and take a sip of water to rehydrate your mucous membranes.`,
      suggested_activity_id: 'eyecare',
      suggested_actions: [
        { label: 'Start EyeCare (20s)', action: 'start_eyecare' },
        { label: 'Grab Water (HydrateMate)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // D. WRIST, HAND & REPETITIVE STRAIN (RSI)
  if (analysis.symptoms.includes('wrist_repetitive_strain') || /(wrist|wrists|hand|hands|finger|fingers|typing|mouse|carpal|rsi|forearm)/i.test(q)) {
    return {
      role: 'assistant',
      content: `I know that feeling all too well, ${userName}. Sore or stiff wrists from repetitive typing and mouse clicking can quickly turn into uncomfortable strain if ignored.

🔍 **What's happening biomechanically**:
Typing and navigating with a mouse puts constant tension on the flexor tendons running through your carpal tunnel. Over hours of continuous work, micro-friction builds up without sufficient blood flow to flush metabolic waste.

💡 **Age-Suitable Remedy for You${ageBadge}**:
${stiffnessTip} ${ageTone}
Let's pause for **Desk Yoga (2 minutes)** with a focus on gentle wrist flexion, extensor stretches, and finger spread releases to restore fluid circulation.`,
      suggested_activity_id: 'deskyoga',
      suggested_actions: [
        { label: 'Start Wrist & Desk Yoga (2m)', action: 'start_deskyoga' },
        { label: 'HydrateMate (1m)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // E. STRESS, ANXIETY & OVERWHELM (DEADLINE / BUG)
  if (analysis.cognitiveState.includes('high_stress') || /(stress|anxious|anxiety|panic|pressure|deadline|bug|overwhelm|frustrat|burned out|burnout)/i.test(q)) {
    return {
      role: 'assistant',
      content: `I hear you, ${userName}. Tight deadlines and intense work pressure can make your chest feel tight and shoulders creep up to your ears. You don't have to push through it in survival mode.

🔍 **What's happening biomechanically**:
Acute cognitive stress triggers your sympathetic nervous system, causing shallow upper-chest breathing, vasoconstriction, and elevated cortisol. This narrows your working memory and makes complex problem-solving much harder.

💡 **Age-Suitable Remedy for You${ageBadge}**:
**Mind Reset (1 minute)** with guided 4-7-8 diaphragmatic breathing.
Slow, prolonged exhalations stimulate the vagus nerve, rapidly lowering heart rate and restoring clear, composed focus.`,
      suggested_activity_id: 'mindreset',
      suggested_actions: [
        { label: 'Start Mind Reset (1m)', action: 'start_mindreset' },
        { label: 'Hydrate & Reset (HydrateMate)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // F. LOW ENERGY, FATIGUE & AFTERNOON SLUMP
  if (analysis.cognitiveState.includes('mental_fatigue') || /(tired|sleepy|exhaust|low energy|drowsy|slump|fatigue|yawn|coffee|can't focus|unfocused)/i.test(q)) {
    const hasLongTime = analysis.timeLimitSeconds && analysis.timeLimitSeconds >= 600;
    if (hasLongTime) {
      return {
        role: 'assistant',
        content: `I hear you, ${userName}. The afternoon energy drop is completely normal when your brain has burned through its primary glucose reserves.

🔍 **What's happening biomechanically**:
Continuous high-level thinking causes adenosine to accumulate in your brain's receptors, creating heavy mental fog and slowing neural conduction.

💡 **Age-Suitable Remedy for You${ageBadge}**:
Since you have a longer window available, a restorative **Power Nap (10 minutes)** or guided quiet rest clears adenosine without the grogginess of deep sleep. If you prefer to stay upright, a brisk **WalkBreak (5m)** will rapidly pump oxygenated blood back to your cortex.`,
        suggested_activity_id: 'powernap',
        suggested_actions: [
          { label: 'Start Power Nap (10m)', action: 'start_powernap' },
          { label: 'Start WalkBreak (5m)', action: 'start_walkbreak' }
        ],
        source: 'rule_engine'
      };
    }

    return {
      role: 'assistant',
      content: `I completely get it, ${userName}. Fighting that mid-day energy crash while staring at your screen feels like wading through molasses.

🔍 **What's happening biomechanically**:
Extended sitting allows venous blood to pool in your lower extremities, decreasing cardiac output and starving your brain of fresh oxygenated hemoglobin.

💡 **Age-Suitable Remedy for You${ageBadge}**:
${ageTone}
A brisk **5-Minute Walk Break** will engage your calf muscle pump to immediately increase cerebral blood flow, paired with cool hydration from **HydrateMate**.`,
      suggested_activity_id: 'walkbreak',
      suggested_actions: [
        { label: 'Start Walk Break (5m)', action: 'start_walkbreak' },
        { label: 'Grab Water (HydrateMate)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // G. DEHYDRATION / THIRST
  if (analysis.symptoms.includes('dehydration') || /(thirsty|water|dehydrat|dry mouth|drink)/i.test(q)) {
    return {
      role: 'assistant',
      content: `Staying hydrated is so easy to forget when engrossed in deep work, ${userName}!

🔍 **What's happening biomechanically**:
Even a modest 1–2% fluid deficit significantly degrades working memory, reaction time, and causes tension headaches in desk professionals.

💡 **Age-Suitable Remedy for You${ageBadge}**:
Let's do a **HydrateMate pause (1 minute)**: Stand up, stretch your legs, and drink a full 250ml glass of water to refresh your cells and recharge your focus.`,
      suggested_activity_id: 'hydratemate',
      suggested_actions: [
        { label: 'Log Water (HydrateMate 1m)', action: 'start_hydratemate' }
      ],
      source: 'rule_engine'
    };
  }

  // H. TIGHT TIME CONSTRAINTS (e.g. 2 minutes or less)
  if (analysis.timeLimitSeconds && analysis.timeLimitSeconds <= 120) {
    if (analysis.timeLimitSeconds <= 30) {
      return {
        role: 'assistant',
        content: `Got it, ${userName}! With only 30 seconds before your next task, **20-20-20 EyeCare (20s)** is your ideal micro-pause: gently glance 20 feet away to relax your optical muscles without missing a beat!`,
        suggested_activity_id: 'eyecare',
        suggested_actions: [
          { label: 'Start EyeCare (20s)', action: 'start_eyecare' }
        ],
        source: 'rule_engine'
      };
    }

    return {
      role: 'assistant',
      content: `With just 2 minutes available, ${userName}, **Desk Yoga (2m)** or **Mind Reset (1m)** are perfectly calibrated to loosen your shoulders or clear mental tension before your next meeting.`,
      suggested_activity_id: 'deskyoga',
      suggested_actions: [
        { label: 'Start Desk Yoga (2m)', action: 'start_deskyoga' },
        { label: 'Start Mind Reset (1m)', action: 'start_mindreset' }
      ],
      source: 'rule_engine'
    };
  }

  // ---------------------------------------------------------
  // 7. DEFAULT INTELLIGENT COMPANION RESPONSE
  // ---------------------------------------------------------
  return {
    role: 'assistant',
    content: `I hear you, ${userName}. As a ${userRole}${ageBadge}, taking deliberate pauses during your day protects your posture, cognitive stamina, and vision.

${ageTone}

How is your body feeling right now? If you're feeling tension in your lower back, neck, wrists, or eyes, let me know and I'll find the best exercise for you!`,
    suggested_actions: [
      { label: 'Eye Care (20s)', action: 'start_eyecare' },
      { label: 'Desk Yoga (2m)', action: 'start_deskyoga' },
      { label: 'Mind Reset (1m)', action: 'start_mindreset' },
      { label: 'Hydrate (1m)', action: 'start_hydratemate' }
    ],
    source: 'rule_engine'
  };
}
