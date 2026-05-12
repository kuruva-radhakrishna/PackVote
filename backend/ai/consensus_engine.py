"""
consensus_engine.py
-------------------
Combines semantic embeddings + emotion profiles to produce an
emotion-aware group consensus score for each destination.

Pipeline:
  1. Receive user embeddings (from embedding_engine)
  2. Receive user emotion profiles (from emotion_engine)
  3. Receive destination semantic descriptions (embedded on-the-fly)
  4. For each destination:
     a. Compute semantic alignment: cosine_sim(user_embedding, dest_embedding)
     b. Apply emotion weight: high enthusiasm → boost, high resistance → penalize
     c. Aggregate across all users using a fairness-aware group score
        (uses min-max fairness: rewards destinations that satisfy EVERYONE,
         not just the majority)
  5. Return ranked list of destinations with explainable scores

Does NOT touch: extractor.py, marl_bridge.py, negotiation_env.py
Designed to AUGMENT the MARL layer, not replace it.
"""

import numpy as np
from typing import List, Dict, Any, Tuple
from .embedding_engine import embed_single, cosine_similarity
from .emotion_engine import compute_enthusiasm_score, compute_resistance_score


# --- Destination description builder ---
def build_destination_description(destination: Dict) -> str:
    """
    Converts a MongoDB destination document into a natural language
    description for semantic embedding.

    Works with the existing seed.py schema:
    {city_name, cost_index, coordinates, vibes: {beach, nightlife, nature, relaxing}}
    """
    city = destination.get("city_name", "Unknown")
    cost = destination.get("cost_index", 5)
    vibes = destination.get("vibes", {})

    # Build a human-readable vibe string from the top vibes
    vibe_parts = sorted(vibes.items(), key=lambda x: x[1], reverse=True)
    top_vibes = [v for v, score in vibe_parts if score >= 0.5]
    vibe_str = ", ".join(top_vibes) if top_vibes else "general travel"

    cost_label = "budget-friendly" if cost <= 4 else ("mid-range" if cost <= 7 else "luxury")

    return (
        f"{city} is a {cost_label} destination perfect for {vibe_str}. "
        f"Cost index {cost} out of 10."
    )


def _compute_group_consensus_score(
    per_user_scores: List[float],
    emotion_profiles: Dict[str, Dict],
    user_ids: List[str]
) -> float:
    """
    Fairness-aware group aggregation.

    Formula:
      base_score = mean(per_user_scores)
      fairness_bonus = 1 - std(per_user_scores)   [rewards low variance = everyone happy]
      emotion_weight = mean(enthusiasm) - mean(resistance)
      final = 0.5 * base_score + 0.3 * fairness_bonus + 0.2 * emotion_weight

    All values normalized to [0, 1].
    """
    if not per_user_scores:
        return 0.0

    scores_arr = np.array(per_user_scores)
    base_score = float(np.mean(scores_arr))
    # std of 0 = perfect fairness (everyone equally happy)
    fairness_bonus = max(0.0, 1.0 - float(np.std(scores_arr)))

    # Aggregate emotion weights across users
    enthusiasm_vals = [
        emotion_profiles[uid]["enthusiasm_score"]
        for uid in user_ids
        if uid in emotion_profiles
    ]
    resistance_vals = [
        emotion_profiles[uid]["resistance_score"]
        for uid in user_ids
        if uid in emotion_profiles
    ]

    mean_enthusiasm = float(np.mean(enthusiasm_vals)) if enthusiasm_vals else 0.5
    mean_resistance = float(np.mean(resistance_vals)) if resistance_vals else 0.0
    emotion_weight = max(0.0, min(1.0, mean_enthusiasm - mean_resistance + 0.5))

    final_score = (0.5 * base_score) + (0.3 * fairness_bonus) + (0.2 * emotion_weight)
    return round(min(1.0, max(0.0, final_score)), 4)


