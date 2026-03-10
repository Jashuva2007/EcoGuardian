"""
EcoGuardian — FastAPI Backend
All routes, middleware, auth, and startup lifecycle.
"""

import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Depends, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from core.config    import HAS_GROQ, HAS_GEMINI, MOCK_IOT, ENVIRONMENT
from core.database  import init_db, create_user, authenticate_user, save_profile, get_profiles, save_plan, get_saved_plans, get_plan_by_id
from core.orchestrator import run_pipeline
from core.security  import limiter, sanitise_garden_profile, create_access_token, verify_token

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s — %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    logger.info("=" * 60)
    logger.info("🌿 EcoGuardian backend started")
    logger.info(f"   LLM: Groq={'✓' if HAS_GROQ else '✗'}  Gemini={'✓' if HAS_GEMINI else '✗'}")
    logger.info(f"   IoT: {'simulated' if MOCK_IOT else 'live'}")
    logger.info("=" * 60)
    yield


app = FastAPI(
    title="EcoGuardian API",
    description="AI-Powered Urban Gardening Agent System",
    version="2.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Auth helpers ─────────────────────────────────────────────────────────────

def get_current_user(authorization: str = Header(default="")) -> dict:
    """Extract and verify JWT from Authorization: Bearer <token> header."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authorization header missing or malformed.")
    token = authorization.removeprefix("Bearer ").strip()
    return verify_token(token)


# ── Pydantic models ──────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=6, max_length=100)
    email: Optional[str] = ""

class LoginRequest(BaseModel):
    username: str
    password: str

class GardenProfileRequest(BaseModel):
    profile_name:      str   = "My Garden"
    city:              str   = "Bangalore"
    latitude:          Optional[float] = None
    longitude:         Optional[float] = None
    space_type:        str   = "balcony"
    space_sqft:        float = 40.0
    sunlight_hours:    float = 5.0
    experience_level:  str   = "beginner"
    goals:             list[str] = ["grow fresh herbs"]
    dietary_preferences: list[str] = ["vegetarian"]
    time_per_week_hours: float = 3.0
    has_water_access:  bool  = True
    soil_type:         str   = "potting mix"
    start_date:        Optional[str] = None
    profile_id:        Optional[int] = None

class PlanRequest(BaseModel):
    profile: GardenProfileRequest
    save: bool = True


# ── Auth routes ──────────────────────────────────────────────────────────────

@app.post("/api/auth/register")
@limiter.limit("5/minute")
async def register(request: Request, body: RegisterRequest):
    from core.security import sanitise_string
    username = sanitise_string(body.username, 40, "username")
    user = await create_user(username, body.password, body.email or "")
    if not user:
        raise HTTPException(status_code=409, detail="Username already taken.")
    token = create_access_token(user["id"], user["username"])
    return {"token": token, "user": {"id": user["id"], "username": user["username"]}}


@app.post("/api/auth/login")
@limiter.limit("10/minute")
async def login(request: Request, body: LoginRequest):
    user = await authenticate_user(body.username, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    token = create_access_token(user["id"], user["username"])
    return {"token": token, "user": {"id": user["id"], "username": user["username"]}}


# ── Garden plan routes ────────────────────────────────────────────────────────

@app.post("/api/garden/plan")
@limiter.limit("8/minute")
async def create_plan(request: Request, body: PlanRequest, current_user: dict = Depends(get_current_user)):
    profile_dict = body.profile.model_dump()
    profile_dict["user_id"] = current_user["sub"]

    # Sanitise all inputs
    safe_profile = sanitise_garden_profile(profile_dict)

    result = await run_pipeline(safe_profile)

    # Optionally persist
    plan_id = None
    if body.save:
        profile_id = safe_profile.get("profile_id")
        plan_id = await save_plan(int(current_user["sub"]), profile_id, result)

    return {**result, "plan_id": plan_id}


@app.get("/api/garden/demo")
@limiter.limit("10/minute")
async def demo_plan(request: Request):
    """No auth required — returns a real plan for demo/evaluator use."""
    demo_profile = {
        "user_id": "demo",
        "profile_name": "Demo Garden",
        "city": "Bangalore",
        "space_type": "balcony",
        "space_sqft": 40,
        "sunlight_hours": 5,
        "experience_level": "beginner",
        "goals": ["grow fresh herbs", "reduce food expenses"],
        "dietary_preferences": ["vegetarian"],
        "time_per_week_hours": 3,
        "has_water_access": True,
        "soil_type": "potting mix",
    }
    return await run_pipeline(demo_profile)


# ── Profile routes ────────────────────────────────────────────────────────────

@app.post("/api/profiles")
@limiter.limit("10/minute")
async def upsert_profile(request: Request, body: GardenProfileRequest, current_user: dict = Depends(get_current_user)):
    safe = sanitise_garden_profile(body.model_dump())
    result = await save_profile(int(current_user["sub"]), safe)
    return result


@app.get("/api/profiles")
async def list_profiles(current_user: dict = Depends(get_current_user)):
    return await get_profiles(int(current_user["sub"]))


# ── Saved plans routes ────────────────────────────────────────────────────────

@app.get("/api/plans")
async def list_plans(current_user: dict = Depends(get_current_user)):
    return await get_saved_plans(int(current_user["sub"]))


@app.get("/api/plans/{plan_id}")
async def get_plan(plan_id: int, current_user: dict = Depends(get_current_user)):
    plan = await get_plan_by_id(plan_id, int(current_user["sub"]))
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found.")
    return plan


# ── System routes ─────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {"app": "EcoGuardian", "version": "2.0.0", "status": "running"}


@app.get("/health")
async def health():
    return {
        "status":         "healthy",
        "llm_groq":       HAS_GROQ,
        "llm_gemini":     HAS_GEMINI,
        "llm_available":  HAS_GROQ or HAS_GEMINI,
        "iot_mode":       "simulated" if MOCK_IOT else "live",
        "weather_source": "open_meteo",
        "environment":    ENVIRONMENT,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
