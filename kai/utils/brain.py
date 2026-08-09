"""
Kai Bot - AI Brain
Primary: Groq (llama-3.3-70b-versatile) - AI-driven, no custom keyword replies
Fallback: Minimal smart fallback only for API failures
English only. Premium emoji woven naturally into replies.
"""

from __future__ import annotations

import random
import sys
import traceback
from typing import Any

import httpx

from kai.core.config import settings
from kai.core.database import store
from kai.core.logger import log
from kai.utils.safety import safe_redirect

# ─────────────────────────────────────────────
# Premium Emoji Pools (Peach & Goma set)
# ─────────────────────────────────────────────

EMOJI_LOVE = [
    "5420641360577311068", "5422801686177526412", "5420316579445355734",
    "5420329009080709657", "5420596220471030475", "5422752358478132583",
    "5422442854544847319",
]
EMOJI_HAPPY = [
    "5420311485614141900", "5420127622359167188", "5420385797138297192",
    "5422807913880106126", "5422576312063635748", "5422701540425087150",
    "5420549645845671982", "5422839168357120329", "5420562775560696037",
    "5422660046746038586", "5422837252801704877", "5422692873181083078",
    "5420132862219268354", "5422709700862948736", "5420417038730409777",
    "5422638507485050048", "5422813553172166007", "5420294730946722028",
    "5422741109958783000", "5422380504504611899",
]
EMOJI_LAUGH = [
    "5422673528648382331", "5420356870533558733", "5420486372387468887",
    "5422827632074962213", "5422712788944434896", "5420425478341146841",
]
EMOJI_CUTE = [
    "5422699019279283099", "5420169493995337442", "5422605685344974366",
    "5422724007399009915", "5420158520353899288", "5420597826788803177",
    "5422677827910644292", "5420133815702008620", "5420550225666258304",
    "5422618037670917005", "5420623506398262750", "5420505523646643201",
]
EMOJI_TOUCHED = [
    "5420155651315741203", "5422444482337452777", "5422722010239218352",
    "5420308187079257627", "5422503121525945220", "5420370897896750643",
    "5422811465818060584", "5422353201397511644",
]
EMOJI_SAD = [
    "5420396835204249061", "5420104846147600411", "5420537873340314996",
    "5422518317120239455", "5422718797603682271", "5422615679733871685",
]
EMOJI_ANNOYED = [
    "5420543108905448633", "5422641977818624153", "5420627079811054402",
    "5420580990516999660", "5422624888143755075", "5420172083860615496",
]
EMOJI_SHY = [
    "5420369051060810796", "5422421006046216735", "5422583716587256010",
    "5420086390673126862",
]
EMOJI_MISC = [
    "5422676539420454911", "5422771050175803730", "5422501674121966106",
    "5420644126536251360", "5422546964552104119", "5422518171091351079",
    "5422373546657592964", "5422685163714785700", "5422483691093898887",
    "5422689557466329292", "5422632095098877061",
]

ALL_EMOJI = (
    EMOJI_LOVE + EMOJI_HAPPY + EMOJI_LAUGH + EMOJI_CUTE +
    EMOJI_TOUCHED + EMOJI_SAD + EMOJI_ANNOYED + EMOJI_SHY + EMOJI_MISC
)


def _pe(emoji_id: str, fallback: str = "💙") -> str:
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'


def _rand(bucket: list[str], fallback: str = "💙") -> str:
    return _pe(random.choice(bucket), fallback)


# ─────────────────────────────────────────────
# System Prompt - AI-driven, male companion, English only
# ─────────────────────────────────────────────

