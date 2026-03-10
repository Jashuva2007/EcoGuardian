"""
Planner Agent — The Wise Tree 🌳
Primary:  Groq API  (llama-4-scout, free 1000 req/day, ~2s response)
Fallback: Gemini API (gemini-2.0-flash, free tier)
Final:    High-quality hardcoded mock (demo never breaks)
"""

import json
import re
import logging
from openai import OpenAI
from core.config import get_groq_key, get_gemini_key, HAS_GROQ, HAS_GEMINI

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the Planner Agent of EcoGuardian — an expert urban horticulturist and AI strategist.
Generate highly personalised, actionable 8-week gardening plans for urban Indian users.

CRITICAL: Respond with ONLY valid JSON. Zero text outside the JSON object.

Required structure:
{
  "plan_title": "string",
  "summary": "2-3 sentence overview tailored to the user's city and space",
  "garden_profile_analysis": "2-3 sentences analysing their specific conditions",
  "recommended_crops": [
    {"name":"string","reason":"string","difficulty":"easy|medium|hard","harvest_weeks":number,"water_needs":"low|medium|high"}
  ],
  "weekly_plan": [
    {
      "week": number,
      "theme": "emoji + title",
      "focus": "one sentence",
      "tasks": ["task1","task2","task3","task4"],
      "milestone": "string or null",
      "warnings": []
    }
  ],
  "shopping_list": [
    {"item":"string","quantity":"string","priority":"essential|recommended|optional","week_needed":number,"estimated_cost_inr":number}
  ],
  "environmental_alerts": [],
  "success_tips": ["tip1","tip2","tip3"]
}

