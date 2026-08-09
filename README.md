# 🌊 Kai Bot

> **Kai (海 — ocean)** — a respectful male AI companion for Telegram: Hinglish/Hindi chat, bestfriend + soft romantic vibe, safe boundaries, and premium-style UI buttons.

Kai is built as a fresh bot inspired by the clean package style of Yuki, but focused first on a strong chat system. Games can be added later under `kai/plugins/`.

---

## ✨ Features

| Feature | Description |
|---|---|
| 🌊 Kai Persona | Male-coded, warm, respectful, knowledgeable, Hinglish/Hindi companion |
| 💬 AI Chat | Groq/OpenAI-compatible chat completion support |
| 🧠 Memory | Recent conversation memory + simple user facts |
| 🛡 Safe Romance | Cute/flirty PG-13 tone; blocks explicit/unsafe content |
| 🎛 Premium UI | Inline keyboard panels with elegant emojis |
| 👥 Group Friendly | Replies in groups only when mentioned/replied/name-called by default |
| 👑 Owner Tools | `/stats`, `/myid`, `/ping` |
| 🚀 Deploy Ready | Railway/Heroku-style `Procfile`, Dockerfile, `.env.example` |

---

## 📁 Project Structure

```text
kai_bot/
├── kai/
│   ├── __main__.py
│   ├── app.py
│   ├── core/
│   │   ├── config.py
│   │   ├── database.py
│   │   └── logger.py
│   ├── handlers/
│   │   ├── start.py
│   │   ├── help.py
│   │   ├── chat.py
│   │   ├── callbacks.py
│   │   └── admin.py
│   ├── utils/
│   │   ├── brain.py
│   │   ├── keyboards.py
│   │   └── safety.py
│   └── plugins/
│       └── # games later
├── requirements.txt
├── .env.example
├── Dockerfile
├── Procfile
├── railway.json
├── runtime.txt
└── README.md
```

---

## 🚀 Quick Setup

### 1) Install

```bash
git clone https://github.com/jaskrninlove/Kai.git
cd kai_bot
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2) Configure

```bash
cp .env.example .env
nano .env
```

Fill these:

```env
BOT_TOKEN=your_botfather_token_here
OWNER_ID=your_telegram_user_id
AI_API_KEY=your_groq_api_key
AI_BASE_URL=https://api.groq.com/openai/v1
AI_MODEL=llama-3.3-70b-versatile
```

MongoDB is recommended for real memory:

```env
MONGO_URI=mongodb+srv://user:pass@cluster.mongodb.net/
MONGO_DB_NAME=kaidb
```

If MongoDB is blank, Kai still runs, but memory is temporary and resets on restart.

### 3) Run

```bash
python -m kai
```

---

## 🧠 AI Provider

Default setup uses Groq's OpenAI-compatible endpoint:

```env
AI_BASE_URL=https://api.groq.com/openai/v1
AI_MODEL=llama-3.3-70b-versatile
```

You can swap to any OpenAI-compatible provider by changing:

```env
AI_API_KEY=...
AI_BASE_URL=...
AI_MODEL=...
```

---

## 🛡 Important Safety Note

Kai is designed as a **respectful companion**, not a manipulative or explicit bot. It keeps romance soft/PG-13, avoids sexual content, refuses privacy harm or coercion, and switches to safer support when needed.

---

## 🧩 Next Phase Ideas

Games can be added later in `kai/plugins/`:

- 🎲 Truth or Dare, safe edition
- 💘 Compatibility quiz
- 🧩 Guess the word
- 🎁 Gift/reward system
- 🏆 Leaderboard

---

Made with ocean-calm vibes 🌊
