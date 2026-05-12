import { useState, useEffect } from "react";
import "./Dashboard.css";

export default function Dashboard({ user, onLogout, onEnterRoom }) {
  const [trips, setTrips] = useState([]);
  const [loading, setLoading] = useState(true);
  const [newTripName, setNewTripName] = useState("");
  const [joinTripId, setJoinTripId] = useState("");

  // Make sure this matches your FastAPI port!
 const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

  // Fetch trips when the component loads
  useEffect(() => {
    fetchTrips();
  }, []);

  const fetchTrips = async () => {
    try {
      const response = await fetch(`${API_URL}/users/${user.id}/trips`);
      if (response.ok) {
        const data = await response.json();
        
        // DEFENSIVE CHECK: Make absolutely sure we are setting an Array
        const tripsArray = Array.isArray(data) ? data : (data.trips || []);
        
        setTrips(tripsArray);
      }
    } catch (error) {
      console.error("Failed to fetch trips:", error);
      setTrips([]); // Fallback to empty array on error
    } finally {
      setLoading(false);
    }
  };

  const handleCreateTrip = async (e) => {
    e.preventDefault();
    if (!newTripName) return;

    try {
      const response = await fetch(`${API_URL}/trips/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ host_id: user.id, trip_name: newTripName }),
      });

      if (response.ok) {
        setNewTripName("");
        fetchTrips(); // Refresh the list
      }
    } catch (error) {
      console.error("Error creating trip:", error);
    }
  };

  const handleJoinTrip = async (e) => {
    e.preventDefault();
    if (!joinTripId) return;

    try {
      const response = await fetch(`${API_URL}/trips/${joinTripId}/join`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: user.id }), // user_data expected by backend
      });

      if (response.ok) {
        setJoinTripId("");
        fetchTrips(); // Refresh the list
      } else {
        alert("Trip not found or invalid ID.");
      }
    } catch (error) {
      console.error("Error joining trip:", error);
    }
  };

  return (
    <div className="dashboard-container">
      <nav className="navbar">
        <h2>PackVote 🧳</h2>
        <div className="nav-right">
          <span className="user-greeting">Welcome, {user.name}!</span>
          <button onClick={onLogout} className="btn logout-btn">
            Log Out
          </button>
        </div>
      </nav>

      <div className="dashboard-grid">
        {/* LEFT COLUMN: Actions */}
        <div className="action-column">
          <div className="card">
            <h3>Create a New Trip</h3>
            <form onSubmit={handleCreateTrip}>
              <input
                type="text"
                placeholder="E.g., Summer in Tokyo"
                value={newTripName}
                onChange={(e) => setNewTripName(e.target.value)}
                className="input-field"
              />
              <button type="submit" className="btn primary-btn">
                Create Trip
              </button>
            </form>
          </div>

          <div className="card">
            <h3>Join a Trip</h3>
            <form onSubmit={handleJoinTrip}>
              <input
                type="text"
                placeholder="Paste Trip ID here"
                value={joinTripId}
                onChange={(e) => setJoinTripId(e.target.value)}
                className="input-field"
              />
              <button type="submit" className="btn secondary-btn">
                Join Trip
              </button>
            </form>
          </div>
        </div>

        {/* RIGHT COLUMN: Trip List */}
        <div className="list-column">
          <div className="card">
            <h3>Your Trips</h3>
            {loading ? (
              <p>Loading trips...</p>
            ) : trips.length === 0 ? (
              <p className="empty-state">
                You aren't in any trips yet. Create or join one!
              </p>
            ) : (
              <ul className="trip-list">
                {trips.map((trip) => (
                  <li key={trip._id} className="trip-item">
                    <div className="trip-info">
                      <h4>{trip.trip_name}</h4>
                      <span
                        className={`status-badge ${trip.status.toLowerCase()}`}
                      >
                        {trip.status}
                      </span>
                    </div>
                    <button
                      className="btn enter-btn"
                      onClick={() => onEnterRoom(trip._id)}
                    >
                      Enter Room
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
