"""
validate_e2e.py
---------------
End-to-end validation of the full PackVote AI pipeline.

Tests 3 real-world group scenarios:
  1. Low Conflict  — beach/nightlife/luxury alignment
  2. High Conflict — budget hiking vs luxury nightlife
  3. Neutral       — open to anything

For each scenario:
  - Builds a mock MongoDB trip document (exact real schema)
  - Runs the full AI pipeline (embeddings → emotions → consensus)
  - Prints ranked recommendations + explainability metrics
  - Verifies ai_prefilter_results structure is correct

Run from backend/:
    python validate_e2e.py
"""

import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ai.embedding_engine import build_user_embeddings
from ai.emotion_engine import build_user_emotion_profiles
from ai.consensus_engine import rank_destinations
from ai.pipeline import extract_chat_history_from_trip

# ── Destinations (mirrors seed.py exactly) ────────────────────────────────────
DESTINATIONS = [
    {"city_name": "Miami, FL",         "cost_index": 8,  "vibes": {"beach": 1.0, "nightlife": 0.9, "nature": 0.3, "relaxing": 0.5}},
    {"city_name": "Asheville, NC",     "cost_index": 5,  "vibes": {"beach": 0.0, "nightlife": 0.4, "nature": 0.9, "relaxing": 0.7}},
    {"city_name": "San Juan, PR",      "cost_index": 6,  "vibes": {"beach": 0.9, "nightlife": 0.7, "nature": 0.6, "relaxing": 0.6}},
    {"city_name": "New York City, NY", "cost_index": 10, "vibes": {"beach": 0.1, "nightlife": 1.0, "nature": 0.2, "relaxing": 0.1}},
    {"city_name": "Denver, CO",        "cost_index": 7,  "vibes": {"beach": 0.0, "nightlife": 0.7, "nature": 0.9, "relaxing": 0.5}},
    {"city_name": "Tulum, Mexico",     "cost_index": 7,  "vibes": {"beach": 1.0, "nightlife": 0.8, "nature": 0.7, "relaxing": 0.8}},
    {"city_name": "Las Vegas, NV",     "cost_index": 8,  "vibes": {"beach": 0.0, "nightlife": 1.0, "nature": 0.3, "relaxing": 0.2}},
    {"city_name": "Austin, TX",        "cost_index": 7,  "vibes": {"beach": 0.1, "nightlife": 0.9, "nature": 0.5, "relaxing": 0.4}},
    {"city_name": "Banff, Canada",     "cost_index": 9,  "vibes": {"beach": 0.0, "nightlife": 0.3, "nature": 1.0, "relaxing": 0.6}},
    {"city_name": "New Orleans, LA",   "cost_index": 6,  "vibes": {"beach": 0.1, "nightlife": 0.9, "nature": 0.2, "relaxing": 0.3}},
    {"city_name": "Honolulu, HI",      "cost_index": 9,  "vibes": {"beach": 1.0, "nightlife": 0.6, "nature": 0.9, "relaxing": 0.9}},
    {"city_name": "Chicago, IL",       "cost_index": 8,  "vibes": {"beach": 0.4, "nightlife": 0.9, "nature": 0.2, "relaxing": 0.3}},
    {"city_name": "Sedona, AZ",        "cost_index": 7,  "vibes": {"beach": 0.0, "nightlife": 0.2, "nature": 0.9, "relaxing": 0.9}},
    {"city_name": "San Diego, CA",     "cost_index": 8,  "vibes": {"beach": 0.9, "nightlife": 0.7, "nature": 0.6, "relaxing": 0.6}},
    {"city_name": "Cancun, Mexico",    "cost_index": 5,  "vibes": {"beach": 1.0, "nightlife": 0.9, "nature": 0.5, "relaxing": 0.6}},
]


