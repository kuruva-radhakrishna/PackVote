import { useState, useEffect } from "react";
import "./Dashboard.css";

export default function Dashboard({ user, onLogout, onEnterRoom }) {
  const [trips, setTrips] = useState([]);
  const [loading, setLoading] = useState(true);
  const [newTripName, setNewTripName] = useState("");
  const [joinTripId, setJoinTripId] = useState("");
  const [copiedId, setCopiedId] = useState(null);

  const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

  useEffect(() => { fetchTrips(); }, []);

  const fetchTrips = async () => {
    try {
      const res = await fetch(`${API_URL}/users/${user.id}/trips`);
      if (res.ok) {
        const data = await res.json();
        setTrips(Array.isArray(data) ? data : (data.trips || []));
      }
    } catch { setTrips([]); }
    finally { setLoading(false); }
  };

  const handleCreateTrip = async (e) => {
    e.preventDefault();
    if (!newTripName.trim()) return;
    const res = await fetch(`${API_URL}/trips/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ host_id: user.id, trip_name: newTripName }),
    });
    if (res.ok) { setNewTripName(""); fetchTrips(); }
  };

  const handleJoinTrip = async (e) => {
    e.preventDefault();
    if (!joinTripId.trim()) return;
    const res = await fetch(`${API_URL}/trips/${joinTripId}/join`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: user.id }),
    });
    if (res.ok) { setJoinTripId(""); fetchTrips(); }
    else alert("Trip not found or invalid ID.");
  };

  const copyTripId = (id) => {
    navigator.clipboard.writeText(id);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const counts = trips.reduce((a, t) => {
    a[t.status] = (a[t.status] || 0) + 1; return a;
  }, {});

  const initials = user.name?.split(" ").map(n => n[0]).join("").toUpperCase().slice(0, 2) || "U";

  const tripEmoji = (name) => {
    const n = name?.toLowerCase() || "";
    if (n.includes("beach") || n.includes("goa") || n.includes("bali")) return "🏖️";
    if (n.includes("mountain") || n.includes("manali") || n.includes("himachal") || n.includes("banff")) return "🏔️";
    if (n.includes("paris") || n.includes("europe") || n.includes("rome")) return "🗼";
    if (n.includes("tokyo") || n.includes("japan") || n.includes("asia")) return "🗾";
    if (n.includes("delhi") || n.includes("india") || n.includes("bangalore") || n.includes("mumbai")) return "🇮🇳";
    if (n.includes("vegas") || n.includes("usa") || n.includes("miami")) return "🌆";
    if (n.includes("nature") || n.includes("forest") || n.includes("coorg")) return "🌿";
    if (n.includes("summer")) return "☀️";
    if (n.includes("winter") || n.includes("snow")) return "❄️";
    return "✈️";
  };

  const statusConfig = {
    Pending:       { label: "Pending",    icon: "⏳" },
    AI_Generating: { label: "AI Working", icon: "🤖" },
    Voting:        { label: "Voting",     icon: "🗳️" },
    Completed:     { label: "Done",       icon: "✅" },
  };

  return (
    <div className="dashboard-container">
      {/* ── Navbar ── */}
      <nav className="navbar">
        <div className="navbar-brand">
          <div className="navbar-brand-icon">🧳</div>
          PackVote
        </div>
        <div className="nav-right">
          <div className="user-pill">
            <div className="user-avatar">{initials}</div>
            <span className="user-greeting">{user.name}</span>
          </div>
          <button onClick={onLogout} className="btn logout-btn">Sign Out</button>
        </div>
      </nav>

      <div className="dashboard-body">
        {/* ── Sidebar ── */}
        <aside className="dashboard-sidebar">
          {/* Create Trip */}
          <div className="card">
            <div className="card-header">
              <div className="card-icon green">✈️</div>
              <div>
                <h3>Create a Trip</h3>
                <p className="card-desc">Start planning with your group</p>
              </div>
            </div>
            <form onSubmit={handleCreateTrip}>
              <input
                type="text"
                placeholder="E.g., Weekend in Goa 🏖️"
                value={newTripName}
                onChange={(e) => setNewTripName(e.target.value)}
                className="input-field"
              />
              <button type="submit" className="btn primary-btn">🚀 Create Trip</button>
            </form>
          </div>

          {/* Join Trip */}
          <div className="card">
            <div className="card-header">
              <div className="card-icon blue">🔗</div>
              <div>
                <h3>Join a Trip</h3>
                <p className="card-desc">Enter a Trip ID to join</p>
              </div>
            </div>
            <form onSubmit={handleJoinTrip}>
              <input
                type="text"
                placeholder="Paste Trip ID here"
                value={joinTripId}
                onChange={(e) => setJoinTripId(e.target.value)}
                className="input-field"
              />
              <button type="submit" className="btn secondary-btn">🎯 Join Trip</button>
            </form>
          </div>

          {/* How it works */}
          <div className="card">
            <div className="card-header">
              <div className="card-icon orange">💡</div>
              <div><h3>How it works</h3></div>
            </div>
            <div className="how-steps">
              {[
                ["1", "Create & Share", "Create a trip and share the Trip ID with friends"],
                ["2", "Chat & Discuss", "Everyone chats about budget, dates and vibes"],
                ["3", "AI Recommends", "AI analyzes preferences and suggests destinations"],
                ["4", "Vote & Decide", "Rank choices and let AI declare the winner"],
              ].map(([num, title, desc]) => (
                <div key={num} className="how-step">
                  <div className="how-step-num">{num}</div>
                  <div className="how-step-text">
                    <strong>{title}</strong>
                    <span>{desc}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </aside>

        {/* ── Main Content ── */}
        <main className="dashboard-main">
          {/* Stats */}
          <div className="stats-bar">
            <div className="stat-card">
              <div className="stat-icon purple">🗺️</div>
              <div className="stat-info">
                <div className="stat-number">{trips.length}</div>
                <div className="stat-label">Total Trips</div>
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-icon blue">🗳️</div>
              <div className="stat-info">
                <div className="stat-number">{counts["Voting"] || 0}</div>
                <div className="stat-label">Voting Now</div>
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-icon green">✅</div>
              <div className="stat-info">
                <div className="stat-number">{counts["Completed"] || 0}</div>
                <div className="stat-label">Completed</div>
              </div>
            </div>
          </div>

          {/* Trip List */}
          <div className="section-header">
            <div className="section-title">
              Your Trips
              {trips.length > 0 && <span className="section-badge">{trips.length}</span>}
            </div>
          </div>

          {loading ? (
            <div className="empty-state">
              <span className="empty-state-icon">⏳</span>
              <h4>Loading your trips...</h4>
            </div>
          ) : trips.length === 0 ? (
            <div className="empty-state">
              <span className="empty-state-icon">🗺️</span>
              <h4>No trips yet</h4>
              <p>Create a trip or join one using a Trip ID from the sidebar</p>
            </div>
          ) : (
            <div className="trip-grid">
              {trips.map((trip) => {
                const sc = statusConfig[trip.status] || { label: trip.status, icon: "✈️" };
                const memberCount = trip.members?.length || 1;
                return (
                  <div key={trip._id} className="trip-card">
                    <div className={`trip-card-accent ${trip.status.toLowerCase()}`} />
                    <div className="trip-card-body">
                      <div className="trip-card-top">
                        <div className="trip-card-emoji">{tripEmoji(trip.trip_name)}</div>
                        <div className="trip-card-info">
                          <div className="trip-card-name">{trip.trip_name}</div>
                          <div className="trip-card-meta">
                            <span className={`status-badge ${trip.status.toLowerCase()}`}>
                              {sc.icon} {sc.label}
                            </span>
                            <span className="trip-card-members">
                              👥 {memberCount} member{memberCount !== 1 ? "s" : ""}
                            </span>
                          </div>
                        </div>
                      </div>
                      <div className="trip-card-id">
                        <span className="trip-card-id-label">ID</span>
                        <span className="trip-card-id-value">{trip._id}</span>
                        <button
                          className={`copy-btn ${copiedId === trip._id ? "copied" : ""}`}
                          onClick={() => copyTripId(trip._id)}
                        >
                          {copiedId === trip._id ? "✓ Copied" : "Copy"}
                        </button>
                      </div>
                    </div>
                    <div className="trip-card-footer">
                      <span className="trip-card-footer-info">
                        {trip.status === "Completed" ? "🎉 Trip completed" :
                         trip.status === "Voting" ? "🗳️ Voting in progress" :
                         trip.status === "AI_Generating" ? "🤖 AI generating..." :
                         "💬 Discuss & plan"}
                      </span>
                      <button className="btn enter-btn" onClick={() => onEnterRoom(trip._id)}>
                        Open →
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
