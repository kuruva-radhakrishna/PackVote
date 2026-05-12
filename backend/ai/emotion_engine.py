"""
emotion_engine.py
-----------------
Detects emotional tone in user messages using the
j-hartmann/emotion-english-distilroberta-base model.

Emotions detected: anger, disgust, fear, joy, neutral, sadness, surprise

Responsibilities:
- Load and cache the emotion classifier (singleton pattern)
- Classify a single message or a batch of messages
- Aggregate per-user emotion profile across their full chat history
- Compute an "enthusiasm score" (joy + surprise) and a "resistance score"
  (anger + disgust) for use in the consensus engine

Does NOT touch: extractor.py, marl_bridge.py, negotiation_env.py
"""

from transformers import pipeline
import numpy as np
from typing import List, Dict

EMOTION_LABELS = ["anger", "disgust", "fear", "joy", "neutral", "sadness", "surprise"]

# --- Singleton pipeline loader ---
_classifier = None

def _get_classifier():
    global _classifier
    if _classifier is None:
        print("[EmotionEngine] Loading DistilRoBERTa emotion classifier...")
        _classifier = pipeline(
            "text-classification",
            model="j-hartmann/emotion-english-distilroberta-base",
            top_k=None,          # Return all emotion scores
            truncation=True,
            max_length=512
        )
        print("[EmotionEngine] Classifier loaded OK.")
    return _classifier


def classify_message(message: str) -> Dict[str, float]:
    """
    Returns a dict of {emotion_label: score} for a single message.
    Scores sum to ~1.0.
    Example: {"joy": 0.72, "neutral": 0.15, "anger": 0.05, ...}
    """
    if not message or not message.strip():
        return {label: 0.0 for label in EMOTION_LABELS}

    classifier = _get_classifier()
    results = classifier(message)[0]  # List of {"label": ..., "score": ...}
    return {item["label"]: round(item["score"], 4) for item in results}


def classify_batch(messages: List[str]) -> List[Dict[str, float]]:
    """Classifies a list of messages. Returns a list of emotion dicts."""
    if not messages:
        return []
    classifier = _get_classifier()
    batch_results = classifier(messages)
    return [
        {item["label"]: round(item["score"], 4) for item in result}
        for result in batch_results
    ]


def aggregate_user_emotions(user_messages: List[str]) -> Dict[str, float]:
    """
    Computes a mean emotion profile for a user across all their messages.
    Returns {emotion_label: mean_score}.
    """
    if not user_messages:
        return {label: 0.0 for label in EMOTION_LABELS}

    batch = classify_batch(user_messages)
    aggregated = {label: 0.0 for label in EMOTION_LABELS}
    for emotion_dict in batch:
        for label in EMOTION_LABELS:
            aggregated[label] += emotion_dict.get(label, 0.0)

    count = len(batch)
    return {label: round(score / count, 4) for label, score in aggregated.items()}


def compute_enthusiasm_score(emotion_profile: Dict[str, float]) -> float:
    """
    Enthusiasm = joy + surprise.
    High enthusiasm → user is excited and open to suggestions.
    Range: 0.0 to 1.0 (clamped)
    """
    return min(1.0, emotion_profile.get("joy", 0.0) + emotion_profile.get("surprise", 0.0))


def compute_resistance_score(emotion_profile: Dict[str, float]) -> float:
    """
    Resistance = anger + disgust.
    High resistance → user is pushing back on current proposals.
    Range: 0.0 to 1.0 (clamped)
    """
    return min(1.0, emotion_profile.get("anger", 0.0) + emotion_profile.get("disgust", 0.0))


def build_user_emotion_profiles(chat_history: Dict[str, List[str]]) -> Dict[str, Dict]:
    """
    Given {user_id: [msg1, msg2, ...]},
    returns {user_id: {emotions, enthusiasm_score, resistance_score}}.

    This is the primary interface for the consensus engine.
    """
    profiles = {}
    for user_id, messages in chat_history.items():
        if not messages:
            continue
        emotion_profile = aggregate_user_emotions(messages)
        profiles[user_id] = {
            "emotions": emotion_profile,
            "enthusiasm_score": compute_enthusiasm_score(emotion_profile),
            "resistance_score": compute_resistance_score(emotion_profile),
        }
    return profiles