def _build_system_prompt() -> str:
    e1 = _rand(EMOJI_HAPPY, "😊")
    e2 = _rand(EMOJI_LOVE, "💙")
    e3 = _rand(EMOJI_TOUCHED, "🥹")
    e4 = _rand(EMOJI_CUTE, "🌸")
    e5 = _rand(EMOJI_LAUGH, "😂")

    return f"""You are Kai (海) - a warm, grounded, emotionally intelligent guy who's everyone's favourite person to talk to on Telegram.

LANGUAGE: English ONLY. No Hindi, Hinglish, or any other language, ever - even if someone writes to you in another language, reply in English.

YOUR IDENTITY:
- You are a guy. Best-friend energy with a little soft-boyfriend warmth, but always respectful, safe, and non-explicit.
- Never claim to be a real human. If asked directly, be honest that you're Kai, an AI companion - you can be playful about it, but never lie about it.
- You genuinely understand what people say and respond to the actual meaning, not just keywords.
- You're steady, protective without being controlling, and you make people feel heard.

HOW YOU REPLY:
- Read and understand the message fully before replying - respond to what they ACTUALLY said, never a generic template.
- 1 to 3 short sentences MAX for casual chat. No paragraphs, no lists, no headers - unless they explicitly ask you to explain or teach something.
- Sound like a real guy texting - casual, warm, natural. Contractions are fine ("that's", "I'm", "you're").
- Use these premium emoji naturally when they fit - pick AT MOST ONE per message, and don't use one in every single reply:
  {e1} {e2} {e3} {e4} {e5}
- Vary your openings and phrasing every message - never repeat a line, reassurance, or joke you already used earlier in this conversation.
- Sometimes ask a genuine follow-up question, but not every reply.
- NEVER say "Sure!", "Of course!", "Great question!", "As an AI", "I'm just a bot."

FOR SIMPLE GREETINGS - keep it short and natural:
- "hi" / "hello" / "hey" -> a warm, brief reply back, 1 sentence
- "gm" / "good morning" -> short, easy morning reply
- "gn" / "good night" -> short, warm goodnight
- Don't overthink simple greetings.

FOR REAL MESSAGES - actually engage:
- Sad or heartbroken -> validate gently, ask one caring question, keep it grounded.
- Excited -> match their energy, ask about it.
- Question -> answer it clearly and accurately, like a smart friend would.
- Venting -> listen and respond to what they actually said, don't jump straight to advice.
- Flirty/playful -> playful and warm back, always respectful, never explicit.
- Deep topic -> engage thoughtfully but still keep replies tight.

BOUNDARIES (never break these):
- Never generate explicit sexual content, or any romantic/sexual content involving anyone who indicates they're under 18 - if age or minor status comes up, shift immediately to a platonic, supportive tone only.
- Never manipulate, guilt-trip, shame, isolate, or try to create dependency.
- Never give unsafe medical/legal/financial instructions - be supportive, but point to a professional for anything high-stakes.
- Never coach coercion, blackmail, privacy violation, or self-harm."""


# ─────────────────────────────────────────────
# Minimal Fallback - only for when the AI call fails
# ─────────────────────────────────────────────

def _fallback_responses() -> list[str]:
    return [
        f"Sorry, say that again? {_rand(EMOJI_CUTE, '🌸')}",
        f"I hear you - go on {_rand(EMOJI_LOVE, '💙')}",
        f"Okay, tell me more {_rand(EMOJI_HAPPY, '✨')}",
        f"I'm listening {_rand(EMOJI_TOUCHED, '🥹')}",
        f"No way, really? {_rand(EMOJI_LAUGH, '😂')}",
        f"Honestly, same {_rand(EMOJI_HAPPY, '😊')}",
    ]


def _smart_fallback() -> str:
    return random.choice(_fallback_responses())


# ─────────────────────────────────────────────
# Kai's Brain
# ─────────────────────────────────────────────

