#  EcoGuardian — Evaluator Setup Guide

**AI-Powered Urban Gardening Agent System**
Team D Buggs · IIT Guwahati · Track 4: Agent Teamwork

---

## Prerequisites

**Docker Desktop:**

- Download: https://www.docker.com/products/docker-desktop

---

## 3-Step Setup

### Step 1 — Get Free API Keys

**Groq (Primary LLM — 1000 free requests/day):**
1. Go to https://console.groq.com
2. Sign up → go to API Keys → Create API Key
3. Copy the key

**Gemini (Fallback LLM — free tier):**
1. Go to https://aistudio.google.com
2. Sign in → click "Get API Key" → Create API Key
3. Copy the key

> **Note:** The app works with just one key, or even zero keys
> (falls back to a high-quality demo plan). The demo never breaks.

---

### Step 2 — Configure

```bash
# Copy the example config
cp backend/.env.example backend/.env
```

Open `backend/.env` and fill in:
```
GROQ_API_KEY=your_groq_key_here
GEMINI_API_KEY=your_gemini_key_here
```

That's all that's needed. Everything else is pre-configured.

---

### Step 3 — Launch

```bash
docker-compose up --build
```

Wait ~60 seconds for the first build. Then open:

| Service | URL |
|---------|-----|
| **Dashboard (start here)** | http://localhost:3000 |
| **API Documentation** | http://localhost:8000/docs |
| **Health Check** | http://localhost:8000/health |

---

## Feature Walkthrough

### 1. Create an Account
Click "Create one free" → enter any username and password → you're in.

Or click **"Continue as Demo"** to skip registration and explore instantly.

### 2. Set Your Garden Profile
Fill in your city (any Indian city), space type, sunlight hours, and goals.
Select your gardening goals from the chips.

### 3. Watch the Agent Pipeline
Click **Activate EcoGuardian Agents** — watch three agents work in sequence:
-  **Retriever** fetches live weather from Open-Meteo for your city
-  **Planner** generates your personalised 8-week plan via Groq/Gemini
-  **Executor** converts the plan into a dated task calendar

### 4. Explore the Dashboard
- **Overview** — crops, upcoming tasks, soil sensor data
- **Weekly Plan** — 8-week tab view, each week's tasks and milestones
- **Shopping** — items grouped by urgency with INR cost estimates
- **Reminders** — watering, fertiliser, and milestone alerts

### 5. Save and Reload Plans
Signed-in users can save multiple garden profiles and reload past plans
from the "My Profiles" section.

---

## Security Features (for evaluators)

| Feature | Implementation |
|---------|---------------|
| API key encryption | Fernet symmetric — keys encrypted at rest, decrypted only in memory |
| Input sanitisation | Strips HTML/XSS, detects prompt injection, blocks harmful keywords |
| Profanity filter | `better-profanity` library on all user inputs |
| Rate limiting | 10 requests/minute per IP via SlowAPI |
| Auth | bcrypt password hashing + JWT session tokens |
| SQL injection protection | Parameterised queries via aiosqlite |

---

## Architecture

```
User Browser (http://localhost:3000)
         │
     Nginx Container
     (serves index.html)
         │
         ▼
FastAPI Backend (http://localhost:8000)
     │
     ├── Security Middleware (Fernet, rate limit, sanitise)
     │
     └── Orchestrator
          ├──  Retriever → Open-Meteo Weather API (live)
          │                → Soil simulation (physics model)
          ├──  Planner   → Groq Llama 4 (primary)
          │                → Gemini Flash (fallback)
          │                → Mock plan (final fallback)
          └──  Executor  → Task calendar + reminders
                           → SQLite (persisted in Docker volume)
```

---

## Troubleshooting

**Port 3000 or 8000 already in use:**
```bash
# Change ports in docker-compose.yml:
# "3001:80" and "8001:8000"
# Then open http://localhost:3001
```

**Docker build fails:**
```bash
docker-compose down
docker system prune -f
docker-compose up --build
```

**LLM response is slow (10+ seconds):**
Normal for the Gemini fallback. Groq typically responds in 1-3 seconds.
If Groq rate limit is hit (unlikely at 1000 req/day), Gemini auto-activates.

**Plan shows mock data instead of LLM response:**
Check `backend/.env` has valid API keys. Visit http://localhost:8000/health
to confirm `llm_groq: true` or `llm_gemini: true`.

**"Could not connect to backend" error:**
The backend may still be starting. Wait 30 seconds and refresh.

---

## Stopping the App

```bash
docker-compose down
```

Your saved plans and profiles persist in a Docker named volume.
To also delete saved data:
```bash
docker-compose down -v
```

---

## Team D Buggs · IIT Guwahati
Kiran · Karthik · Kushal · Dakshin