# ── Trip document builder (exact main.py WebSocket schema) ────────────────────
def build_trip_doc(user_messages: dict) -> dict:
    """
    user_messages: {user_id: {"name": str, "messages": [str, ...]}}
    Returns a mock MongoDB trip document with the exact schema from main.py.
    """
    messages = [
        {"role": "assistant", "content": "Trip created! Tell me your budget and vibes."}
    ]
    for uid, data in user_messages.items():
        for text in data["messages"]:
            messages.append({
                "role": "user",
                "user_id": uid,
                "user_name": data["name"],
                "message": text,
                "content": text
            })
    return {"messages": messages}


# ── Pipeline runner ───────────────────────────────────────────────────────────
def run_scenario(label: str, user_messages: dict, expected_note: str):
    print("\n" + "=" * 65)
    print(f"  SCENARIO: {label}")
    print(f"  Expected: {expected_note}")
    print("=" * 65)

    # Build mock trip doc and extract chat history
    trip_doc = build_trip_doc(user_messages)
    chat_history = extract_chat_history_from_trip(trip_doc)

    print(f"\n  Users: {len(chat_history)}")
    for uid, msgs in chat_history.items():
        name = user_messages[uid]["name"]
        print(f"    {name} ({uid}): {len(msgs)} messages")

    # Embeddings
    user_embeddings = build_user_embeddings(chat_history)

    # Emotions
    emotion_profiles = build_user_emotion_profiles(chat_history)
    print("\n  Emotion Profiles:")
    for uid, profile in emotion_profiles.items():
        name = user_messages[uid]["name"]
        dominant = max(profile["emotions"], key=profile["emotions"].get)
        print(
            f"    {name}: dominant={dominant} | "
            f"enthusiasm={profile['enthusiasm_score']:.2f} | "
            f"resistance={profile['resistance_score']:.2f}"
        )

    # Consensus ranking
    results = rank_destinations(
        user_embeddings=user_embeddings,
        emotion_profiles=emotion_profiles,
        destinations=DESTINATIONS,
        top_k=5
    )

    # Validate ai_prefilter_results structure
    required_keys = {
        "destination", "cost_index", "consensus_score",
        "semantic_alignment", "fairness_score",
        "emotion_influence", "rationale"
    }
    structure_ok = all(required_keys.issubset(r.keys()) for r in results)

    print(f"\n  ai_prefilter_results structure valid: {structure_ok}")
    print(f"\n  Top {len(results)} Recommendations:")
    print(f"  {'Rank':<5} {'Destination':<22} {'Consensus':>9} {'Alignment':>9} {'Fairness':>9} {'Emotion':>9} {'Cost':>5}")
    print(f"  {'-'*5} {'-'*22} {'-'*9} {'-'*9} {'-'*9} {'-'*9} {'-'*5}")

    for i, rec in enumerate(results, 1):
        print(
            f"  #{i:<4} {rec['destination']:<22} "
            f"{rec['consensus_score']:>9.4f} "
            f"{rec['semantic_alignment']:>9.4f} "
            f"{rec['fairness_score']:>9.4f} "
            f"{rec['emotion_influence']:>9.4f} "
            f"{rec['cost_index']:>5}/10"
        )

    print(f"\n  Rationale for #1:")
    print(f"    {results[0]['rationale']}")

    return results


# ── SCENARIO 1: Low Conflict ──────────────────────────────────────────────────
SCENARIO_1 = {
    "uid_alex": {
        "name": "Alex",
        "messages": [
            "I want a beach vacation with amazing nightlife, budget around 1500",
            "Definitely want luxury resorts and pool parties",
            "Love dancing and clubs, somewhere warm with ocean views",
            "Miami or Cancun would be perfect honestly",
            "I need that beach party energy, nothing too outdoorsy",
        ]
    },
    "uid_sara": {
        "name": "Sara",
        "messages": [
            "Beach vibes all the way! I can spend up to 1200",
            "Nightlife is a must, I want to go out every night",
            "Somewhere tropical with great cocktails and music",
            "I love Tulum or San Juan type of places",
            "Warm weather, beach, parties, that is my ideal trip",
        ]
    },
    "uid_mike": {
        "name": "Mike",
        "messages": [
            "I am down for beach and nightlife, budget is flexible around 1800",
            "Luxury is important to me, I want a nice hotel",
            "Love the idea of a resort with beach access and clubs nearby",
            "Cancun or Miami sounds amazing to me",
            "Party atmosphere is key, beach is a bonus",
        ]
    },
}

