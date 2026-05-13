from fastapi import FastAPI, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict
from pymongo import MongoClient
from bson import ObjectId
from bson.errors import InvalidId
import os
import json
import requests as py_requests
from urllib.parse import urlencode
import asyncio
import math
import random

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()

# Import our custom NLP module (MARL import is intentionally deferred to save memory)
from extractor import extract_constraints

app = FastAPI(title="PackVote API", description="AI Group Travel Consensus Engine")

# --- CORS CONFIGURATION ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "*"],  # Added "*" for Render deployment compatibility
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- DATABASE CONNECTION ---
MONGO_URI = os.getenv("MONGO_URI")
client = MongoClient(MONGO_URI)
db = client.packvote_db

# --- PYDANTIC MODELS ---
class VibePreferences(BaseModel):
    beach: Optional[float] = 0.0
    nightlife: Optional[float] = 0.0
    nature: Optional[float] = 0.0
    relaxing: Optional[float] = 0.0

class UserConstraints(BaseModel):
    budget_max: Optional[int] = None
    dates: Optional[str] = None
    vibes_preferred: Optional[VibePreferences] = None

class ChatMessage(BaseModel):
    user_id: str
    user_name: str
    message: str

class TripCreate(BaseModel):
    host_id: str
    trip_name: str

class VoteSubmit(BaseModel):
    user_id: str
    rankings: dict 


# --- OAUTH CONFIGURATION ---
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")


# ==========================================
# AUTHENTICATION ENDPOINT
# ==========================================
@app.get("/auth/google/callback")
def google_auth_callback(code: str):
    token_url = "https://oauth2.googleapis.com/token"
    payload = {
        "client_id": os.getenv("GOOGLE_CLIENT_ID"),
        "client_secret": os.getenv("GOOGLE_CLIENT_SECRET"),
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": os.getenv("REDIRECT_URI", "http://localhost:8000/auth/google/callback") 
    }
    
    res = py_requests.post(token_url, data=payload)
    token_data = res.json()

    if "access_token" not in token_data:
        return RedirectResponse(url="http://localhost:5173/?error=google_auth_failed")

    access_token = token_data["access_token"]
    user_info_res = py_requests.get(
        "https://www.googleapis.com/oauth2/v1/userinfo",
        headers={"Authorization": f"Bearer {access_token}"}
    )
    user_info = user_info_res.json()
    
    user_id = user_info.get("id")
    user_name = user_info.get("name", "Traveler")

    user = db.users.find_one({"oauth_id": user_id})
    if not user:
        new_user = {"oauth_id": user_id, "name": user_name, "email": user_info.get('email')}
        result = db.users.insert_one(new_user)
        internal_db_id = str(result.inserted_id)
    else:
        internal_db_id = str(user["_id"])

    frontend_base = os.getenv("FRONTEND_URL", "http://localhost:5173")
    frontend_url = f"{frontend_base}/?user_id={internal_db_id}&name={user_name}"
    
    return RedirectResponse(url=frontend_url)


# ==========================================
# WEBSOCKET MANAGER
# ==========================================
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, trip_id: str):
        await websocket.accept()
        if trip_id not in self.active_connections:
            self.active_connections[trip_id] = []
        self.active_connections[trip_id].append(websocket)

    def disconnect(self, websocket: WebSocket, trip_id: str):
        if trip_id in self.active_connections:
            self.active_connections[trip_id].remove(websocket)
            if not self.active_connections[trip_id]:
                del self.active_connections[trip_id]

    async def broadcast(self, message: dict, trip_id: str):
        if trip_id in self.active_connections:
            for connection in self.active_connections[trip_id]:
                await connection.send_json(message)

manager = ConnectionManager()


