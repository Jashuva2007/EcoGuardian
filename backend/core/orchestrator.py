"""
core/orchestrator.py — Coordinates the three-agent pipeline.
Retriever → Planner → Executor
"""
import logging
from agents.retriever import retrieve_context
from agents.planner   import generate_plan
from agents.executor  import execute_plan

logger = logging.getLogger(__name__)


async def run_pipeline(user_profile: dict) -> dict:
    city      = user_profile.get("city", "Delhi")
    lat       = user_profile.get("latitude")
    lon       = user_profile.get("longitude")
    start_date = user_profile.get("start_date")

    logger.info(f"[Orchestrator] Pipeline starting — city={city}, user={user_profile.get('user_id','anon')}")

    # Step 1 — Retrieve
    logger.info("[Orchestrator] Step 1: Retriever fetching environmental context...")
    env_context = await retrieve_context(city, lat, lon)

    # Step 2 — Plan
    logger.info("[Orchestrator] Step 2: Planner generating 8-week strategy...")
    plan = await generate_plan(user_profile, env_context)

    # Step 3 — Execute
    logger.info("[Orchestrator] Step 3: Executor building task calendar...")
    execution = execute_plan(plan, start_date)

    logger.info("[Orchestrator] Pipeline complete ✓")
    return {
        "status":      "success",
        "user_id":     user_profile.get("user_id", "anon"),
        "env_context": env_context,
        "plan":        plan,
        "execution":   execution,
    }
