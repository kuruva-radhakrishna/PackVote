"""
embedding_engine.py
-------------------
Converts raw user chat messages into dense semantic vectors using
SentenceTransformers (all-MiniLM-L6-v2).

Responsibilities:
- Load and cache the embedding model (singleton pattern)
- Embed a single message or a batch of messages
- Compute per-user aggregate embedding from their full chat history
- Expose cosine similarity utility for downstream consensus scoring

Does NOT touch: extractor.py, marl_bridge.py, negotiation_env.py
"""

from sentence_transformers import SentenceTransformer
import numpy as np
from numpy.linalg import norm
from typing import List, Dict

# --- Singleton model loader ---
_model = None

def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        print("[EmbeddingEngine] Loading SentenceTransformer model (all-MiniLM-L6-v2)...")
        _model = SentenceTransformer("all-MiniLM-L6-v2")
        print("[EmbeddingEngine] Model loaded OK.")
    return _model


def embed_messages(messages: List[str]) -> np.ndarray:
    """
    Embeds a list of messages into a 2D numpy array of shape (N, 384).
    Each row is the 384-dim semantic vector for one message.
    """
    if not messages:
        return np.array([])
    model = _get_model()
    return model.encode(messages, convert_to_numpy=True, show_progress_bar=False)


def embed_single(message: str) -> np.ndarray:
    """Embeds a single message into a 384-dim vector."""
    return embed_messages([message])[0]


def aggregate_user_embedding(user_messages: List[str]) -> np.ndarray:
    """
    Computes a single representative embedding for a user by
    mean-pooling all their message embeddings.
    Returns a 384-dim vector.
    """
    if not user_messages:
        return np.zeros(384)
    embeddings = embed_messages(user_messages)
    return np.mean(embeddings, axis=0)


def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """Returns cosine similarity in range [-1, 1]. Returns 0.0 on zero vectors."""
    norm_a, norm_b = norm(vec_a), norm(vec_b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


def build_user_embeddings(chat_history: Dict[str, List[str]]) -> Dict[str, np.ndarray]:
    """
    Given a dict of {user_id: [msg1, msg2, ...]},
    returns {user_id: aggregate_embedding_vector}.

    This is the primary interface for the consensus engine.
    """
    return {
        user_id: aggregate_user_embedding(messages)
        for user_id, messages in chat_history.items()
        if messages
    }
