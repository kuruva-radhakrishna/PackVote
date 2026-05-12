"""
pipeline.py
-----------
Production orchestrator for the PackVote AI layer.

Responsibilities:
- Fetch trip data from MongoDB (messages, members, destinations)
- Transform messages into chat_history format for AI engines
- Run the full AI pipeline: embeddings → emotions → consensus ranking
- Return top 3 recommendations in the exact format expected by main.py

This is the ONLY file that touches MongoDB.
All other AI modules remain database-agnostic.

Usage from main.py:
    from ai.pipeline import run_ai_pipeline
    top_3 = run_ai_pipeline(trip_id, db)
"""

from typing import List, Dict, Any
from bson import ObjectId
from .embedding_engine import build_user_embeddings
from .emotion_engine import build_user_emotion_profiles
from .consensus_engine import rank_destinations


def extract_chat_history_from_trip(trip: Dict) -> Dict[str, List[str]]:
    """
    Extracts and groups messages by user_id from a trip document.
    
    Args:
        trip: MongoDB trip document with 'messages' array
        
    Returns:
        {user_id: [message1, message2, ...]}
        
    Filters out:
        - Assistant messages (role != "user")
        - Messages without user_id
        - Empty messages
    """
    messages = trip.get("messages", [])
    chat_history = {}
    
    for msg in messages:
        # Only process user messages (skip assistant greeting)
        if msg.get("role") != "user":
            continue
            
        user_id = msg.get("user_id")
        # Try both 'message' and 'content' keys (schema has both)
        text = msg.get("message") or msg.get("content", "")
        
        if user_id and text.strip():
            chat_history.setdefault(user_id, []).append(text)
    
    return chat_history


def run_ai_pipeline(trip_id: str, db, top_k: int = 5) -> List[Dict[str, Any]]:
    """
    Main orchestration function.
    
    Args:
        trip_id: MongoDB ObjectId string
        db: pymongo database object (from main.py)
        
    Returns:
        List of top 3 destination dicts in the format:
        [
            {
                "destination": "Miami, FL",
                "cost_index": 8,
                "consensus_score": 0.86,
                "semantic_alignment": 0.80,
                "fairness_score": 0.99,
                "emotion_influence": 0.36,
                "rationale": "Semantic alignment: 80%..."
            },
            ...
        ]
        
    Raises:
        ValueError: if trip not found or no messages/destinations
    """
    
    # --- STEP 1: Fetch trip data from MongoDB ---
    print(f"[AI Pipeline] Fetching trip {trip_id} from MongoDB...")
    trip = db.trips.find_one({"_id": ObjectId(trip_id)})
    if not trip:
        raise ValueError(f"Trip {trip_id} not found in database")
    
    # --- STEP 2: Extract chat history ---
    print("[AI Pipeline] Extracting chat history...")
    chat_history = extract_chat_history_from_trip(trip)
    
    if not chat_history:
        raise ValueError(
            f"No user messages found in trip {trip_id}. "
            "Users must chat before AI can generate recommendations."
        )
    
    user_count = len(chat_history)
    total_messages = sum(len(msgs) for msgs in chat_history.values())
    print(f"[AI Pipeline] Found {total_messages} messages from {user_count} user(s)")
    
    # --- STEP 3: Fetch destinations from MongoDB ---
    print("[AI Pipeline] Fetching destinations from MongoDB...")
    destinations_cursor = db.destinations.find({})
    destinations = list(destinations_cursor)
    
    if not destinations:
        raise ValueError(
            "No destinations found in database. "
            "Run seed.py to populate the destinations collection."
        )
    
    print(f"[AI Pipeline] Loaded {len(destinations)} destinations")
    
    # --- STEP 4: Build semantic embeddings ---
    print("[AI Pipeline] Building semantic embeddings...")
    user_embeddings = build_user_embeddings(chat_history)
    
    # --- STEP 5: Build emotion profiles ---
    print("[AI Pipeline] Building emotion profiles...")
    emotion_profiles = build_user_emotion_profiles(chat_history)
    
    # --- STEP 6: Run consensus ranking ---
    print("[AI Pipeline] Running emotion-aware consensus ranking...")
    results = rank_destinations(
        user_embeddings=user_embeddings,
        emotion_profiles=emotion_profiles,
        destinations=destinations,
        top_k=top_k
    )

    print(f"[AI Pipeline] Generated {len(results)} recommendations")
    return results


def run_ai_pipeline_safe(trip_id: str, db, top_k: int = 5) -> List[Dict[str, Any]]:
    """
    Safe wrapper with fallback to empty list on any error.
    Use this in production to prevent crashes.

    Returns empty list [] if pipeline fails for any reason.
    Logs errors but doesn't raise exceptions.
    """
    try:
        return run_ai_pipeline(trip_id, db, top_k=top_k)
    except Exception as e:
        print(f"[AI Pipeline] ERROR: {e}")
        print("[AI Pipeline] Fallback -> full destination set")
        return []
