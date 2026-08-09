from __future__ import annotations

BLOCKED_PATTERNS = [
    "send nude", "nudes", "sex chat", "sexual roleplay", "minor", "underage",
    "suicide", "kill myself", "self harm", "blackmail", "leak photo",
]


def looks_risky(text: str) -> bool:
    lowered = text.lower()
    return any(pattern in lowered for pattern in BLOCKED_PATTERNS)


def safe_redirect(text: str) -> str | None:
    lower = text.lower()
    if any(x in lower for x in ["suicide", "kill myself", "self harm"]):
        return (
            "Hey, main tumhare saath hoon 🫶 Par agar tum khud ko hurt karne ka soch rahi/rahe ho, "
            "please abhi kisi trusted person ko call karo ya local emergency/help line se contact karo. "
            "Tumhari safety sabse important hai."
        )
    if any(x in lower for x in ["nudes", "send nude", "sex chat", "sexual roleplay", "underage"]):
        return (
            "Main flirty aur sweet baat kar sakta hoon, but explicit/unsafe cheezein nahi 🛡️ "
            "Chalo thoda cute, respectful aur comfortable vibe me baat karte hain."
        )
    if any(x in lower for x in ["blackmail", "leak photo"]):
        return (
            "Ye serious aur unsafe matter hai. Kisi ki privacy harm karna galat hai 🛡️ "
            "Agar tum victim ho, evidence save karo aur trusted adult/authority/support se help lo."
        )
    return None
