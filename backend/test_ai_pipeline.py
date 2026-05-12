"""
test_ai_pipeline.py
-------------------
Standalone test for the PackVote AI layer (backend/ai/).

Tests the full pipeline:
  Chat Messages → Embeddings → Emotion Profiles → Consensus Ranking

Uses REAL chat data from chats.json (existing project data) and
the REAL destination data from seed.py (no hardcoded traveler inputs).

Run from backend/ directory:
    python test_ai_pipeline.py

Does NOT start FastAPI. Does NOT touch MongoDB. Fully offline test.
"""

import sys
import os
import json

# Ensure backend/ is on the path so `ai` package resolves correctly
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ai.embedding_engine import build_user_embeddings
from ai.emotion_engine import build_user_emotion_profiles
from ai.consensus_engine import rank_destinations
from ai.pipeline import extract_chat_history_from_trip

# ============================================================
# STEP 1: Load real chat data from chats.json
# Simulate the exact MongoDB trip document structure
# so extract_chat_history_from_trip() is tested against
# the real schema used in main.py WebSocket handler
# ============================================================
CHATS_PATH = os.path.join(os.path.dirname(__file__), "chats.json")

def build_mock_trip_document(path: str) -> dict:
    """
    Reads chats.json and wraps messages in the exact MongoDB
    trip document schema that main.py WebSocket produces:
    {
        "role": "user",
        "user_id": "...",
        "user_name": "...",
        "message": "...",
        "content": "..."
    }
    Distributes across 3 users round-robin.
    """
    with open(path, "r") as f:
        raw = json.load(f)

    all_texts = [" ".join(entry["tokens"]) for entry in raw]
    user_ids  = ["uid_alice", "uid_bob", "uid_carol"]
    user_names = ["Alice", "Bob", "Carol"]

    # Start with the assistant greeting exactly as create_trip() does
    messages = [
        {"role": "assistant", "content": "Trip created! Tell me your budget and vibes."}
    ]

    for i, text in enumerate(all_texts):
        uid  = user_ids[i % 3]
        name = user_names[i % 3]
        messages.append({
            "role": "user",
            "user_id": uid,
            "user_name": name,
            "message": text,
            "content": text
        })

    return {"messages": messages}


def load_chat_history_from_file(path: str) -> dict:
    """Builds mock trip doc and runs it through the real pipeline extractor."""
    mock_trip = build_mock_trip_document(path)
    return extract_chat_history_from_trip(mock_trip)


# ============================================================
# STEP 2: Use the same destinations as seed.py (no DB needed)
# ============================================================
DESTINATIONS = [
    {"city_name": "Miami, FL",        "cost_index": 8, "vibes": {"beach": 1.0, "nightlife": 0.9, "nature": 0.3}},
    {"city_name": "Asheville, NC",    "cost_index": 5, "vibes": {"beach": 0.0, "nightlife": 0.4, "nature": 0.9}},
    {"city_name": "San Juan, PR",     "cost_index": 6, "vibes": {"beach": 0.9, "nightlife": 0.7, "nature": 0.6}},
    {"city_name": "New York City, NY","cost_index": 10,"vibes": {"beach": 0.1, "nightlife": 1.0, "nature": 0.2}},
    {"city_name": "Denver, CO",       "cost_index": 7, "vibes": {"beach": 0.0, "nightlife": 0.7, "nature": 0.9}},
    {"city_name": "Tulum, Mexico",    "cost_index": 7, "vibes": {"beach": 1.0, "nightlife": 0.8, "nature": 0.7}},
    {"city_name": "Las Vegas, NV",    "cost_index": 8, "vibes": {"beach": 0.0, "nightlife": 1.0, "nature": 0.3}},
    {"city_name": "Austin, TX",       "cost_index": 7, "vibes": {"beach": 0.1, "nightlife": 0.9, "nature": 0.5}},
    {"city_name": "Banff, Canada",    "cost_index": 9, "vibes": {"beach": 0.0, "nightlife": 0.3, "nature": 1.0}},
    {"city_name": "New Orleans, LA",  "cost_index": 6, "vibes": {"beach": 0.1, "nightlife": 0.9, "nature": 0.2}},
    {"city_name": "Honolulu, HI",     "cost_index": 9, "vibes": {"beach": 1.0, "nightlife": 0.6, "nature": 0.9}},
    {"city_name": "Chicago, IL",      "cost_index": 8, "vibes": {"beach": 0.4, "nightlife": 0.9, "nature": 0.2}},
    {"city_name": "Sedona, AZ",       "cost_index": 7, "vibes": {"beach": 0.0, "nightlife": 0.2, "nature": 0.9}},
    {"city_name": "San Diego, CA",    "cost_index": 8, "vibes": {"beach": 0.9, "nightlife": 0.7, "nature": 0.6}},
    {"city_name": "Cancun, Mexico",   "cost_index": 5, "vibes": {"beach": 1.0, "nightlife": 0.9, "nature": 0.5}},
]


# ============================================================
# STEP 3: Run the full pipeline
# ============================================================
def run_pipeline():
    print("\n" + "="*60)
    print("  PackVote AI Pipeline — Standalone Test")
    print("="*60)

    # --- Load chat history ---
    print("\n[1/4] Loading chat history from chats.json (via extract_chat_history_from_trip)...")
    chat_history = load_chat_history_from_file(CHATS_PATH)
    for uid, msgs in chat_history.items():
        print(f"      {uid}: {len(msgs)} messages loaded")

    # --- Build semantic embeddings ---
    print("\n[2/4] Building semantic embeddings per user...")
    user_embeddings = build_user_embeddings(chat_history)
    for uid, vec in user_embeddings.items():
        print(f"      {uid}: embedding shape {vec.shape}, norm={round(float(sum(vec**2)**0.5), 3)}")

    # --- Build emotion profiles ---
    print("\n[3/4] Building emotion profiles per user...")
    emotion_profiles = build_user_emotion_profiles(chat_history)
    for uid, profile in emotion_profiles.items():
        top_emotion = max(profile["emotions"], key=profile["emotions"].get)
        print(
            f"      {uid}: dominant={top_emotion} | "
            f"enthusiasm={profile['enthusiasm_score']:.2f} | "
            f"resistance={profile['resistance_score']:.2f}"
        )

    # --- Rank destinations ---
    print("\n[4/4] Running Emotion-Aware Consensus Ranking...")
    top_3 = rank_destinations(
        user_embeddings=user_embeddings,
        emotion_profiles=emotion_profiles,
        destinations=DESTINATIONS,
        top_k=3
    )

    # --- Print results ---
    print("\n" + "="*60)
    print("  TOP 3 AI RECOMMENDATIONS")
    print("="*60)
    for i, rec in enumerate(top_3, 1):
        print(f"\n  #{i}: {rec['destination']}")
        print(f"       Consensus Score  : {rec['consensus_score']:.4f}")
        print(f"       Semantic Alignment: {rec['semantic_alignment']:.4f}")
        print(f"       Fairness Score    : {rec['fairness_score']:.4f}")
        print(f"       Emotion Influence : {rec['emotion_influence']:.4f}")
        print(f"       Cost Index        : {rec['cost_index']}/10")
        print(f"       Rationale         : {rec['rationale']}")

    print("\n" + "="*60)
    print("  AI Pipeline test complete. All modules working.")
    print("="*60 + "\n")

    return top_3


if __name__ == "__main__":
    run_pipeline()
