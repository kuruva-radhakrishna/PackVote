import { useEffect, useState } from 'react';
import Dashboard from './components/Dashboard';
import TripRoom from './components/TripRoom';
import './App.css';

function App() {
  const [user, setUser] = useState(null);
  const [currentTripId, setCurrentTripId] = useState(null); // New state for navigation

  const GOOGLE_CLIENT_ID = "591911347348-2iddicgib69eghug40ovk0995c0jfqge.apps.googleusercontent.com";
  const REDIRECT_URI = import.meta.env.VITE_REDIRECT_URI || "http://localhost:8000/auth/google/callback";
  
  const googleAuthUrl = `https://accounts.google.com/o/oauth2/v2/auth?client_id=${GOOGLE_CLIENT_ID}&redirect_uri=${REDIRECT_URI}&response_type=code&scope=openid%20email%20profile&access_type=offline`;

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const userId = params.get("user_id");
    const userName = params.get("name");

    if (userId && userName) {
      localStorage.setItem("packvote_user_id", userId);
      localStorage.setItem("packvote_user_name", userName);
      window.history.replaceState({}, document.title, "/");
      setUser({ id: userId, name: userName });
    } else {
      const storedId = localStorage.getItem("packvote_user_id");
      const storedName = localStorage.getItem("packvote_user_name");
      if (storedId) {
        setUser({ id: storedId, name: storedName });
      }
    }
  }, []);

  const handleLogout = () => {
    localStorage.removeItem("packvote_user_id");
    localStorage.removeItem("packvote_user_name");
    setUser(null);
    setCurrentTripId(null);
  };

  if (!user) {
    return (
      <div className="auth-container">
        <h1>PackVote 🧳</h1>
        <p>The AI Group Travel Consensus Engine.</p>
        <a href={googleAuthUrl} className="btn google-btn">Continue with Google</a>
      </div>
    );
  }

  // --- VIEW 3: THE TRIP ROOM ---
  if (currentTripId) {
    return (
      <TripRoom 
        tripId={currentTripId} 
        user={user} 
        onBack={() => setCurrentTripId(null)} 
      />
    );
  }

  // --- VIEW 2: DASHBOARD ---
  return (
    <Dashboard 
      user={user} 
      onLogout={handleLogout} 
      onEnterRoom={(id) => setCurrentTripId(id)} // Pass the navigation function down
    />
  );
}

export default App;