def _build_explainability(
    city_name: str,
    cost: int,
    vibes: Dict[str, float],
    mean_alignment: float,
    fairness: float,
    per_user_scores: List[float],
    emotion_profiles: Dict[str, Dict],
    user_ids: List[str],
    consensus_score: float,
) -> Dict[str, Any]:
    """
    Builds a rich, human-readable explainability block for a destination.
    Returns a dict with both structured data and a natural language rationale.
    """
    # --- Top vibes of this destination ---
    top_vibes = sorted(
        [(v, s) for v, s in vibes.items() if s >= 0.5],
        key=lambda x: x[1], reverse=True
    )
    top_vibe_names = [v for v, _ in top_vibes]

    # --- Group emotion summary ---
    mean_enthusiasm = round(float(np.mean([
        emotion_profiles[uid]["enthusiasm_score"]
        for uid in user_ids if uid in emotion_profiles
    ] or [0.5])), 4)
    mean_resistance = round(float(np.mean([
        emotion_profiles[uid]["resistance_score"]
        for uid in user_ids if uid in emotion_profiles
    ] or [0.0])), 4)

    # --- Dominant emotion per user ---
    user_dominant_emotions = {
        uid: max(emotion_profiles[uid]["emotions"], key=emotion_profiles[uid]["emotions"].get)
        for uid in user_ids if uid in emotion_profiles
    }
    emotion_summary = ", ".join(
        f"{uid.split('_')[-1]}:{emo}" for uid, emo in user_dominant_emotions.items()
    )

    # --- Conflict level (recalibrated for cosine similarity score range) ---
    # Cosine scores cluster in 0.75-0.95, so std naturally stays small
    # Thresholds are calibrated to this range
    score_std = float(np.std(per_user_scores))
    if score_std < 0.01:
        conflict_level = "very low"
    elif score_std < 0.03:
        conflict_level = "low"
    elif score_std < 0.06:
        conflict_level = "moderate"
    else:
        conflict_level = "high"

    # --- Cost label ---
    cost_label = "budget-friendly" if cost <= 4 else ("mid-range" if cost <= 7 else "luxury")

    # --- Natural language rationale explaining each model's contribution ---
    vibe_str = " and ".join(top_vibe_names[:2]) if top_vibe_names else "general travel"
    enthusiasm_label = "high" if mean_enthusiasm > 0.5 else ("moderate" if mean_enthusiasm > 0.3 else "low")

    # Model 1: Embedding engine contribution
    embedding_line = (
        f"[Semantic Embeddings] all-MiniLM-L6-v2 found {mean_alignment:.0%} alignment "
        f"between group chat and {city_name}'s {vibe_str} profile."
    )

    # Model 2: Emotion engine contribution
    emotion_line = (
        f"[Emotion AI] DistilRoBERTa detected {enthusiasm_label} group enthusiasm "
        f"({mean_enthusiasm:.0%}) and {mean_resistance:.0%} resistance. "
        f"Per-user states: {', '.join(f'{uid.split(chr(95))[-1]}={emo}' for uid, emo in user_dominant_emotions.items())}."
    )

    # Model 3: Fairness consensus contribution
    fairness_line = (
        f"[Fairness Consensus] Group conflict is {conflict_level} "
        f"(score variance: {score_std:.3f}). "
        f"{'All travelers align on this destination.' if score_std < 0.03 else 'This is a compromise across differing preferences.'}"
    )

    # Final score formula breakdown
    score_line = (
        f"[Score] {consensus_score:.2f}/1.00 "
        f"= 50% semantic alignment ({mean_alignment:.2f}) "
        f"+ 30% fairness ({fairness:.2f}) "
        f"+ 20% emotion weight ({mean_enthusiasm:.2f})."
    )

    rationale = f"{embedding_line} {emotion_line} {fairness_line} {score_line}"

    return {
        "top_destination_vibes": top_vibe_names,
        "group_enthusiasm": mean_enthusiasm,
        "group_resistance": mean_resistance,
        "conflict_level": conflict_level,
        "score_variance": round(score_std, 4),
        "user_emotions": user_dominant_emotions,
        "cost_label": cost_label,
        "rationale": rationale,
    }


def rank_destinations(
    user_embeddings: Dict[str, np.ndarray],
    emotion_profiles: Dict[str, Dict],
    destinations: List[Dict],
    top_k: int = 3
) -> List[Dict[str, Any]]:
    """
    Core ranking function.

    Args:
        user_embeddings: {user_id: 384-dim numpy vector}
        emotion_profiles: {user_id: {emotions, enthusiasm_score, resistance_score}}
        destinations: list of MongoDB destination dicts
        top_k: number of top destinations to return

    Returns:
        List of top_k dicts, each containing:
        {
            destination, cost_index, consensus_score,
            semantic_alignment, fairness_score,
            emotion_influence, conflict_level, score_variance,
            top_destination_vibes, user_emotions, cost_label, rationale
        }
    """
    if not destinations or not user_embeddings:
        return []

    user_ids = list(user_embeddings.keys())
    scored_destinations = []

    for dest in destinations:
        # 1. Embed the destination description
        dest_description = build_destination_description(dest)
        dest_embedding = embed_single(dest_description)

        # 2. Per-user semantic alignment scores
        per_user_scores = []
        for uid in user_ids:
            user_vec = user_embeddings[uid]
            sim = cosine_similarity(user_vec, dest_embedding)
            normalized_sim = (sim + 1.0) / 2.0

            if uid in emotion_profiles:
                enthusiasm = emotion_profiles[uid]["enthusiasm_score"]
                resistance = emotion_profiles[uid]["resistance_score"]
                modulated = normalized_sim * (1.0 + 0.2 * enthusiasm - 0.3 * resistance)
                modulated = max(0.0, min(1.0, modulated))
            else:
                modulated = normalized_sim

            per_user_scores.append(modulated)

        # 3. Group consensus score
        consensus_score = _compute_group_consensus_score(
            per_user_scores, emotion_profiles, user_ids
        )

        # 4. Core metrics
        mean_alignment = round(float(np.mean(per_user_scores)), 4)
        fairness = round(max(0.0, 1.0 - float(np.std(per_user_scores))), 4)
        mean_enthusiasm = round(float(np.mean([
            emotion_profiles[uid]["enthusiasm_score"]
            for uid in user_ids if uid in emotion_profiles
        ] or [0.5])), 4)

        city_name = dest.get("city_name", "Unknown")
        cost = dest.get("cost_index", 5)
        vibes = dest.get("vibes", {})

        # 5. Rich explainability block
        xai = _build_explainability(
            city_name, cost, vibes,
            mean_alignment, fairness,
            per_user_scores, emotion_profiles,
            user_ids, consensus_score
        )

        scored_destinations.append({
            "destination": city_name,
            "cost_index": cost,
            "consensus_score": consensus_score,
            "semantic_alignment": mean_alignment,
            "fairness_score": fairness,
            "emotion_influence": mean_enthusiasm,
            # XAI fields
            "conflict_level": xai["conflict_level"],
            "score_variance": xai["score_variance"],
            "top_destination_vibes": xai["top_destination_vibes"],
            "group_enthusiasm": xai["group_enthusiasm"],
            "group_resistance": xai["group_resistance"],
            "user_emotions": xai["user_emotions"],
            "cost_label": xai["cost_label"],
            "rationale": xai["rationale"],
        })

    scored_destinations.sort(key=lambda x: x["consensus_score"], reverse=True)
    return scored_destinations[:top_k]