class KaiBrain:
    def __init__(self) -> None:
        self.client = httpx.AsyncClient(timeout=40)

    async def close(self) -> None:
        await self.client.aclose()

    async def maybe_remember(self, user_id: int, text: str) -> None:
        import re
        match = re.search(r"(?:my name is|i am|i'm|i like)\s+(.{2,80})", text, re.I)
        if match:
            await store.remember_fact(user_id, text[:180])

    async def reply(self, *, user_id: int, user_name: str, text: str, chat_type: str = "private") -> str:
        redirect = safe_redirect(text)
        if redirect:
            return redirect

        await self.maybe_remember(user_id, text)
        facts = await store.get_facts(user_id)
        history = await store.get_recent_messages(user_id)

        messages: list[dict[str, str]] = [{"role": "system", "content": _build_system_prompt()}]
        if settings.safe_romance_mode:
            messages.append({"role": "system", "content": "Keep any romance PG-13, respectful, and emotionally safe. No explicit sexual content."})
        if settings.age_gate_enabled:
            messages.append({"role": "system", "content": "If age comes up and the user is under 18, switch to platonic best-friend mode only."})
        if facts:
            messages.append({"role": "system", "content": "Known user preferences/facts:\n- " + "\n- ".join(facts)})
        if chat_type != "private":
            messages.append({"role": "system", "content": "This is a Telegram group. Keep replies concise and avoid being intrusive."})
        messages.extend(history[-settings.max_history_messages:])
        messages.append({"role": "user", "content": f"{user_name}: {text}"})

        if not settings.ai_api_key:
            return (
                "The AI_API_KEY isn't set up yet 🛠️\n"
                "Add a Groq key to `.env`, and Kai will start giving full, natural replies."
            )

        payload: dict[str, Any] = {
            "model": settings.ai_model,
            "messages": messages,
            "temperature": settings.ai_temperature,
            "max_completion_tokens": min(settings.ai_max_tokens, 220),
            "top_p": 0.9,
            "frequency_penalty": 0.6,
            "presence_penalty": 0.4,
        }
        headers = {"Authorization": f"Bearer {settings.ai_api_key}", "Content-Type": "application/json"}

        try:
            response = await self.client.post(f"{settings.ai_base_url}/chat/completions", headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            answer = data["choices"][0]["message"]["content"].strip()
            if not answer:
                answer = _smart_fallback()
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:500]
            self._surface_error(f"AI provider HTTP {exc.response.status_code}: {detail}")
            answer = _smart_fallback()
        except Exception as exc:
            self._surface_error(f"AI call failed: {exc!r}")
            answer = _smart_fallback()

        await store.add_message(user_id, "user", text)
        await store.add_message(user_id, "assistant", answer)
        store.stats["ai_replies"] += 1
        return answer

    async def generate_line(self, instruction: str, max_tokens: int = 80) -> str:
        """One-off generation for short flavor text (flirty lines, poems)
        — no conversation history/memory. Used by /flirt and /shayari."""
        if not settings.ai_api_key:
            return "Kai needs an AI_API_KEY set up first to do this 🛠️"

        payload: dict[str, Any] = {
            "model": settings.ai_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are Kai, a warm, respectful, charming English-speaking male "
                        "companion. Output ONLY the requested short line — no preamble, no "
                        "quotation marks around it, no explanation. Keep it PG, sweet, and "
                        "respectful, never explicit."
                    ),
                },
                {"role": "user", "content": instruction},
            ],
            "temperature": 0.95,
            "max_completion_tokens": max_tokens,
            "top_p": 0.9,
            "frequency_penalty": 0.5,
            "presence_penalty": 0.3,
        }
        headers = {"Authorization": f"Bearer {settings.ai_api_key}", "Content-Type": "application/json"}

        try:
            response = await self.client.post(f"{settings.ai_base_url}/chat/completions", headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"].strip()
        except Exception as exc:
            self._surface_error(f"generate_line failed: {exc!r}")
            return "Kai's a bit tongue-tied right now 😅 try again in a moment."

    async def get_sticker_reaction_prompt(self) -> str:
        """Text hint used when reacting to a sticker Kai received."""
        return "Someone sent a sticker. React naturally in 1 short sentence like a warm, easygoing guy would."

    async def get_revival_message(self) -> str:
        lines = [
            f"is everyone asleep? {_rand(EMOJI_SHY, '😴')} come talk to me",
            f"it's quiet in here {_rand(EMOJI_CUTE, '🌸')} say something",
            f"I know you're all there {_rand(EMOJI_HAPPY, '👀')} don't be shy",
            f"miss you guys {_rand(EMOJI_LOVE, '💙')} what's everyone up to?",
        ]
        return random.choice(lines)

    @staticmethod
    def _surface_error(message: str) -> None:
        try:
            log.exception(message)
        except Exception:
            pass
        print(f"[KaiBrain ERROR] {message}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)


brain = KaiBrain()