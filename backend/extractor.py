import os
import json
import requests
from google import genai
from google.genai import types
from dotenv import load_dotenv

# Load environment variables (Make sure GEMINI_API_KEY is in your .env)
load_dotenv()

# Force use of GEMINI_API_KEY from .env, overriding any system GOOGLE_API_KEY
_gemini_key = os.getenv("GEMINI_API_KEY")
if _gemini_key:
    os.environ["GOOGLE_API_KEY"] = _gemini_key

# --- CONFIGURATION ---
# 1. Your active Ngrok URL for the Colab Llama-3 Model
COLAB_API_URL = "https://bonus-spinout-smokiness.ngrok-free.dev/extract"

# 2. Initialize Gemini Client for Fallback
try:
    client = genai.Client()
except Exception as e:
    print(f"⚠️ Warning: Gemini Client failed to initialize. Check GEMINI_API_KEY in .env. {e}")
    client = None


def extract_constraints(user_message: str, current_constraints: dict = None) -> dict:
    """Attempts to use Custom Colab AI. Falls back to Gemini if asleep."""
    print(f"\n[Extractor] Analyzing message: '{user_message}'")
    
    # ==========================================
    # ATTEMPT 1: CUSTOM COLAB AI (Llama-3)
    # ==========================================
    try:
        print("[Extractor] Attempting to reach Colab Custom AI...")
        # A 5-second timeout ensures the app doesn't hang if Colab is frozen
        response = requests.post(COLAB_API_URL, json={"text": user_message}, timeout=5)
        
        # If Ngrok is offline, it returns an HTML error page, not JSON!
        if response.status_code == 200 and "html" not in response.text.lower():
            print("[Extractor] Colab AI successfully extracted constraints!")
            # Return dictionary directly
            return response.json()
        else:
            print("[Extractor] Colab Ngrok tunnel is asleep or returned an error.")
            
    except requests.exceptions.RequestException as e:
        print(f"[Extractor] ⚠️ Failed to connect to Colab: {e}")

    # ==========================================
    # ATTEMPT 2: GEMINI FALLBACK
    # ==========================================
    if not client:
        print("[Extractor] Gemini client not configured. Using empty constraints.")
        return _empty_constraints()

    print("[Extractor] Initiating Gemini Fallback Engine...")
    try:
        # Format the current state for the AI
        context = f"CURRENT USER CONSTRAINTS: {json.dumps(current_constraints)}\n" if current_constraints else "CURRENT USER CONSTRAINTS: None\n"
        
        system_instruction = f"""
        You are a strict data-entry clerk for a travel application.
        Your ONLY job is to read unstructured conversational text from a user and update their travel constraints.
        
        {context}
        
        RULES:
        1. If the user mentions a new budget, overwrite the old 'budget_max'.
        2. If the user mentions new dates, overwrite the old 'dates'.
        3. If the user mentions vibes, update the 'vibes_preferred' dictionary.
        4. If the user DOES NOT mention a specific field, KEEP the value exactly as it is in the CURRENT USER CONSTRAINTS.
        
        Extract the following fields into a strict JSON object: "budget_max" (int), "dates" (str), and "vibes_preferred" (dict of floats 0.0-1.0).
        """

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=user_message,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                temperature=0.0 # Deterministic
            )
        )
        
        print("[Extractor] Gemini successfully extracted constraints!")
        # Convert Gemini's JSON string response into a dictionary to match the Colab format!
        return json.loads(response.text)
        
    except Exception as e:
        print(f"[Extractor] ❌ Gemini Fallback failed: {e}")
        return _empty_constraints()

def _empty_constraints() -> dict:
    """Graceful fallback if absolutely everything fails."""
    return {
        "budget_max": None,
        "dates": None,
        "vibes_preferred": {"beach": 0.5, "nightlife": 0.5, "nature": 0.5, "relaxing": 0.5}
    }