# ── SCENARIO 2: High Conflict ─────────────────────────────────────────────────
SCENARIO_2 = {
    "uid_priya": {
        "name": "Priya",
        "messages": [
            "I am on a tight budget, max 400 dollars total",
            "I love hiking and being in nature, mountains are my thing",
            "No clubs or nightlife please, I want peace and quiet",
            "Camping or a cabin in the woods would be perfect",
            "I hate loud places, just want fresh air and trails",
        ]
    },
    "uid_jake": {
        "name": "Jake",
        "messages": [
            "Money is no object, I want the most luxurious trip possible",
            "Nightlife is everything, I want to party hard every night",
            "Five star hotels, bottle service, VIP everything",
            "Vegas or NYC is where I want to go, nothing less",
            "I refuse to go anywhere without a crazy club scene",
        ]
    },
    "uid_nina": {
        "name": "Nina",
        "messages": [
            "I am somewhere in the middle, budget around 800",
            "I like a mix of outdoor activities and some nightlife",
            "Not too extreme either way, just a fun balanced trip",
            "Maybe somewhere with both nature and a decent food scene",
            "I am flexible but prefer not too expensive",
        ]
    },
}

# ── SCENARIO 3: Neutral ───────────────────────────────────────────────────────
SCENARIO_3 = {
    "uid_lee": {
        "name": "Lee",
        "messages": [
            "I am open to anything honestly",
            "Whatever the group decides works for me",
            "No strong preferences, just want to travel somewhere new",
            "Budget is around 1000, flexible on destination",
            "Surprise me, I am easy going about this",
        ]
    },
    "uid_kim": {
        "name": "Kim",
        "messages": [
            "Happy to go wherever, no strong opinions",
            "I just want good food and nice weather",
            "Somewhere I have not been before would be cool",
            "Around 900 budget, open to suggestions",
            "I trust the group to decide",
        ]
    },
    "uid_pat": {
        "name": "Pat",
        "messages": [
            "Totally flexible, any destination sounds fun",
            "I enjoy most things, beach or city both work",
            "Budget around 1100, no hard limits",
            "Just want the group to be happy with the choice",
            "Whatever gets the most votes is fine by me",
        ]
    },
}


# ── Main ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("\n" + "=" * 65)
    print("  PackVote End-to-End Validation")
    print("  Testing 3 group conflict scenarios")
    print("=" * 65)

    r1 = run_scenario(
        "LOW CONFLICT — Beach / Nightlife / Luxury",
        SCENARIO_1,
        "High consensus, high fairness, beach+nightlife destinations"
    )

    r2 = run_scenario(
        "HIGH CONFLICT — Budget Hiking vs Luxury Nightlife",
        SCENARIO_2,
        "Lower consensus, lower fairness, compromise destinations"
    )

    r3 = run_scenario(
        "NEUTRAL — Open to Anything",
        SCENARIO_3,
        "Balanced emotion influence, moderate consensus"
    )

    # ── Cross-scenario comparison ─────────────────────────────────────────────
    print("\n" + "=" * 65)
    print("  CROSS-SCENARIO COMPARISON")
    print("=" * 65)
    print(f"\n  {'Scenario':<35} {'Top Pick':<22} {'Consensus':>9} {'Fairness':>9}")
    print(f"  {'-'*35} {'-'*22} {'-'*9} {'-'*9}")
    for label, results in [
        ("Low Conflict (Beach/Nightlife)", r1),
        ("High Conflict (Hiking vs Vegas)", r2),
        ("Neutral (Open)", r3),
    ]:
        top = results[0]
        print(
            f"  {label:<35} {top['destination']:<22} "
            f"{top['consensus_score']:>9.4f} "
            f"{top['fairness_score']:>9.4f}"
        )

    print("\n  Validation complete.\n")
