"""
Companion Bot - Premium Emoji Engine

Use tokens like :heart: :sparkle: :gift: inside any text you pass through
render(). This turns them into Telegram's <tg-emoji> HTML tag for message
text/captions (NOT buttons - buttons use icon_custom_emoji_id, see
keyboards.py).

Requires parse_mode="HTML" wherever render()'d text is sent.
"""

import re

TOKEN_RE = re.compile(r":([a-zA-Z0-9_]+):")

# A trimmed, curated set — add more from your emoji-id lists as needed.
PREMIUM = {
    "heart": "5357317569650911348",
    "pinkheart": "5364096209160008881",
    "whiteheart": "6228917595383269239",
    "sparkle": "5363894221143038948",
    "star": "5253840700704848108",
    "gift": "5364026733769027361",
    "teddy": "5289761157173775507",
    "wave": "5255850874248399164",
    "chat": "5429390050045492605",
    "brain": "5280892620938175180",
    "shield": "5199864854558574332",
    "moon": "5407132395646246517",
    "music": "5292064917501799434",
    "fire": "5337010994340205955",
    "sad": "5197633391415029566",
    "cute": "5429308338292678879",
    "settings": "5253823297497366219",
    "signal": "5465184436339372102",
    "crown": "5364235490654452043",
    "dot2": "5819078828017849357",
    "book": "5296782041428302422",
    "here": "5195115217729656580",
    "users": "5255850874248399164",
    "group": "5283202115047545146",
    "chart": "5407011006985559397",
    "database": "5406823037741850333",
    "clock": "5282758917372269775",
    "rocket": "5465184436339372102",
    "warning": "5280793368538932792",
    "id": "5366073534793671550",
    "target": "5256131095094652290",
    "trophy": "6194737030165959506",
    "calendar": "5283255338282275938",
    "check": "6269163801178804220",
    "shy": "5264874372904018858",
    "laugh": "6120822056046038707",
    "sweat": "6273789377877382710",
    "sad2": "5422632095098877061",
    "rain": "5199721960996615423",
    "clean": "5280603307646149925",
    "devil": "6118209143972040877",
    "smile": "5341599033024586073",
    "dizzy": "5425099278932517859",
    "blush": "5962918717279965960",
    "coin": "6089104607328342288",
    "money": "5215203359593617488",
    "gold": "5440539497383087970",
    "silver": "5447203607294265305",
    "bronze": "5453902265922376865",
    "wallet": "5215420556089776398",
    "profile": "6118209143972040877",
    "medi": "5424746623462823358",

}

FALLBACK = {
    "heart": "💗",
    "pinkheart": "🩷",
    "whiteheart": "🤍",
    "sparkle": "✨",
    "star": "🌟",
    "gift": "🧸",
    "teddy": "🧸",
    "wave": "✨",
    "chat": "💬",
    "brain": "🧠",
    "shield": "🛡️",
    "moon": "🌙",
    "music": "🎶",
    "fire": "🔥",
    "sad": "🥺",
    "cute": "🥹",
    "settings": "⚙️",
    "signal": "📡",
    "crown": "👑",
}


def render(text: str) -> str:
    """Replace :token: with <tg-emoji> tags. Always send the result with
    parse_mode='HTML'."""
    def repl(match):
        key = match.group(1)
        emoji_id = PREMIUM.get(key)
        fallback = FALLBACK.get(key, "✨")
        if emoji_id:
            return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'
        return fallback

    return TOKEN_RE.sub(repl, text or "")