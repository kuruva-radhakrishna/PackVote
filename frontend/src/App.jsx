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
        <div className="auth-left">
          <div className="auth-left-content">
            <span className="auth-left-logo">🧳</span>
            <h1>PackVote</h1>
            <p>The AI-powered group travel consensus engine that makes everyone happy.</p>
            <div className="auth-left-features">
              {[
                ["🤖", "AI Negotiation", "Semantic AI finds the perfect compromise"],
                ["💬", "Group Chat", "Real-time chat with smart preference extraction"],
                ["🗳️", "Fair Voting", "Ranked choice voting for democratic decisions"],
                ["✨", "Explainable AI", "Know exactly why each place was recommended"],
              ].map(([icon, title, desc]) => (
                <div key={title} className="auth-left-feature">
                  <span className="auth-left-feature-icon">{icon}</span>
                  <div className="auth-left-feature-text">
                    <strong>{title}</strong>
                    <span>{desc}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
        <div className="auth-right">
          <div className="auth-card">
            <div className="auth-card-header">
              <h2>Welcome back 👋</h2>
              <p>Sign in to plan your next group adventure</p>
            </div>
            <a href={googleAuthUrl} className="btn google-btn">
              <svg className="google-icon" viewBox="0 0 24 24">
                <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
                <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
              </svg>
              Continue with Google
            </a>
            <p className="auth-footer">By signing in you agree to our terms of service</p>
          </div>
        </div>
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

  return (
    <Dashboard 
      user={user} 
      onLogout={handleLogout} 
      onEnterRoom={(id) => setCurrentTripId(id)}
    />
  );
}

export default App;