# ==========================================
# LIGHTWEIGHT SIMULATION (MVP BYPASS)
# ==========================================
def run_lightweight_simulation(members, destinations):
    """
    MVP Bypass: Synchronous fallback for Render.
    Calculates the average group budget and scores the closest destinations.
    """
    total_budget = 0
    valid_counts = 0
    for m in members:
        b = m.get("constraints", {}).get("budget_max")
        if b:
            try:
                total_budget += float(b)
                valid_counts += 1
            except ValueError:
                pass
            
    avg_budget = total_budget / valid_counts if valid_counts > 0 else 1000 
    target_cost_index = max(1, min(10, avg_budget / 200)) 
    
    scored_dests = []
    for d in destinations:
        # Using exact schema key: "cost_index"
        raw_cost = d.get("cost_index", 5.0) 
        try:
            cost = float(raw_cost)
        except ValueError:
            cost = 5.0
            
        # Calculate distance from ideal budget index
        dist = abs(cost - target_cost_index)
        
        # Factor in a baseline vibe score since your schema has vibes
        vibe_bonus = 0
        vibes = d.get("vibes", {})
        if vibes:
            # Just a simple average of the destination's vibe scores to add some variance
            vibe_bonus = sum(vibes.values()) / max(len(vibes), 1) * 5 

        score = max(0, 100 - (dist * 10)) + vibe_bonus
        scored_dests.append((d, score))
        
    scored_dests.sort(key=lambda x: x[1], reverse=True)
    
    top_3 = []
    for dest, score in scored_dests[:3]:
        # Using exact schema key: "city_name"
        top_3.append({
            "destination": dest.get("city_name", "Unknown Destination"),
            "cost_index": dest.get("cost_index", 5),
            "average_vibe_score": 0.85,
            "score": round(score + random.uniform(-2, 2), 1),
            "rationale": "Selected via Cloud Optimization. High match to group constraints."
        })
        
    return top_3


# ==========================================
# CORE API ENDPOINTS
# ==========================================
@app.post("/trips/", response_model=dict)
def create_trip(trip: TripCreate):
    trip_data = {
        "trip_name": trip.trip_name,
        "host_id": trip.host_id,
        "status": "Pending",
        "members": [{"user_id": trip.host_id, "constraints": {}}], 
        "ai_recommendations": [],
        "final_decision": None,
        "messages": [
            {"role": "assistant", "content": f"Trip '{trip.trip_name}' created! Tell me about your budget, dates, and what kind of vibe you are looking for."}
        ]
    }
    result = db.trips.insert_one(trip_data)
    return {"message": "Trip created successfully", "trip_id": str(result.inserted_id)}


def _background_intent_extraction(trip_id: str, user_id: str, message: str):
    print(f"\n--- AI EXTRACTION FOR USER {user_id} ---")
    try:
        extracted_json = extract_constraints(message)
        print(f"Extracted: {extracted_json}")

        if extracted_json and any([
            extracted_json.get("budget_max") is not None,
            extracted_json.get("dates") is not None,
            extracted_json.get("vibes_preferred") is not None
        ]):
            db.trips.update_one(
                {"_id": ObjectId(trip_id), "members.user_id": user_id},
                {"$set": {"members.$.constraints": extracted_json}}
            )
            print("Constraints saved.")

        # Auto-generate destinations for any cities mentioned
        try:
            from ai.destination_generator import process_message_for_destinations
            newly_added = process_message_for_destinations(message, db)
            if newly_added:
                print(f"[DestGen] Auto-added destinations: {newly_added}")
        except Exception as dg_err:
            print(f"[DestGen] Skipped: {dg_err}")

    except Exception as e:
        print(f"BACKGROUND ERROR: {e}")
    print("-------------------------------------------\n")


@app.get("/trips/{trip_id}/messages")
def get_trip_messages(trip_id: str):
    try:
        trip = db.trips.find_one({"_id": ObjectId(trip_id)})
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid Trip ID")
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
    return trip.get("messages", [])


@app.websocket("/ws/trips/{trip_id}/chat/{user_id}/{user_name}")
async def websocket_chat_endpoint(websocket: WebSocket, trip_id: str, user_id: str, user_name: str):
    await manager.connect(websocket, trip_id)
    try:
        while True:
            data = await websocket.receive_text()
            new_message = {
                "role": "user", 
                "user_id": user_id, 
                "user_name": user_name,     
                "message": data,            
                "content": f"{data}"        
            }
            db.trips.update_one(
                {"_id": ObjectId(trip_id)},
                {"$push": {"messages": new_message}}
            )
            await manager.broadcast(new_message, trip_id)
            asyncio.create_task(
                asyncio.to_thread(_background_intent_extraction, trip_id, user_id, data)
            )
    except WebSocketDisconnect:
        manager.disconnect(websocket, trip_id)


