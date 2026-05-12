import { useState, useEffect, useRef } from "react";
import "./TripRoom.css";

export default function TripRoom({ tripId, user, onBack }) {
  const [messages, setMessages] = useState([]);
  const [newMessage, setNewMessage] = useState("");
  const [trip, setTrip] = useState(null);
  const [isNegotiating, setIsNegotiating] = useState(false);
  const [hasVoted, setHasVoted] = useState(false);

  // --- NEW: Track the order of clicked destinations ---
  const [rankedChoices, setRankedChoices] = useState([]);
  const [explanations, setExplanations] = useState({});  // {destination: xai_data}
  const [expandedXai, setExpandedXai] = useState(null);  // destination name currently expanded

  const ws = useRef(null);
  const chatEndRef = useRef(null);
  const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

  // Auto-scroll to the latest message
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const fetchMessages = async () => {
    try {
      const response = await fetch(`${API_URL}/trips/${tripId}/messages`);
      if (response.ok) {
        const pastMessages = await response.json();
        setMessages(pastMessages);
      }
    } catch (error) {
      console.error("Failed to fetch past messages", error);
    }
  };

  const fetchTripDetails = async () => {
    try {
      const response = await fetch(`${API_URL}/trips/${tripId}`);
      if (response.ok) {
        const data = await response.json();
        setTrip(data);
        if (data.status === "Voting") {
          setIsNegotiating(false);
          // Fetch XAI explanations once voting starts
          fetchExplanations();
        }
      }
    } catch (error) {
      console.error("Failed to fetch trip details", error);
    }
  };

  const fetchExplanations = async () => {
    try {
      const response = await fetch(`${API_URL}/trips/${tripId}/explain`);
      if (response.ok) {
        const data = await response.json();
        // Index by destination name for O(1) lookup in render
        const indexed = {};
        (data.explanations || []).forEach((exp) => {
          indexed[exp.destination] = exp;
        });
        setExplanations(indexed);
      }
    } catch (error) {
      console.error("Failed to fetch explanations", error);
    }
  };

  useEffect(() => {
    fetchTripDetails();
    fetchMessages();

    // Poll for updates every 3 seconds if we are waiting on the AI
    const pollInterval = setInterval(fetchTripDetails, 3000);
    return () => clearInterval(pollInterval);
  }, [tripId]);

  useEffect(() => {
    const wsProtocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${wsProtocol}//${API_URL.split("//")[1]}/ws/trips/${tripId}/chat/${user.id}/${encodeURIComponent(user.name)}`;
    const socket = new WebSocket(wsUrl);
    ws.current = socket;

    socket.onopen = () => console.log("Connected to PackVote real-time chat!");

    socket.onmessage = (event) => {
      try {
        const incomingData = JSON.parse(event.data);
        setMessages((prev) => [...prev, incomingData]);
      } catch (e) {
        setMessages((prev) => [
          ...prev,
          { user_name: "System", message: event.data },
        ]);
      }
    };

    return () => {
      if (socket.readyState === 1) {
        socket.close();
      }
    };
  }, [tripId, user]);

  const handleSendMessage = (e) => {
    e.preventDefault();
    if (!newMessage.trim() || !ws.current) return;

    ws.current.send(newMessage);
    setNewMessage("");
  };

  const handleGenerateAI = async () => {
    setIsNegotiating(true);
    try {
      await fetch(`${API_URL}/trips/${tripId}/negotiate`, { method: "POST" });
    } catch (error) {
      console.error("Error triggering AI:", error);
      setIsNegotiating(false);
    }
  };

  // --- NEW: Toggles the selection and sets the rank based on click order ---
  const toggleRank = (destName) => {
    if (rankedChoices.includes(destName)) {
      // If already ranked, remove it
      setRankedChoices((prev) => prev.filter((d) => d !== destName));
    } else {
      // Otherwise, add it to the end of the rankings
      setRankedChoices((prev) => [...prev, destName]);
    }
  };

  // --- NEW: Submits the final ordered array to the FastAPI backend ---
  const submitRankings = async () => {
    if (rankedChoices.length === 0) return;

    // Convert array ["Miami", "Tulum"] to object {"Miami": 1, "Tulum": 2}
    const rankingsPayload = {};
    rankedChoices.forEach((dest, index) => {
      rankingsPayload[dest] = index + 1;
    });

    try {
      const response = await fetch(`${API_URL}/trips/${tripId}/vote`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: user.id,
          rankings: rankingsPayload,
        }),
      });

      if (response.ok) {
        setHasVoted(true);
      }
    } catch (error) {
      console.error("Error submitting vote:", error);
    }
  };

  const handleDeclareWinner = async () => {
    try {
      const response = await fetch(
        `${API_URL}/trips/${tripId}/declare_winner`,
        { method: "POST" },
      );
      if (response.ok) {
        fetchTripDetails();
      } else {
        alert("Make sure at least one person has voted first!");
      }
    } catch (error) {
      console.error("Error declaring winner:", error);
    }
  };

  return (
    <div className="room-container">
      <nav className="room-nav">
        <button onClick={onBack} className="btn back-btn">
          ⬅ Back to Dashboard
        </button>
        <h2>{trip ? trip.trip_name : "Trip Room"} 🌴</h2>

        {trip && trip.host_id === user.id && trip.status === "Pending" && (
          <button
            onClick={handleGenerateAI}
            disabled={isNegotiating}
            className="btn generate-btn"
          >
            {isNegotiating
              ? "🤖 AI Negotiating..."
              : "🌟 Generate AI Recommendations"}
          </button>
        )}
      </nav>

      {/* THE VOTING BOARD */}
      {trip && trip.status === "Voting" && (
        <div className="voting-board">
          <h3>🗳️ Voting Phase: Rank Your Choices!</h3>

          {hasVoted ? (
            <p className="success-text">
              ✅ Your rankings have been recorded! Waiting for others...
            </p>
          ) : (
            <>
              <p>
                Click the destinations in order of your preference (1st, 2nd,
                3rd).
              </p>
              <div className="recommendations-grid">
                {trip.ai_recommendations.map((rec, index) => {
                  const isString = typeof rec === "string";
                  const destName = isString
                    ? rec
                    : rec.destination || rec.Destination || rec.name || "Unknown Location";
                  const rawCost = isString
                    ? undefined
                    : rec.cost_index ?? rec.costIndex ?? rec["Cost Index"] ?? rec.cost;
                  const costDisplay = rawCost !== undefined ? `${rawCost}/10` : "Unknown";
                  const rankIndex = rankedChoices.indexOf(destName);
                  const isRanked = rankIndex !== -1;
                  const xai = explanations[destName];
                  const isExpanded = expandedXai === destName;

                  return (
                    <div
                      key={index}
                      className={`recommendation-card ${isRanked ? "ranked-card" : ""}`}
                    >
                      <h4>{destName}</h4>

                      <div className="card-metrics">
                        <span className="metric">
                          <strong>Cost</strong> {costDisplay}
                        </span>
                        {xai && (
                          <>
                            <span className="metric">
                              <strong>Consensus</strong> {(xai.consensus_score * 100).toFixed(0)}%
                            </span>
                            <span className={`conflict-badge conflict-${xai.conflict_level?.replace(" ", "-")}`}>
                              {xai.conflict_level} conflict
                            </span>
                          </>
                        )}
                      </div>

                      {xai && (
                        <div className="xai-section">
                          <div className="xai-scores">
                            <div className="xai-bar-row">
                              <span className="xai-label">Semantic Match</span>
                              <div className="xai-bar-track">
                                <div className="xai-bar semantic" style={{ width: `${(xai.semantic_alignment * 100).toFixed(0)}%` }} />
                              </div>
                              <span className="xai-pct">{(xai.semantic_alignment * 100).toFixed(0)}%</span>
                            </div>
                            <div className="xai-bar-row">
                              <span className="xai-label">Fairness</span>
                              <div className="xai-bar-track">
                                <div className="xai-bar fairness" style={{ width: `${(xai.fairness_score * 100).toFixed(0)}%` }} />
                              </div>
                              <span className="xai-pct">{(xai.fairness_score * 100).toFixed(0)}%</span>
                            </div>
                            <div className="xai-bar-row">
                              <span className="xai-label">Enthusiasm</span>
                              <div className="xai-bar-track">
                                <div className="xai-bar emotion" style={{ width: `${(xai.group_enthusiasm * 100).toFixed(0)}%` }} />
                              </div>
                              <span className="xai-pct">{(xai.group_enthusiasm * 100).toFixed(0)}%</span>
                            </div>
                          </div>

                          {xai.top_destination_vibes?.length > 0 && (
                            <div className="xai-vibes">
                              {xai.top_destination_vibes.map((v) => (
                                <span key={v} className="vibe-tag">{v}</span>
                              ))}
                            </div>
                          )}

                          {xai.user_emotions && (
                            <div className="xai-emotions">
                              {Object.entries(xai.user_emotions).map(([uid, emo]) => (
                                <span key={uid} className={`emotion-tag emotion-${emo}`}>
                                  {uid.split("_").pop()}: {emo}
                                </span>
                              ))}
                            </div>
                          )}

                          <button
                            className="btn xai-toggle-btn"
                            onClick={() => setExpandedXai(isExpanded ? null : destName)}
                          >
                            {isExpanded ? "Hide AI Reasoning" : "Why this destination?"}
                          </button>

                          {isExpanded && (
                            <div className="xai-rationale">
                              {xai.rationale?.split("[").filter(Boolean).map((part, i) => {
                                const bracket = part.indexOf("]");
                                if (bracket === -1) return null;
                                const modelName = part.substring(0, bracket);
                                const text = part.substring(bracket + 1).trim();
                                return (
                                  <div key={i} className="xai-rationale-row">
                                    <span className="xai-model-tag">{modelName}</span>
                                    <span className="xai-model-text">{text}</span>
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      )}

                      <button
                        onClick={() => toggleRank(destName)}
                        className={`btn ${isRanked ? "ranked-btn" : "vote-btn"}`}
                      >
                        {isRanked ? `Rank #${rankIndex + 1} (Click to undo)` : "Select"}
                      </button>
                    </div>
                  );
                })}
              </div>

              {/* NEW: Button to finalize and submit the rankings */}
              {rankedChoices.length > 0 && (
                <button
                  onClick={submitRankings}
                  className="btn submit-votes-btn"
                >
                  Submit My {rankedChoices.length} Rankings
                </button>
              )}
            </>
          )}

          {trip.host_id === user.id && (
            <button onClick={handleDeclareWinner} className="btn declare-btn">
              🔒 End Voting & Declare Winner
            </button>
          )}
        </div>
      )}

      {/* THE WINNER CELEBRATION */}
      {trip && trip.status === "Completed" && (
        <div className="winner-board">
          <h3>🎉 We Have a Winner! 🎉</h3>
          <h2>Pack your bags for: {trip.final_decision}</h2>
          <p>The group has spoken, and the AI has finalized the consensus.</p>
        </div>
      )}

      {/* THE CHAT INTERFACE */}
      <div className="chat-interface">
        <div className="messages-area">
          {messages.map((msg, index) => {
            const textContent = msg.message || msg.content;
            const senderName =
              msg.user_name ||
              (msg.role === "assistant" ? "PackVote AI" : "Traveler");

            const isMine = msg.user_id
              ? msg.user_id === user.id
              : senderName === user.name;
            const isSystem =
              senderName === "System" || senderName === "PackVote AI";

            return (
              <div
                key={index}
                className={`message-wrapper ${isMine ? "mine" : isSystem ? "system" : "theirs"}`}
              >
                {!isMine && !isSystem && (
                  <span className="sender-name">{senderName}</span>
                )}
                <div
                  className={`message-bubble ${isMine ? "mine" : isSystem ? "system" : "theirs"}`}
                >
                  {textContent}
                </div>
              </div>
            );
          })}
          <div ref={chatEndRef} />
        </div>

        <form onSubmit={handleSendMessage} className="message-form">
          <input
            type="text"
            value={newMessage}
            onChange={(e) => setNewMessage(e.target.value)}
            placeholder="Type your budget, dates, or vibes here..."
            className="message-input"
            autoComplete="off"
            disabled={trip?.status === "Voting" || trip?.status === "Completed"}
          />
          <button
            type="submit"
            className="btn send-btn"
            disabled={trip?.status === "Voting" || trip?.status === "Completed"}
          >
            Send
          </button>
        </form>
      </div>
    </div>
  );
}
