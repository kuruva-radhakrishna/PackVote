"""
destination_generator.py
------------------------
When a city is detected in chat, generates 30 places/destinations
WITHIN or NEAR that city using Gemini — completely replacing the
seeded database for that trip's negotiation.

Flow:
  User says "destination should be in Bangalore"
        ↓
  extract_city_from_chat() → "Bangalore"
        ↓
  generate_places_in_city("Bangalore") → 30 places
        ↓
  Save all 30 to MongoDB destinations (tagged with city)
        ↓
  AI pipeline + MARL use only these 30 places
"""

import json
from typing import Optional
from google import genai
from google.genai import types
import os
from dotenv import load_dotenv

load_dotenv()

_gemini_key = os.getenv("GEMINI_API_KEY")
if _gemini_key:
    os.environ["GOOGLE_API_KEY"] = _gemini_key

try:
    _client = genai.Client()
except Exception as e:
    print(f"[DestGen] Gemini client failed: {e}")
    _client = None


PLACES_PROMPT = """
You are a travel data API. Given a city name, generate exactly 30 diverse
places/destinations that people can visit IN or NEAR that city for a day trip
or short trip.

Include a mix of:
- Nature spots (parks, hills, lakes, forests)
- Cultural/heritage sites
- Relaxing spots (cafes, gardens, resorts)
- Adventure spots
- Popular tourist areas
- Hidden gems / local favorites

Return ONLY a valid JSON array of 30 objects with this exact schema:
[
  {
    "city_name": "<Place Name, City>",
    "cost_index": <integer 1-10, 1=free/very cheap, 10=very expensive>,
    "coordinates": {"lat": <float>, "lon": <float>},
    "vibes": {
      "beach": <float 0.0-1.0>,
      "nightlife": <float 0.0-1.0>,
      "nature": <float 0.0-1.0>,
      "relaxing": <float 0.0-1.0>
    }
  },
  ...
]

Rules:
- city_name format: "Place Name, CityName" e.g. "Cubbon Park, Bangalore"
- cost_index: 1-2 for free/public parks, 3-4 for budget, 5-6 for mid, 7-10 for luxury
- coordinates must be accurate real-world lat/lon for that specific place
- vibes must reflect the actual character of the place
- Include variety: some cheap, some expensive, some nature, some urban
- No duplicates
"""


def generate_places_in_city(user_input: str) -> list:
    """
    Takes raw user input like "Bangalore, Coorg and Ooty" or "goa or manali"
    and generates 30 places. Gemini figures out the cities from the input.
    """
    if not _client or not user_input:
        return []

    print(f"[DestGen] Generating 30 places for: {user_input}")
    try:
        response = _client.models.generate_content(
            model="gemini-2.5-flash",
            contents=f"Generate 30 diverse places to visit for this travel request: {user_input}",
            config=types.GenerateContentConfig(
                system_instruction=PLACES_PROMPT,
                response_mime_type="application/json",
                temperature=0.3
            )
        )
        places = json.loads(response.text)

        if not isinstance(places, list):
            return []

        valid = []
        for p in places:
            if not all(k in p for k in ["city_name", "cost_index", "coordinates", "vibes"]):
                continue
            p["cost_index"] = max(1, min(10, int(p["cost_index"])))
            for vibe in ["beach", "nightlife", "nature", "relaxing"]:
                p["vibes"][vibe] = max(0.0, min(1.0, float(p["vibes"].get(vibe, 0.3))))
            p["_generated_for"] = user_input.strip()
            valid.append(p)

        print(f"[DestGen] Generated {len(valid)} places")
        return valid

    except Exception as e:
        print(f"[DestGen] Failed: {e}")
        return []


def extract_city_from_chat(messages: list) -> list:
    """
    Scans all chat messages to find ALL cities the group wants to visit.
    Returns a list of city names (may be empty).
    Handles typos, multiple cities, and ambiguous mentions.
    """
    if not _client or not messages:
        return []

    combined = " | ".join(messages[:20])

    try:
        response = _client.models.generate_content(
            model="gemini-2.5-flash",
            contents=combined,
            config=types.GenerateContentConfig(
                system_instruction="""
                Read these travel chat messages and extract ALL cities or regions
                the group wants to visit.

                Return ONLY a JSON object:
                {"cities": ["City1", "City2"] or []}

                Rules:
                - Return ALL cities mentioned as travel destinations
                - Fix typos ("banglore" -> "Bangalore", "goa" -> "Goa")
                - Capitalize properly
                - If no specific city is mentioned, return {"cities": []}
                - Do NOT include countries or continents, only specific cities/regions
                - Examples:
                  "destination in banglore" -> {"cities": ["Bangalore"]}
                  "Goa or Manali?" -> {"cities": ["Goa", "Manali"]}
                  "beach vibes" -> {"cities": []}
                  "either Coorg or Ooty" -> {"cities": ["Coorg", "Ooty"]}
                  "trip to Paris or Rome" -> {"cities": ["Paris", "Rome"]}
                """,
                response_mime_type="application/json",
                temperature=0.0
            )
        )
        result = json.loads(response.text)
        cities = result.get("cities", [])
        cities = [c for c in cities if isinstance(c, str) and len(c) > 1]
        if cities:
            print(f"[DestGen] Detected cities from chat: {cities}")
        return cities
    except Exception as e:
        print(f"[DestGen] City extraction failed: {e}")
        return []


def seed_city_destinations(user_input: str, db) -> int:
    """
    Takes raw user input (e.g. "Bangalore, Coorg and Ooty") and
    generates 30 places across all mentioned cities using Gemini.
    Gemini figures out the cities from the raw input.
    """
    if not user_input or not user_input.strip():
        return 0

    tag = user_input.strip()

    # Remove old generated places for this input
    db.destinations.delete_many({"_generated_for": tag})

    places = generate_places_in_city(user_input.strip())
    if not places:
        return 0

    db.destinations.insert_many(places)
    print(f"[DestGen] Saved {len(places)} places for '{tag}' to MongoDB")
    return len(places)


def process_message_for_destinations(message: str, db) -> list:
    """
    Called from background NLP thread per message.
    Lightweight — only extracts city name, does NOT generate 30 places here.
    Full generation happens at negotiate time via check_destinations.
    Returns list of city names detected.
    """
    if not _client:
        return []
    try:
        response = _client.models.generate_content(
            model="gemini-2.5-flash",
            contents=message,
            config=types.GenerateContentConfig(
                system_instruction="""
                Extract city/place names from this travel message.
                Return ONLY a JSON array of strings. If none, return [].
                Fix typos. Examples:
                "destination in banglore" -> ["Bangalore"]
                "budget is 1000" -> []
                """,
                response_mime_type="application/json",
                temperature=0.0
            )
        )
        cities = json.loads(response.text)
        return [c for c in cities if isinstance(c, str) and len(c) > 1]
    except Exception:
        return []