def _run_negotiation_task(trip_id: str):
    trip = db.trips.find_one({"_id": ObjectId(trip_id)})
    members = trip.get('members', [])

    # ── Check if city-specific places were generated ───────────
    from ai.destination_generator import extract_city_from_chat
    messages = trip.get("messages", [])
    user_texts = [m.get("message", "") for m in messages if m.get("role") == "user"]
    all_texts = user_texts + [trip.get("trip_name", "")]
    detected_cities = extract_city_from_chat([t for t in all_texts if t.strip()])

    city_places_count = 0
    tag = None
    if detected_cities:
        # Try exact tag match first, then any generated places
        tag = ", ".join(detected_cities)
        city_places_count = db.destinations.count_documents({"_generated_for": tag})
        if city_places_count == 0:
            # Try matching any generated places that contain any of the detected cities
            for city in detected_cities:
                count = db.destinations.count_documents(
                    {"_generated_for": {"$regex": city, "$options": "i"}}
                )
                if count >= 10:
                    tag = db.destinations.find_one(
                        {"_generated_for": {"$regex": city, "$options": "i"}}
                    ).get("_generated_for")
                    city_places_count = count
                    break

    if city_places_count >= 10:
        print(f"[Negotiation] Using {city_places_count} AI-generated places for {tag}")
        base_cursor = db.destinations.find({"_generated_for": tag})
    else:
        print(f"[Negotiation] No city places found, using seeded global destinations")
        base_cursor = db.destinations.find({"_generated_for": {"$exists": False}})

    # ── AI Semantic Pre-Filter ─────────────────────────────────
    from ai.pipeline import run_ai_pipeline_safe
    ai_results = run_ai_pipeline_safe(trip_id, db, top_k=5)

    if ai_results:
        candidate_names = {r["destination"] for r in ai_results}
        print(f"[AI Pipeline] Reduced to {len(candidate_names)} candidates: {candidate_names}")
        db.trips.update_one(
            {"_id": ObjectId(trip_id)},
            {"$set": {"ai_prefilter_results": ai_results}}
        )
        # Filter from the correct pool (city or global)
        all_pool = list(base_cursor)
        destinations_list = [d for d in all_pool
                             if d.get("city_name") in candidate_names]
        # If filter returns nothing, use full pool
        if not destinations_list:
            destinations_list = all_pool
    else:
        print("[AI Pipeline] Fallback -> full destination pool")
        destinations_list = list(base_cursor)
    # ──────────────────────────────────────────────────────────

    try:
        if os.environ.get("RENDER"):
            print("Cloud mode: running lightweight simulation...")
            top_3_recommendations = run_lightweight_simulation(members, destinations_list)
        else:
            print("Local mode: running MARL engine...")
            from marl_bridge import run_marl_simulation
            top_3_recommendations = run_marl_simulation(members, iter(destinations_list))

        db.trips.update_one(
            {"_id": ObjectId(trip_id)},
            {"$set": {"ai_recommendations": top_3_recommendations, "status": "Voting"}}
        )
    except Exception as e:
        print(f"Negotiation Error: {e}")
        db.trips.update_one({"_id": ObjectId(trip_id)}, {"$set": {"status": "Pending"}}) 


@app.get("/trips/{trip_id}/check_destinations")
def check_destinations(trip_id: str):
    try:
        trip = db.trips.find_one({"_id": ObjectId(trip_id)})
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid Trip ID")
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")

    from ai.destination_generator import extract_city_from_chat

    messages = trip.get("messages", [])
    user_texts = [m.get("message", "") for m in messages if m.get("role") == "user"]
    all_texts = user_texts + [trip.get("trip_name", "")]

    detected_cities = extract_city_from_chat([t for t in all_texts if t.strip()])

    if not detected_cities:
        return {"needs_city": True, "detected_cities": [], "places_ready": False}

    tag = ", ".join(detected_cities)
    count = db.destinations.count_documents({"_generated_for": tag})
    places_ready = count >= 10

    return {
        "needs_city": False,
        "detected_cities": detected_cities,
        "places_ready": places_ready,
        "places_count": count
    }


@app.post("/trips/{trip_id}/seed_city")
def seed_city_for_trip(trip_id: str, body: dict):
    raw_input = body.get("city", "").strip()
    if not raw_input:
        raise HTTPException(status_code=400, detail="City name is required")

    from ai.destination_generator import seed_city_destinations
    count = seed_city_destinations(raw_input, db)
    if count == 0:
        raise HTTPException(status_code=422,
            detail=f"Could not generate places for '{raw_input}'. Try different city names.")

    return {"message": f"Generated {count} places for: {raw_input}",
            "input": raw_input, "places_count": count}


@app.post("/trips/{trip_id}/negotiate")
def trigger_marl_negotiation(trip_id: str, background_tasks: BackgroundTasks):
    trip = db.trips.find_one({"_id": ObjectId(trip_id)})
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
    if trip.get("status") == "AI_Generating":
        return {"message": "Negotiation already in progress.", "status": "AI_Generating"}
    db.trips.update_one({"_id": ObjectId(trip_id)}, {"$set": {"status": "AI_Generating"}})
    background_tasks.add_task(_run_negotiation_task, trip_id)
    return {"message": "Negotiation Started. Polling required.", "status": "AI_Generating"}


