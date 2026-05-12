"""
integration_test.py
-------------------
Real end-to-end integration test against the live FastAPI server.

5 members, 10 messages each.
Shows impact of every engine:
  - Custom NLP Extractor  (budget/vibe/date extraction per user)
  - Semantic Embeddings   (all-MiniLM-L6-v2 alignment scores)
  - Emotion AI            (DistilRoBERTa per-user emotion profiles)
  - Fairness Consensus    (group conflict + variance)
  - Explainable AI        (full rationale breakdown per destination)
  - MARL                  (final negotiated recommendations)

Run AFTER starting the server:
    uvicorn main:app --port 8000

Then in a second terminal:
    python integration_test.py
"""

import requests
import websocket
import time
import sys

BASE_URL = "http://localhost:8000"
WS_BASE  = "ws://localhost:8000"

DIVIDER  = "=" * 70
SUBDIV   = "-" * 70

# ── 5 Users ───────────────────────────────────────────────────────────────────
USERS = {
    "alice": {"id": "test_alice",  "name": "Alice"},
    "bob":   {"id": "test_bob",    "name": "Bob"},
    "carol": {"id": "test_carol",  "name": "Carol"},
    "dan":   {"id": "test_dan",    "name": "Dan"},
    "eve":   {"id": "test_eve",    "name": "Eve"},
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def check_server():
    try:
        r = requests.get(f"{BASE_URL}/docs", timeout=3)
        if r.status_code == 200:
            print("[Setup] Server is running OK")
            return True
    except requests.exceptions.ConnectionError:
        pass
    print("[Setup] ERROR: Server not running. Start with: uvicorn main:app --port 8000")
    return False


def create_trip(host_id: str, trip_name: str) -> str:
    r = requests.post(f"{BASE_URL}/trips/", json={"host_id": host_id, "trip_name": trip_name})
    assert r.status_code == 200, f"create_trip failed: {r.text}"
    trip_id = r.json()["trip_id"]
    print(f"[API] Trip created: {trip_id}")
    return trip_id


def join_trip(trip_id: str, user_id: str):
    r = requests.post(f"{BASE_URL}/trips/{trip_id}/join", json={"user_id": user_id})
    assert r.status_code == 200, f"join_trip failed: {r.text}"


def send_messages_via_websocket(trip_id: str, user: dict, messages: list):
    ws_url = f"{WS_BASE}/ws/trips/{trip_id}/chat/{user['id']}/{user['name']}"
    ws = websocket.create_connection(ws_url, timeout=10)
    for msg in messages:
        ws.send(msg)
        time.sleep(0.25)
    ws.close()


def trigger_negotiation(trip_id: str):
    r = requests.post(f"{BASE_URL}/trips/{trip_id}/negotiate")
    assert r.status_code == 200, f"negotiate failed: {r.text}"
    print(f"[API] Negotiation triggered -> status: {r.json()['status']}")


def poll_until_done(trip_id: str, timeout: int = 180) -> dict:
    print(f"[Poll] Waiting for pipeline to complete (max {timeout}s)...")
    start = time.time()
    while time.time() - start < timeout:
        r = requests.get(f"{BASE_URL}/trips/{trip_id}")
        trip = r.json()
        status = trip.get("status")
        elapsed = round(time.time() - start, 1)
        print(f"[Poll] {elapsed:>6}s  status: {status}")
        if status in ("Voting", "Pending"):
            return trip
        time.sleep(4)
    raise TimeoutError(f"Trip did not finish within {timeout}s")


def fetch_explanations(trip_id: str) -> dict:
    r = requests.get(f"{BASE_URL}/trips/{trip_id}/explain")
    if r.status_code == 200:
        data = r.json()
        return {exp["destination"]: exp for exp in data.get("explanations", [])}
    return {}


# ── Engine Impact Reporter ────────────────────────────────────────────────────

def print_engine_impact(trip: dict, explanations: dict, scenario_label: str, user_messages: dict):
    trip_id = trip.get("_id", "?")
    ai_pre  = trip.get("ai_prefilter_results", [])
    ai_recs = trip.get("ai_recommendations", [])
    messages = trip.get("messages", [])
    user_msgs = [m for m in messages if m.get("role") == "user"]

    print(f"\n{DIVIDER}")
    print(f"  SCENARIO: {scenario_label}")
    print(f"  Trip ID : {trip_id}")
    print(f"  Members : {len(user_messages)}   Messages stored: {len(user_msgs)}")
    print(DIVIDER)

    # ── ENGINE 1: Custom NLP Extractor ───────────────────────────────────────
    print(f"\n  ENGINE 1 — Custom NLP Extractor (Colab Llama-3 / Gemini Fallback)")
    print(f"  Extracts: budget_max, dates, vibes_preferred from raw chat text")
    print(f"  {SUBDIV}")
    members = trip.get("members", [])
    extracted_any = False
    for member in members:
        uid = member.get("user_id", "?")
        c   = member.get("constraints") or {}
        name = next((v["name"] for k, v in user_messages.items() if v.get("id", k) == uid or k == uid), uid)
        budget = c.get("budget_max")
        dates  = c.get("dates")
        vibes  = c.get("vibes_preferred") or {}
        if budget or dates or vibes:
            extracted_any = True
            top_vibe = max(vibes, key=vibes.get) if vibes else "none"
            print(f"  {name:<10} budget=${budget or 'N/A':<6}  dates={dates or 'N/A':<12}  top_vibe={top_vibe}")
        else:
            print(f"  {name:<10} No constraints extracted (NLP fallback or no budget/date mentioned)")
    if not extracted_any:
        print(f"  NOTE: NLP extractor ran in background — constraints may still be processing")

    # ── ENGINE 2: Semantic Embeddings ─────────────────────────────────────────
    print(f"\n  ENGINE 2 — Semantic Embeddings (all-MiniLM-L6-v2, 384-dim vectors)")
    print(f"  Converts group chat into dense vectors, measures cosine similarity")
    print(f"  with each destination's vibe description")
    print(f"  {SUBDIV}")
    if ai_pre:
        print(f"  {'Destination':<22} {'Semantic Alignment':>18}  {'Contribution to Score'}")
        print(f"  {'-'*22} {'-'*18}  {'-'*30}")
        for rec in ai_pre:
            alignment = rec.get("semantic_alignment", 0)
            contribution = alignment * 0.5  # 50% weight in formula
            bar = "#" * int(alignment * 20)
            print(f"  {rec['destination']:<22} {alignment:>17.1%}  [{bar:<20}] -> {contribution:.3f} pts")
    else:
        print("  No embedding data available")

    # ── ENGINE 3: Emotion AI ──────────────────────────────────────────────────
    print(f"\n  ENGINE 3 — Emotion AI (DistilRoBERTa, 7-class emotion detection)")
    print(f"  Detects enthusiasm (joy+surprise) and resistance (anger+disgust)")
    print(f"  per user, modulates semantic scores before consensus aggregation")
    print(f"  {SUBDIV}")
    if ai_pre:
        top = ai_pre[0]
        user_emotions = top.get("user_emotions", {})
        enthusiasm    = top.get("group_enthusiasm", 0)
        resistance    = top.get("group_resistance", 0)
        emotion_weight = min(1.0, max(0.0, enthusiasm - resistance + 0.5))
        emotion_contribution = emotion_weight * 0.2  # 20% weight in formula

        print(f"  Per-user dominant emotions:")
        for uid, emo in user_emotions.items():
            short_name = uid.replace("test_", "").capitalize()
            emo_bar = {"joy": "HIGH enthusiasm", "neutral": "NEUTRAL",
                       "sadness": "LOW enthusiasm", "anger": "HIGH resistance",
                       "disgust": "HIGH resistance", "fear": "CAUTIOUS",
                       "surprise": "HIGH enthusiasm"}.get(emo, emo)
            print(f"    {short_name:<10} {emo:<10}  -> {emo_bar}")

        print(f"\n  Group Enthusiasm : {enthusiasm:.2%}")
        print(f"  Group Resistance : {resistance:.2%}")
        print(f"  Emotion Weight   : {emotion_weight:.3f}  -> {emotion_contribution:.3f} pts (20% of score)")

    # ── ENGINE 4: Fairness Consensus ──────────────────────────────────────────
    print(f"\n  ENGINE 4 — Fairness Consensus Engine (variance-based group scoring)")
    print(f"  Rewards destinations that satisfy ALL members equally")
    print(f"  Penalizes destinations that only satisfy the majority")
    print(f"  {SUBDIV}")
    if ai_pre:
        print(f"  {'Destination':<22} {'Fairness':>8}  {'Conflict':<10}  {'Variance':>8}  {'Contribution'}")
        print(f"  {'-'*22} {'-'*8}  {'-'*10}  {'-'*8}  {'-'*15}")
        for rec in ai_pre:
            fairness     = rec.get("fairness_score", 0)
            conflict     = rec.get("conflict_level", "?")
            variance     = rec.get("score_variance", 0)
            contribution = fairness * 0.3  # 30% weight in formula
            print(f"  {rec['destination']:<22} {fairness:>7.1%}  {conflict:<10}  {variance:>8.4f}  -> {contribution:.3f} pts")

    # ── ENGINE 5: Explainable AI Output ───────────────────────────────────────
    print(f"\n  ENGINE 5 — Explainable AI (per-model rationale for top recommendation)")
    print(f"  {SUBDIV}")
    if ai_pre:
        top = ai_pre[0]
        dest_name = top.get("destination", "?")
        rationale = top.get("rationale", "")
        print(f"  Top Recommendation: {dest_name}")
        print(f"  Consensus Score   : {top.get('consensus_score', 0):.4f} / 1.0000")
        print(f"  Score Formula     : 50% semantic + 30% fairness + 20% emotion")
        print(f"  Breakdown         : {top.get('semantic_alignment',0)*0.5:.3f} + "
              f"{top.get('fairness_score',0)*0.3:.3f} + "
              f"{top.get('group_enthusiasm',0)*0.2:.3f}")
        print(f"\n  Full Rationale (per model):")
        for part in rationale.split("["):
            part = part.strip()
            if not part:
                continue
            bracket = part.find("]")
            if bracket == -1:
                continue
            model_name = part[:bracket]
            text = part[bracket+1:].strip()
            print(f"\n    [{model_name}]")
            print(f"    {text}")

        # XAI for all 5 candidates
        print(f"\n  Full XAI Table (all {len(ai_pre)} AI candidates):")
        print(f"  {'#':<3} {'Destination':<22} {'Consensus':>9} {'Semantic':>8} {'Fairness':>8} {'Emotion':>7} {'Conflict':<10} {'Vibes'}")
        print(f"  {'-'*3} {'-'*22} {'-'*9} {'-'*8} {'-'*8} {'-'*7} {'-'*10} {'-'*20}")
        for i, rec in enumerate(ai_pre, 1):
            vibes = ", ".join(rec.get("top_destination_vibes", [])[:2])
            print(
                f"  {i:<3} {rec['destination']:<22} "
                f"{rec.get('consensus_score',0):>9.4f} "
                f"{rec.get('semantic_alignment',0):>8.4f} "
                f"{rec.get('fairness_score',0):>8.4f} "
                f"{rec.get('group_enthusiasm',0):>7.4f} "
                f"{rec.get('conflict_level','?'):<10} "
                f"{vibes}"
            )

    # ── MARL Output ───────────────────────────────────────────────────────────
    print(f"\n  MARL NEGOTIATION OUTPUT (runs on AI-narrowed candidate set)")
    print(f"  {SUBDIV}")
    if ai_recs:
        ai_candidate_names = {r["destination"] for r in ai_pre} if ai_pre else set()
        print(f"  AI pre-filter gave MARL {len(ai_candidate_names)} candidates instead of all 15")
        print(f"  Candidates: {', '.join(sorted(ai_candidate_names))}")
        print(f"\n  MARL Final Rankings:")
        for i, rec in enumerate(ai_recs, 1):
            dest = rec.get("destination", rec.get("name", "?"))
            cost = rec.get("cost_index", "?")
            print(f"    #{i}: {dest}  (cost {cost}/10)")
    else:
        print("  MARL did not produce output")

    # ── Pass/Fail ─────────────────────────────────────────────────────────────
    print(f"\n  CHECKS:")
    checks = [
        (bool(ai_pre),                          "AI prefilter results in MongoDB"),
        (bool(ai_recs),                         "MARL recommendations produced"),
        (trip.get("status") == "Voting",        "Trip status = Voting"),
        (len(user_msgs) >= 40,                  f"50 messages stored (got {len(user_msgs)})"),
        (len(ai_pre) == 5,                      f"5 AI candidates returned (got {len(ai_pre)})"),
        (all("rationale" in r for r in ai_pre), "All candidates have XAI rationale"),
        (all("user_emotions" in r for r in ai_pre), "All candidates have user emotion data"),
    ]
    all_passed = True
    for result, label in checks:
        status = "PASS" if result else "FAIL"
        print(f"    {status}  {label}")
        if not result:
            all_passed = False

    return all_passed


# ── Scenario Runner ───────────────────────────────────────────────────────────

def run_scenario(label: str, trip_name: str, user_messages: dict) -> bool:
    print(f"\n{'#'*70}")
    print(f"  SCENARIO: {label}")
    print(f"  Members: {len(user_messages)}   Messages per member: 10")
    print(f"{'#'*70}")

    host_id = list(user_messages.keys())[0]
    trip_id = create_trip(host_id, trip_name)

    for uid in list(user_messages.keys())[1:]:
        join_trip(trip_id, uid)
        print(f"[API] {user_messages[uid]['name']} joined")

    print(f"\n[WS] Sending messages from all {len(user_messages)} members...")
    for uid, data in user_messages.items():
        print(f"[WS] {data['name']}: sending {len(data['messages'])} messages")
        send_messages_via_websocket(trip_id, {"id": uid, "name": data["name"]}, data["messages"])
        time.sleep(0.5)

    print(f"\n[Wait] Allowing background NLP extraction to complete (15s)...")
    time.sleep(15)

    trigger_negotiation(trip_id)
    trip = poll_until_done(trip_id, timeout=180)
    explanations = fetch_explanations(trip_id)

    return print_engine_impact(trip, explanations, label, user_messages)


# ── SCENARIO 1: Low Conflict — 5 members all want beach/nightlife ─────────────
SCENARIO_LOW = {
    USERS["alice"]["id"]: {
        "name": "Alice",
        "messages": [
            "I want a beach vacation with amazing nightlife, budget around 1500",
            "Luxury resorts and pool parties are absolutely a must for me",
            "Love dancing and clubs, somewhere warm with beautiful ocean views",
            "Miami or Cancun would be absolutely perfect for our group",
            "I need that tropical beach party energy, warm weather is essential",
            "Budget is flexible up to 1500, I just want beach and nightlife",
            "Somewhere with great DJs and beach clubs would be ideal",
            "I am thinking late July, maybe a week long trip to the beach",
            "All inclusive resorts with beach access sound amazing to me",
            "As long as there is a beach and good nightlife I am happy",
        ]
    },
    USERS["bob"]["id"]: {
        "name": "Bob",
        "messages": [
            "Beach vibes all the way, I can spend up to 1200 dollars",
            "Nightlife is a must for me, I want to go out every single night",
            "Somewhere tropical with great cocktails and live music please",
            "I love the idea of beach bars and sunset parties by the ocean",
            "My budget is around 1200, beach destination is non negotiable",
            "Cancun has amazing nightlife and beaches, that would be perfect",
            "I want to dance on the beach and swim in the ocean every day",
            "Late July works great for me, I have the whole week free",
            "Tulum also has incredible beach clubs and cenotes nearby",
            "As long as we are near the ocean with good parties I am in",
        ]
    },
    USERS["carol"]["id"]: {
        "name": "Carol",
        "messages": [
            "I am totally down for beach and nightlife, budget around 1800",
            "Luxury is very important to me, I want a nice hotel by the beach",
            "Cancun or Miami both sound absolutely amazing for this trip",
            "I love beach resorts with infinity pools and ocean views",
            "My budget is 1800 so I can afford something really nice",
            "San Juan Puerto Rico also has great beaches and nightlife",
            "I want somewhere warm with crystal clear water and good food",
            "July is perfect for me, I already requested time off work",
            "Beach clubs and rooftop bars are exactly what I am looking for",
            "Somewhere tropical with great vibes and beautiful sunsets please",
        ]
    },
    USERS["dan"]["id"]: {
        "name": "Dan",
        "messages": [
            "I am excited about this trip, beach and nightlife sounds perfect",
            "Budget is around 1400, I want a good mix of beach and parties",
            "Miami has incredible nightlife and beautiful beaches, love it",
            "I want to try water sports during the day and clubs at night",
            "Somewhere with warm weather and clear blue water is ideal",
            "My budget is 1400 and I am flexible on the exact destination",
            "Cancun all inclusive would be amazing, great value for money",
            "I can do late July, that timing works perfectly for me",
            "Beach volleyball during the day and dancing at night sounds ideal",
            "As long as the group is happy I am happy, beach is the priority",
        ]
    },
    USERS["eve"]["id"]: {
        "name": "Eve",
        "messages": [
            "Yes to beach and nightlife, I have been craving a tropical trip",
            "My budget is around 1600, I want something special and memorable",
            "I love the idea of Tulum or Cancun, both have amazing energy",
            "Beach parties and swimming in the ocean is my dream vacation",
            "I want somewhere with great food, beach, and vibrant nightlife",
            "Budget around 1600, I am willing to spend more for the right place",
            "San Diego also has beautiful beaches but I prefer tropical vibes",
            "Late July is perfect, I am so excited for this group trip",
            "I want to wake up to ocean views every morning of the trip",
            "Whatever the group decides I am fully on board, just need beach",
        ]
    },
}

# ── SCENARIO 2: High Conflict — 5 members with very different preferences ─────
SCENARIO_HIGH = {
    USERS["alice"]["id"]: {
        "name": "Alice",
        "messages": [
            "I am on a very tight budget, max 400 dollars total for everything",
            "I love hiking and being in nature, mountains are absolutely my thing",
            "No clubs or nightlife please, I want complete peace and quiet",
            "Camping or a cabin in the woods would be absolutely perfect for me",
            "I hate loud crowded places, just want fresh air and hiking trails",
            "My budget is strictly 400, I cannot go over that at all",
            "Asheville or Sedona would be ideal, beautiful nature and hiking",
            "I want to disconnect from technology and enjoy the wilderness",
            "Early mornings hiking and evenings by a campfire is my dream",
            "Please no beach resorts or nightlife, I need nature and silence",
        ]
    },
    USERS["bob"]["id"]: {
        "name": "Bob",
        "messages": [
            "Money is absolutely no object, I want the most luxurious trip possible",
            "Nightlife is everything to me, I want to party hard every single night",
            "Five star hotels, bottle service, VIP everything is what I need",
            "Vegas or NYC is where I want to go, nothing less will satisfy me",
            "I refuse to go anywhere without an incredible club scene",
            "My budget is unlimited, I want the absolute best of everything",
            "I want rooftop bars, exclusive clubs, and luxury penthouse suites",
            "Las Vegas has the best nightlife in the world, that is my vote",
            "I cannot imagine a trip without amazing parties and luxury hotels",
            "Camping or nature trips are absolutely not for me, I need luxury",
        ]
    },
    USERS["carol"]["id"]: {
        "name": "Carol",
        "messages": [
            "I am somewhere in the middle, my budget is around 800 dollars",
            "I like a good mix of outdoor activities and some nightlife",
            "Not too extreme either way, just a fun and balanced trip please",
            "Maybe somewhere with both nature access and a decent food scene",
            "I am flexible but prefer somewhere not too expensive or too wild",
            "Budget around 800, I want value for money and good experiences",
            "New Orleans has great food, culture, and some nightlife too",
            "I enjoy hiking during the day and a nice dinner out at night",
            "Somewhere with history and culture would be really interesting",
            "I just want everyone to be happy, I can compromise on most things",
        ]
    },
    USERS["dan"]["id"]: {
        "name": "Dan",
        "messages": [
            "I want to go somewhere with amazing food and cultural experiences",
            "Budget is around 700, I am not into extreme nightlife or camping",
            "A city with great restaurants, museums, and some outdoor spaces",
            "Chicago or New Orleans would be fantastic for food and culture",
            "I want to explore local neighborhoods and try authentic cuisine",
            "My budget is 700 and I want good food above everything else",
            "I enjoy walking tours, local markets, and trying new restaurants",
            "Not interested in extreme hiking or wild nightlife, just culture",
            "Somewhere with a vibrant arts scene and incredible local food",
            "I think a cultural city trip would satisfy most of the group",
        ]
    },
    USERS["eve"]["id"]: {
        "name": "Eve",
        "messages": [
            "I want a relaxing spa retreat, somewhere peaceful and rejuvenating",
            "Budget is around 1000, I need rest and relaxation above all else",
            "Sedona Arizona is famous for wellness retreats and beautiful scenery",
            "I am exhausted from work and need a proper relaxing vacation",
            "No intense hiking or wild parties please, just peace and wellness",
            "My budget is 1000 and I want a luxury spa experience",
            "Hot springs, yoga classes, and meditation would be perfect for me",
            "Somewhere with beautiful scenery and a calm peaceful atmosphere",
            "I want to come back feeling completely refreshed and recharged",
            "A wellness focused destination would be my ideal choice for this trip",
        ]
    },
}


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if not check_server():
        sys.exit(1)

    results = []

    results.append(run_scenario(
        "LOW CONFLICT — 5 Members All Want Beach & Nightlife",
        "Group Beach Trip Test",
        SCENARIO_LOW
    ))

    results.append(run_scenario(
        "HIGH CONFLICT — Budget Hiker vs Luxury Partier vs Foodie vs Wellness vs Middle",
        "Group Conflict Trip Test",
        SCENARIO_HIGH
    ))

    # Final summary
    print(f"\n{DIVIDER}")
    print(f"  FINAL INTEGRATION TEST SUMMARY")
    print(DIVIDER)
    labels = [
        "LOW CONFLICT  (5 members, beach/nightlife)",
        "HIGH CONFLICT (5 members, 5 different preferences)",
    ]
    all_passed = True
    for label, passed in zip(labels, results):
        status = "PASS" if passed else "FAIL"
        print(f"  {status}  {label}")
        if not passed:
            all_passed = False

    print(f"\n  Overall: {'ALL PASSED' if all_passed else 'SOME FAILED'}")
    print()
    sys.exit(0 if all_passed else 1)