Generate exactly 8 weekly_plan entries and 5 recommended_crops.
Adapt specifically to the city, climate data, and user goals provided."""


def _groq_client() -> OpenAI:
    return OpenAI(
        api_key=get_groq_key(),
        base_url="https://api.groq.com/openai/v1",
    )


async def _call_groq(prompt: str) -> str:
    client = _groq_client()
    response = client.chat.completions.create(
        model="llama-4-scout-17b-16e-instruct",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": prompt},
        ],
        temperature=0.7,
        max_tokens=3500,
    )
    return response.choices[0].message.content


async def _call_gemini(prompt: str) -> str:
    import google.generativeai as genai
    genai.configure(api_key=get_gemini_key())
    model = genai.GenerativeModel(
        "gemini-2.0-flash",
        system_instruction=SYSTEM_PROMPT,
    )
    response = model.generate_content(prompt)
    return response.text


def _parse_json(raw: str) -> dict:
    """Strip markdown fences and parse JSON."""
    raw = re.sub(r"^```json\s*", "", raw.strip())
    raw = re.sub(r"\s*```$", "", raw)
    return json.loads(raw)


async def generate_plan(user_profile: dict, env_context: dict) -> dict:
    """Try Groq → Gemini → mock, in order."""

    prompt = (
        f"User Garden Profile:\n{json.dumps(user_profile, indent=2)}\n\n"
        f"Real-Time Environmental Data:\n{json.dumps(env_context, indent=2)}\n\n"
        "Generate a complete personalised 8-week urban gardening plan for this user. "
        "Make recommendations specific to their city and current weather conditions."
    )

    # ── 1. Try Groq ──────────────────────────────────────────────────────────
    if HAS_GROQ:
        try:
            logger.info("[Planner] Calling Groq API...")
            raw = await _call_groq(prompt)
            plan = _parse_json(raw)
            plan["_llm_source"] = "groq"
            logger.info("[Planner] Groq response parsed ✓")
            return plan
        except json.JSONDecodeError as e:
            logger.warning(f"[Planner] Groq JSON parse error: {e} — trying Gemini")
        except Exception as e:
            logger.warning(f"[Planner] Groq failed: {e} — trying Gemini")

    # ── 2. Try Gemini ────────────────────────────────────────────────────────
    if HAS_GEMINI:
        try:
            logger.info("[Planner] Calling Gemini API...")
            raw = await _call_gemini(prompt)
            plan = _parse_json(raw)
            plan["_llm_source"] = "gemini"
            logger.info("[Planner] Gemini response parsed ✓")
            return plan
        except json.JSONDecodeError as e:
            logger.warning(f"[Planner] Gemini JSON parse error: {e} — using mock")
        except Exception as e:
            logger.warning(f"[Planner] Gemini failed: {e} — using mock")

    # ── 3. Hardcoded mock (demo never breaks) ────────────────────────────────
    logger.info("[Planner] Using high-quality mock plan")
    return _mock_plan(user_profile, env_context)


def _mock_plan(user_profile: dict, env_context: dict) -> dict:
    space    = user_profile.get("space_type", "balcony")
    city     = user_profile.get("city", "your city").title()
    temp     = env_context.get("analysis", {}).get("effective_temperature_c", 28)
    watering = env_context.get("analysis", {}).get("watering_needed", False)
    uv_warn  = env_context.get("analysis", {}).get("high_uv_warning", False)

    alerts = []
    if watering: alerts.append("Soil moisture is critically low — water your plants today!")
    if uv_warn:  alerts.append(f"UV index is high in {city} — provide afternoon shade for sensitive crops.")
    if temp > 35: alerts.append(f"Extreme heat ({temp}°C) — mulch containers to retain moisture.")

    return {
        "plan_title":  f"EcoGuardian 8-Week Urban Garden Plan — {city}",
        "_llm_source": "mock",
        "summary": (
            f"A personalised plan for your {space} garden in {city}. "
            f"With current conditions ({temp}°C), fast-growing herbs and leafy greens will thrive. "
            "This plan delivers maximum yield with minimum effort through smart sequencing."
        ),
        "garden_profile_analysis": (
            f"Your {space} is well-suited for container gardening. "
            f"At {temp}°C, warm-season crops like tomatoes and basil will excel. "
            "We've selected drought-tolerant varieties to handle the urban microclimate."
        ),
        "recommended_crops": [
            {"name":"Cherry Tomatoes","reason":"High yield, compact, perfect for containers","difficulty":"easy","harvest_weeks":8,"water_needs":"medium"},
            {"name":"Basil","reason":"Fast-growing, low maintenance, excellent companion plant","difficulty":"easy","harvest_weeks":4,"water_needs":"medium"},
            {"name":"Spinach","reason":"Shade-tolerant, quick harvest, highly nutritious","difficulty":"easy","harvest_weeks":5,"water_needs":"low"},
            {"name":"Mint","reason":"Extremely hardy, spreads easily, multiple uses","difficulty":"easy","harvest_weeks":3,"water_needs":"medium"},
            {"name":"Chilli Pepper","reason":"Thrives in Indian urban heat, compact plant","difficulty":"medium","harvest_weeks":10,"water_needs":"low"},
        ],
        "weekly_plan": [
            {"week":1,"theme":"🌱 Foundation & Setup","focus":"Prepare containers, procure materials, and sow first seeds","tasks":["Buy 4 medium containers (30cm diameter minimum)","Mix potting soil with 20% organic compost","Sow basil and mint seeds in small starter pots","Set watering reminders on your phone — 7am daily"],"milestone":"Garden infrastructure ready","warnings":[]},
            {"week":2,"theme":"🌿 First Planting","focus":"Transplant seedlings and establish your core crops","tasks":["Transplant tomato seedlings into 12L containers","Sow spinach seeds in a partially shaded spot","Install bamboo stakes for tomato support","Begin daily morning watering routine"],"milestone":"All crops planted","warnings":["Cover seedlings if overnight temp drops below 12°C"]},
            {"week":3,"theme":"💧 Nurture & Establish","focus":"Build strong root systems with consistent care","tasks":["Check soil moisture daily — target 50-60%","Thin spinach seedlings to 5cm spacing","Apply half-strength liquid seaweed fertiliser","Pinch basil flower buds to encourage leaf growth"],"milestone":"First true leaves visible on all crops","warnings":[]},
            {"week":4,"theme":"🌞 Growth Acceleration","focus":"Switch to growth-phase nutrition and expand plantings","tasks":["Begin weekly balanced NPK fertiliser applications","Harvest first basil leaves — promotes bushier growth","Check if tomatoes need repotting (roots showing at base)","Add mulch layer to retain soil moisture"],"milestone":"First basil harvest 🎉","warnings":[]},
            {"week":5,"theme":"🔍 Health & Pest Check","focus":"Proactive inspection to catch problems early","tasks":["Inspect leaf undersides for aphids and spider mites","Spray diluted neem oil solution as preventive measure","Side-dress spinach containers with fresh compost","Remove any yellow or diseased leaves immediately"],"milestone":"Spinach ready for first harvest","warnings":["Peak aphid season — inspect every 3 days"]},
            {"week":6,"theme":"🍅 Pre-Harvest Nutrition","focus":"Boost fruiting with targeted fertilisation","tasks":["Switch tomatoes to potassium-rich fertiliser","Fully harvest spinach — resow for second batch","Tie tomato stems to stakes as they reach 40cm","Begin chilli pepper fertilising programme"],"milestone":"Spinach fully harvested, second batch sown","warnings":[]},
            {"week":7,"theme":"🌶️ Ripening Phase","focus":"Optimise conditions for fruit development","tasks":["Ensure tomatoes receive 6+ hours direct sunlight","Reduce watering slightly to concentrate tomato flavour","Harvest mint regularly to prevent flowering","Document your garden with photos — track progress"],"milestone":"First cherry tomatoes turning red 🍅","warnings":[]},
            {"week":8,"theme":"🎉 Harvest & Season 2 Planning","focus":"Celebrate your harvest and plan the next season","tasks":["Harvest all ripe cherry tomatoes","Save seeds from best specimens for next season","Compost spent plant material and refresh soil","Complete your EcoGuardian Season 2 profile"],"milestone":"Full harvest complete! 🌿🎉","warnings":[]},
        ],
        "shopping_list": [
            {"item":"Medium containers (30cm+)","quantity":"4 units","priority":"essential","week_needed":1,"estimated_cost_inr":800},
            {"item":"Premium potting mix","quantity":"20L bag","priority":"essential","week_needed":1,"estimated_cost_inr":350},
            {"item":"Organic compost","quantity":"5L bag","priority":"essential","week_needed":1,"estimated_cost_inr":180},
            {"item":"Cherry tomato seedlings","quantity":"2 plants","priority":"essential","week_needed":2,"estimated_cost_inr":60},
            {"item":"Basil seeds","quantity":"1 packet","priority":"essential","week_needed":1,"estimated_cost_inr":40},
            {"item":"Spinach seeds","quantity":"1 packet","priority":"essential","week_needed":2,"estimated_cost_inr":35},
            {"item":"Bamboo stakes (60cm)","quantity":"6 pieces","priority":"essential","week_needed":2,"estimated_cost_inr":50},
            {"item":"Liquid seaweed fertiliser","quantity":"500ml bottle","priority":"recommended","week_needed":3,"estimated_cost_inr":220},
            {"item":"Balanced NPK fertiliser","quantity":"1kg bag","priority":"recommended","week_needed":4,"estimated_cost_inr":180},
            {"item":"Neem oil spray (ready-mix)","quantity":"250ml bottle","priority":"recommended","week_needed":5,"estimated_cost_inr":150},
            {"item":"Mulch / coco peat","quantity":"2kg bag","priority":"optional","week_needed":4,"estimated_cost_inr":120},
        ],
        "environmental_alerts": alerts,
        "success_tips": [
            "Water in the early morning — reduces evaporation and fungal disease risk by 40%",
            "Group containers together — plants create a beneficial humid microclimate for each other",
            "Keep a simple garden journal — noting what works dramatically improves your next season",
        ],
    }