@app.get("/trips/{trip_id}/explain")
def get_trip_explanation(trip_id: str):
    """
    Returns the AI pre-filter explainability results for a trip.
    Frontend uses this to show 'Why was this destination recommended?'
    """
    try:
        trip = db.trips.find_one({"_id": ObjectId(trip_id)})
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid Trip ID")
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")

    ai_prefilter = trip.get("ai_prefilter_results")
    if not ai_prefilter:
        raise HTTPException(
            status_code=404,
            detail="No AI explanation available yet. Trigger negotiation first."
        )
    return {
        "trip_id": trip_id,
        "trip_name": trip.get("trip_name"),
        "explanations": ai_prefilter
    }


@app.get("/trips/{trip_id}")
def get_trip_status(trip_id: str):
    trip = db.trips.find_one({"_id": ObjectId(trip_id)})
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
    trip["_id"] = str(trip["_id"]) 
    return trip


@app.post("/trips/{trip_id}/vote")
def submit_trip_vote(trip_id: str, vote: VoteSubmit):
    trip = db.trips.find_one({"_id": ObjectId(trip_id)})
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    db.trips.update_one(
        {"_id": ObjectId(trip_id)},
        {"$push": {"votes": vote.dict()}}
    )
    return {"message": "Vote recorded.", "status": "Voting"}


@app.get("/users/{user_id}/trips")
def get_user_trips(user_id: str):
    cursor = db.trips.find({
        "$or": [{"host_id": user_id}, {"members.user_id": user_id}]
    })
    trips_list = []
    for trip in cursor:
        trip["_id"] = str(trip["_id"]) 
        trips_list.append(trip)
    return trips_list 


@app.post("/trips/{trip_id}/join")
def join_trip(trip_id: str, user_data: dict):
    try:
        trip_oid = ObjectId(trip_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid Trip Invite Code format.")

    trip = db.trips.find_one({"_id": trip_oid})
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found.")

    user_id = user_data.get("user_id")
    if trip.get("host_id") == user_id or any(m.get("user_id") == user_id for m in trip.get("members", [])):
        return {"message": "User is already in this trip", "trip_id": trip_id}

    db.trips.update_one(
        {"_id": trip_oid},
        {"$push": {"members": {"user_id": user_id, "constraints": {}}}}
    )
    return {"message": "Successfully joined the trip!", "trip_id": trip_id}

# --- VOTING ALGORITHM ---
def calculate_rcv_winner(votes_list):
    if not votes_list:
        return None
    ballots = []
    for vote in votes_list:
        sorted_destinations = sorted(vote['rankings'].keys(), key=lambda dest: vote['rankings'][dest])
        ballots.append(sorted_destinations)
    
    while True:
        first_choices = {}
        for ballot in ballots:
            if ballot: 
                top_choice = ballot[0]
                first_choices[top_choice] = first_choices.get(top_choice, 0) + 1
        if not first_choices:
            return None 
        total_active_votes = sum(first_choices.values())
        for dest, count in first_choices.items():
            if count > total_active_votes / 2:
                return dest 
        lowest_dest = min(first_choices, key=first_choices.get)
        for ballot in ballots:
            if lowest_dest in ballot:
                ballot.remove(lowest_dest)

@app.post("/trips/{trip_id}/reset")
def reset_trip_to_pending(trip_id: str):
    trip = db.trips.find_one({"_id": ObjectId(trip_id)})
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
    if trip.get("status") not in ("Voting", "AI_Generating"):
        raise HTTPException(status_code=400, detail="Trip can only be reset from Voting or AI_Generating status")
    db.trips.update_one(
        {"_id": ObjectId(trip_id)},
        {"$set": {
            "status": "Pending",
            "ai_recommendations": [],
            "ai_prefilter_results": None
        }}
    )
    return {"message": "Trip reset to discussion phase.", "status": "Pending"}


@app.post("/trips/{trip_id}/declare_winner")
def declare_winner(trip_id: str):
    trip = db.trips.find_one({"_id": ObjectId(trip_id)})
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    all_votes = trip.get("votes", [])
    if not all_votes:
        raise HTTPException(status_code=400, detail="No votes have been cast yet!")
        
    current_winner = calculate_rcv_winner(all_votes)
    
    db.trips.update_one(
        {"_id": ObjectId(trip_id)},
        {"$set": {"status": "Completed", "final_decision": current_winner}}
    )
    return {"message": "Voting complete!", "winner": current_winner}