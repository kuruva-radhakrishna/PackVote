import { useState, useEffect, useRef } from "react";
import "./TripRoom.css";

export default function TripRoom({ tripId, user, onBack }) {
  const [messages, setMessages] = useState([]);
  const [newMessage, setNewMessage] = useState("");
  const [trip, setTrip] = useState(null);
  const [isNegotiating, setIsNegotiating] = useState(false);
  const [hasVoted, setHasVoted] = useState(false);
  const [rankedChoices, setRankedChoices] = useState([]);
  const [explanations, setExplanations] = useState({});
  const [expandedXai, setExpandedXai] = useState(null);
  const [cityModal, setCityModal] = useState(null); // null | {missing, detected}
  const [cityInput, setCityInput] = useState("");
  const [cityLoading, setCityLoading] = useState(false);
  const [cityError, setCityError] = useState("");

  const ws = useRef(null);
  const chatEndRef = useRef(null);
  const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const fetchMessages = async () => {
    try {
      const r = await fetch(`${API_URL}/trips/${tripId}/messages`);
      if (r.ok) setMessages(await r.json());
    } catch (e) { console.error(e); }
  };

  const fetchTripDetails = async () => {
    try {
      const r = await fetch(`${API_URL}/trips/${tripId}`);
      if (r.ok) {
        const data = await r.json();
        setTrip(data);
        if (data.status === "Voting" || data.status === "Completed") {
          setIsNegotiating(false);
          if (data.ai_prefilter_results?.length > 0) {
            const idx = {};
            data.ai_prefilter_results.forEach(e => { idx[e.destination] = e; });
            setExplanations(idx);
          } else {
            fetchExplanations();
          }
        }
      }
    } catch (e) { console.error(e); }
  };

  const fetchExplanations = async () => {
    try {
      const r = await fetch(`${API_URL}/trips/${tripId}/explain`);
      if (r.ok) {
        const data = await r.json();
        const idx = {};
        (data.explanations || []).forEach(e => { idx[e.destination] = e; });
        setExplanations(idx);
      }
    } catch (e) { console.error(e); }
  };

  useEffect(() => {
    fetchTripDetails();
    fetchMessages();
    const poll = setInterval(fetchTripDetails, 3000);
    return () => clearInterval(poll);
  }, [tripId]);

  useEffect(() => {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${proto}//${API_URL.split("//")[1]}/ws/trips/${tripId}/chat/${user.id}/${encodeURIComponent(user.name)}`;
    const socket = new WebSocket(url);
    ws.current = socket;
    socket.onopen = () => console.log("WS connected");
    socket.onmessage = (e) => {
      try { setMessages(p => [...p, JSON.parse(e.data)]); }
      catch { setMessages(p => [...p, { user_name: "System", message: e.data }]); }
    };
    return () => { if (socket.readyState === 1) socket.close(); };
  }, [tripId, user]);

  const handleSendMessage = (e) => {
    e.preventDefault();
    if (!newMessage.trim() || !ws.current) return;
    ws.current.send(newMessage);
    setNewMessage("");
  };

  const handleGenerateAI = async () => {
    if (isNegotiating) return;
    try {
      const r = await fetch(`${API_URL}/trips/${tripId}/check_destinations`);
      const check = await r.json();

      if (!check.needs_city && check.detected_cities?.length > 0 && !check.places_ready) {
        const citiesStr = check.detected_cities.join(", ");
        setCityModal({ auto: true, detected_cities: check.detected_cities });
        setCityInput(citiesStr);
        setCityError("");
        return;
      }

      if (check.needs_city) {
        setCityModal({ auto: false, detected_cities: [] });
        setCityInput("");
        setCityError("");
        return;
      }

      await triggerNegotiation();
    } catch (e) {
      console.error("check_destinations failed", e);
      await triggerNegotiation();
    }
  };

  const triggerNegotiation = async () => {
    if (isNegotiating) return;  // prevent double trigger
    setIsNegotiating(true);
    setCityModal(null);
    try {
      await fetch(`${API_URL}/trips/${tripId}/negotiate`, { method: "POST" });
    } catch { setIsNegotiating(false); }
  };

  const handleCitySubmit = async () => {
    if (!cityInput.trim()) { setCityError("Please enter a city name."); return; }
    setCityLoading(true);
    setCityError("");
    try {
      const r = await fetch(`${API_URL}/trips/${tripId}/seed_city`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ city: cityInput.trim() }),
      });
      if (r.ok) {
        const data = await r.json();
        // City seeded — now trigger negotiation
        await triggerNegotiation();
      } else {
        const err = await r.json();
        setCityError(err.detail || "Could not generate city. Try a different name.");
      }
    } catch {
      setCityError("Network error. Please try again.");
    } finally {
      setCityLoading(false);
    }
  };

  const handleSkipCity = async () => {
    // User skips — use seeded destinations as fallback
    await triggerNegotiation();
  };

  const toggleRank = (name) => {
    setRankedChoices(p =>
      p.includes(name) ? p.filter(d => d !== name) : [...p, name]
    );
  };

  const submitRankings = async () => {
    if (!rankedChoices.length) return;
    const payload = {};
    rankedChoices.forEach((d, i) => { payload[d] = i + 1; });
    const r = await fetch(`${API_URL}/trips/${tripId}/vote`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: user.id, rankings: payload }),
    });
    if (r.ok) setHasVoted(true);
  };

  const handleDeclareWinner = async () => {
    const r = await fetch(`${API_URL}/trips/${tripId}/declare_winner`, { method: "POST" });
    if (r.ok) fetchTripDetails();
    else alert("Make sure at least one person has voted first!");
  };

  const handleResetToDiscussion = async () => {
    if (!window.confirm("Go back to discussion? This will clear current recommendations.")) return;
    const r = await fetch(`${API_URL}/trips/${tripId}/reset`, { method: "POST" });
    if (r.ok) {
      setHasVoted(false);
      setRankedChoices([]);
      setExplanations({});
      fetchTripDetails();
    }
  };

  const getXai = (destName) =>
    explanations[destName] ||
    Object.values(explanations).find(e =>
      e.destination?.toLowerCase().includes(destName.split(",")[0].toLowerCase()) ||
      destName.toLowerCase().includes(e.destination?.split(",")[0].toLowerCase())
    );

  return (
    <div className="room-container">
      {/* ── Navbar ── */}
      <nav className="room-nav">
        <button onClick={onBack} className="btn back-btn">⬅ Back</button>
        <h2>{trip?.trip_name || "Trip Room"} 🌴</h2>
        {trip?.host_id === user.id && trip?.status === "Pending" && (
          <button onClick={handleGenerateAI} disabled={isNegotiating} className="btn generate-btn">
            {isNegotiating ? "🤖 AI Working..." : "✨ Generate AI Recommendations"}
          </button>
        )}
      </nav>

      {/* ── Body ── */}
      <div className="room-body">

        {/* ── Left Panel ── */}
        <div className="room-left">

          {/* AI Generating */}
          {(trip?.status === "AI_Generating" || isNegotiating) && (
            <div className="ai-generating-banner">
              <div className="ai-spinner" />
              AI is analyzing your group's preferences and generating smart recommendations...
            </div>
          )}

          {/* Pending state */}
          {trip?.status === "Pending" && !isNegotiating && (
            <div style={{ textAlign: "center", padding: "80px 20px" }}>
              <div style={{ fontSize: "3.5rem", marginBottom: "16px" }}>💬</div>
              <h3 style={{ color: "var(--text)", marginBottom: "8px", fontSize: "1.3rem" }}>Discussion Phase</h3>
              <p style={{ fontSize: "0.9rem", maxWidth: "360px", margin: "0 auto" }}>
                Chat with your group about budget, dates and vibes in the panel on the right.
                {trip?.host_id === user.id && " When ready, click Generate AI Recommendations above."}
              </p>
            </div>
          )}

          {/* Voting Board */}
          {trip?.status === "Voting" && (
            <div className="voting-board">
              <div className="voting-board-header">
                <h3>🗳️ Voting Phase</h3>
                {!hasVoted && <p>Click destinations in order of preference, then submit your rankings.</p>}
              </div>

              {hasVoted ? (
                <div className="success-banner">✅ Your rankings recorded! Waiting for others...</div>
              ) : (
                <>
                  <div className="recommendations-grid">
                    {trip.ai_recommendations.map((rec, i) => {
                      const isStr = typeof rec === "string";
                      const name = isStr ? rec : rec.destination || rec.name || "Unknown";
                      const cost = isStr ? undefined : rec.cost_index ?? rec.costIndex ?? rec.cost;
                      const rankIdx = rankedChoices.indexOf(name);
                      const isRanked = rankIdx !== -1;
                      const xai = getXai(name);
                      const expanded = expandedXai === name;

                      return (
                        <div key={i} className={`recommendation-card ${isRanked ? "ranked-card" : ""}`}>
                          <h4>{name}</h4>

                          <div className="card-metrics">
                            {cost !== undefined && <span className="metric"><strong>Cost</strong> {cost}/10</span>}
                            {xai && (
                              <>
                                <span className="metric"><strong>Consensus</strong> {(xai.consensus_score * 100).toFixed(0)}%</span>
                                <span className={`conflict-badge conflict-${xai.conflict_level?.replace(" ", "-")}`}>
                                  {xai.conflict_level} conflict
                                </span>
                              </>
                            )}
                            {!xai && rec.average_vibe_score && (
                              <span className="metric"><strong>Vibe</strong> {(rec.average_vibe_score * 100).toFixed(0)}%</span>
                            )}
                          </div>

                          {xai ? (
                            <div className="xai-section">
                              <div className="xai-scores">
                                {[
                                  ["Semantic", "semantic", xai.semantic_alignment],
                                  ["Fairness", "fairness", xai.fairness_score],
                                  ["Enthusiasm", "emotion", xai.group_enthusiasm],
                                ].map(([label, cls, val]) => (
                                  <div key={label} className="xai-bar-row">
                                    <span className="xai-label">{label}</span>
                                    <div className="xai-bar-track">
                                      <div className={`xai-bar ${cls}`} style={{ width: `${(val * 100).toFixed(0)}%` }} />
                                    </div>
                                    <span className="xai-pct">{(val * 100).toFixed(0)}%</span>
                                  </div>
                                ))}
                              </div>

                              {xai.top_destination_vibes?.length > 0 && (
                                <div className="xai-vibes">
                                  {xai.top_destination_vibes.map(v => <span key={v} className="vibe-tag">{v}</span>)}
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

                              <button className="btn xai-toggle-btn" onClick={() => setExpandedXai(expanded ? null : name)}>
                                {expanded ? "Hide AI Reasoning" : "Why this destination?"}
                              </button>

                              {expanded && (
                                <div className="xai-rationale">
                                  {xai.rationale?.split("[").filter(Boolean).map((part, j) => {
                                    const b = part.indexOf("]");
                                    if (b === -1) return null;
                                    return (
                                      <div key={j} className="xai-rationale-row">
                                        <span className="xai-model-tag">{part.substring(0, b)}</span>
                                        <span className="xai-model-text">{part.substring(b + 1).trim()}</span>
                                      </div>
                                    );
                                  })}
                                </div>
                              )}
                            </div>
                          ) : (
                            <div className="fallback-rationale">
                              <div className="fallback-rationale-label">AI Rationale</div>
                              <p>{rec.rationale || "AI-selected based on group constraints."}</p>
                            </div>
                          )}

                          <button onClick={() => toggleRank(name)} className={`btn ${isRanked ? "ranked-btn" : "vote-btn"}`}>
                            {isRanked ? `Rank #${rankIdx + 1} — Click to undo` : "Select"}
                          </button>
                        </div>
                      );
                    })}
                  </div>

                  {rankedChoices.length > 0 && (
                    <button onClick={submitRankings} className="btn submit-votes-btn">
                      Submit {rankedChoices.length} Ranking{rankedChoices.length !== 1 ? "s" : ""}
                    </button>
                  )}
                </>
              )}

              {trip.host_id === user.id && (
                <div className="host-actions">
                  <button onClick={handleDeclareWinner} className="btn declare-btn">🔒 End Voting & Declare Winner</button>
                  <button onClick={handleResetToDiscussion} className="btn reset-btn">💬 Back to Discussion</button>
                </div>
              )}
            </div>
          )}

          {/* Winner */}
          {trip?.status === "Completed" && (
            <div className="winner-board">
              <h3>🎉 We Have a Winner!</h3>
              <h2>{trip.final_decision}</h2>
              <p>The group has spoken. Time to pack your bags!</p>
            </div>
          )}
        </div>

        {/* ── Right Chat Panel ── */}
        <div className="room-chat-panel">
          <div className="chat-header">
            <div className="chat-header-dot" />
            <span>Group Chat — share budget, dates & vibes</span>
          </div>
          <div className="chat-interface">
            <div className="messages-area">
              {messages.map((msg, i) => {
                const text = msg.message || msg.content;
                const sender = msg.user_name || (msg.role === "assistant" ? "PackVote AI" : "Traveler");
                const isMine = msg.user_id ? msg.user_id === user.id : sender === user.name;
                const isSys = sender === "System" || sender === "PackVote AI";
                return (
                  <div key={i} className={`message-wrapper ${isMine ? "mine" : isSys ? "system" : "theirs"}`}>
                    {!isMine && !isSys && <span className="sender-name">{sender}</span>}
                    <div className={`message-bubble ${isMine ? "mine" : isSys ? "system" : "theirs"}`}>{text}</div>
                  </div>
                );
              })}
              <div ref={chatEndRef} />
            </div>
            <form onSubmit={handleSendMessage} className="message-form">
              <input
                type="text"
                value={newMessage}
                onChange={e => setNewMessage(e.target.value)}
                placeholder="Share your budget, dates or vibes..."
                className="message-input"
                autoComplete="off"
                disabled={trip?.status === "Voting" || trip?.status === "Completed"}
              />
              <button type="submit" className="btn send-btn"
                disabled={trip?.status === "Voting" || trip?.status === "Completed"}>
                Send
              </button>
            </form>
          </div>
        </div>
      </div>

      {/* ── City Focus Modal ── */}
      {cityModal && (
        <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && setCityModal(null)}>
          <div className="modal-card">
            <div className="modal-header">
              <div className="modal-icon">🌍</div>
              <div>
                <h3>
                  {cityModal.auto
                    ? `Generate places for ${cityModal.detected_cities.join(" & ")}?`
                    : "Where should we look?"}
                </h3>
                <p>
                  {cityModal.auto
                    ? `We detected ${cityModal.detected_cities.join(", ")} in your chat. We'll generate 30 real places to visit there.`
                    : "No specific city was mentioned in your chat. Type one or more cities below — Gemini will generate 30 real places to visit."}
                </p>
              </div>
            </div>

            <div className="modal-body">
              <input
                type="text"
                className="modal-input"
                placeholder="E.g., Bangalore, Coorg and Ooty  or  Goa or Manali"
                value={cityInput}
                onChange={e => { setCityInput(e.target.value); setCityError(""); }}
                onKeyDown={e => e.key === "Enter" && handleCitySubmit()}
                autoFocus={!cityModal.auto}
              />
              {cityError && <p className="modal-error">{cityError}</p>}

              {!cityModal.auto && (
                <div className="modal-suggestions">
                  <span className="modal-suggestions-label">Quick picks:</span>
                  {["Bangalore", "Goa", "Manali", "Ooty", "Coorg", "Jaipur",
                    "Bangalore and Coorg", "Goa or Manali"].map(c => (
                    <button key={c} className="suggestion-chip" onClick={() => setCityInput(c)}>{c}</button>
                  ))}
                </div>
              )}
            </div>

            <div className="modal-footer">
              <button className="btn modal-skip-btn" onClick={handleSkipCity} disabled={cityLoading}>
                Use global destinations
              </button>
              <button className="btn modal-confirm-btn" onClick={handleCitySubmit} disabled={cityLoading}>
                {cityLoading
                  ? <><div className="ai-spinner" style={{width:16,height:16,borderWidth:2}} /> Generating 30 places...</>
                  : cityModal.auto
                    ? `Yes, generate for ${cityModal.detected_cities.join(" & ")}`
                    : "Generate & Recommend"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
