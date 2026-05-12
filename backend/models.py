from pydantic import BaseModel, Field
from typing import List, Dict, Optional

# --- User Schema ---
class User(BaseModel):
    oauth_id: str
    name: str
    email: str

# --- Destination Schema (The "Board") ---
class Coordinates(BaseModel):
    lat: float
    lon: float

class Destination(BaseModel):
    city_name: str
    cost_index: int = Field(ge=1, le=10) # Enforces 1-10 scale
    coordinates: Coordinates
    vibes: Dict[str, float] # e.g., {"beach": 1.0, "nightlife": 0.8}

# --- Trip Schema (The State Machine) ---
class TripConstraints(BaseModel):
    budget_max: int
    dates: str
    vibes_preferred: Dict[str, float]

class TripMember(BaseModel):
    user_id: str
    constraints: Optional[TripConstraints] = None

class Trip(BaseModel):
    trip_id: str
    host_id: str
    status: str = "Pending" # Pending, AI_Generating, Voting, Resolved
    members: List[TripMember] = []
    ai_recommendations: List[str] = []
    final_decision: Optional[str] = None