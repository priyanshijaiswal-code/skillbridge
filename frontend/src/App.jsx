import { useEffect, useState } from "react";

const API_URL = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

// ── Shared sub-components ─────────────────────────────────────────────────────

function SkillList({ title, items, tone = "neutral" }) {
  return (
    <section className={`result-card ${tone}`}>
      <h3>{title}</h3>
      {items?.length
        ? <div className="chips">{items.map((item, idx) => <span className="chip" key={`${item}-${idx}`}>{item}</span>)}</div>
        : <p className="empty">None identified.</p>}
    </section>
  );
}

function ScoreBreakdown({ breakdown }) {
  if (!breakdown) return null;
  return (
    <div className="breakdown">
      <div className="breakdown-item">
        <span>Required skills</span>
        <strong>{breakdown.required_skills_points}<small>/70</small></strong>
      </div>
      <div className="breakdown-item">
        <span>Preferred skills</span>
        <strong>{breakdown.preferred_skills_points}<small>/20</small></strong>
      </div>
      <div className="breakdown-item">
        <span>Experience depth</span>
        <strong>{breakdown.experience_depth_points}<small>/10</small></strong>
      </div>
    </div>
  );
}

// ── Results section ───────────────────────────────────────────────────────────

function Results({ analysis }) {
  const { result } = analysis;
  return (
    <section className="results" aria-live="polite">
      <div className="score-card">
        <div className="score-ring" style={{ "--score": `${result.overall_match_score}%` }}>
          <strong>{result.overall_match_score}</strong>
          <span>/100</span>
        </div>
        <div className="score-detail">
          <p className="eyebrow">Overall match</p>
          <h2>Your competency analysis</h2>
          <p className="score-file">Based on <strong>{analysis.resume_filename}</strong></p>
          <ScoreBreakdown breakdown={result.score_breakdown} />
        </div>
      </div>
      <div className="grid">
        <SkillList title="Strong matches" items={result.matched_skills} tone="match" />
        <SkillList title="Missing skills" items={result.missing_skills} tone="gap" />
        <section className="result-card weak">
          <h3>Skills to strengthen</h3>
          {result.weak_skills?.length
            ? <ul className="weak-list">
                {result.weak_skills.map(({ skill, reasoning }, idx) =>
                  <li key={`${skill}-${idx}`}><strong>{skill}</strong><span>{reasoning}</span></li>
                )}
              </ul>
            : <p className="empty">None identified.</p>}
        </section>
        <section className="result-card suggestions">
          <h3>Recommended next steps</h3>
          <ol>{result.improvement_suggestions.map((s, idx) => <li key={`${s}-${idx}`}>{s}</li>)}</ol>
        </section>
      </div>
    </section>
  );
}

// ── Metrics dashboard ─────────────────────────────────────────────────────────

function MetricsPanel({ metrics, user }) {
  if (!metrics) return null;
  const { score_distribution: dist } = metrics;
  const totalDist = (dist.low + dist.fair + dist.good + dist.strong) || 1;
  const bars = [
    { label: "Strong 75-100", key: "strong", color: "#29613e" },
    { label: "Good   50-74",  key: "good",   color: "#4a8f63" },
    { label: "Fair   25-49",  key: "fair",   color: "#e8a94a" },
    { label: "Low     0-24",  key: "low",    color: "#b34731" },
  ];

  return (
    <section className="metrics">
      <p className="eyebrow">Personal insights for @{user}</p>
      <h2>My Performance Dashboard</h2>

      <div className="metrics-stats">
        <div className="metric-stat">
          <strong>{metrics.total_analyses}</strong>
          <span>Total analyses</span>
        </div>
        <div className="metric-stat">
          <strong>{metrics.avg_score}</strong>
          <span>Average score</span>
        </div>
        <div className="metric-stat">
          <strong>{metrics.recent_count}</strong>
          <span>Last 7 days</span>
        </div>
      </div>

      <div className="metrics-charts">
        {/* Score distribution bar chart */}
        <div className="metric-card">
          <h3>My score distribution</h3>
          {bars.map(({ label, key, color }) => (
            <div className="dist-row" key={key}>
              <span className="dist-label">{label}</span>
              <div className="dist-bar-bg">
                <div
                  className="dist-bar"
                  style={{ width: `${(dist[key] / totalDist) * 100}%`, background: color }}
                />
              </div>
              <span className="dist-count">{dist[key]}</span>
            </div>
          ))}
        </div>

        {/* Top missing skills */}
        <div className="metric-card">
          <h3>Most frequent skill gaps</h3>
          <div className="skill-freq-list">
            {metrics.top_missing_skills.slice(0, 6).map(({ skill, count }) => (
              <div className="skill-freq gap" key={skill}>
                <span>{skill}</span>
                <strong>{count}</strong>
              </div>
            ))}
            {!metrics.top_missing_skills.length && <p className="empty">No gaps recorded yet.</p>}
          </div>
        </div>

        {/* Top matched skills */}
        <div className="metric-card">
          <h3>My top matched skills</h3>
          <div className="skill-freq-list">
            {metrics.top_matched_skills.slice(0, 6).map(({ skill, count }) => (
              <div className="skill-freq match" key={skill}>
                <span>{skill}</span>
                <strong>{count}</strong>
              </div>
            ))}
            {!metrics.top_matched_skills.length && <p className="empty">No skills recorded yet.</p>}
          </div>
        </div>
      </div>
    </section>
  );
}

// ── Auth Modal ────────────────────────────────────────────────────────────────

function AuthModal({ isOpen, onClose, onAuthSuccess }) {
  const [isRegister, setIsRegister] = useState(false);
  const [userId, setUserId] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);

  if (!isOpen) return null;

  async function handleAuth(e) {
    e.preventDefault();
    setError("");
    setAuthLoading(true);

    const endpoint = isRegister ? "/auth/register" : "/auth/login";
    try {
      const res = await fetch(`${API_URL}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: userId, password }),
        credentials: "include",
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Authentication failed.");
      }
      onAuthSuccess(data.user_id);
      setPassword("");
      setError("");
      onClose();
    } catch (err) {
      setError(err.message || "An error occurred");
    } finally {
      setAuthLoading(false);
    }
  }

  function handleClose() {
    setPassword("");
    setError("");
    onClose();
  }

  return (
    <div className="modal-overlay" onClick={handleClose}>
      <div className="modal-content" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>{isRegister ? "Create Account" : "Sign In"}</h2>
          <button className="modal-close" type="button" onClick={handleClose}>x</button>
        </div>

        <div className="auth-tabs">
          <button
            type="button"
            className={`auth-tab ${!isRegister ? "active" : ""}`}
            onClick={() => { setIsRegister(false); setError(""); }}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`auth-tab ${isRegister ? "active" : ""}`}
            onClick={() => { setIsRegister(true); setError(""); }}
          >
            Register
          </button>
        </div>

        {error && <div className="auth-error">{error}</div>}

        <form onSubmit={handleAuth} className="auth-form">
          <div className="field">
            <label htmlFor="authUserId">Username / User ID</label>
            <input
              id="authUserId"
              value={userId}
              onChange={(e) => setUserId(e.target.value)}
              placeholder="e.g. priyanshi_dev"
              required
              minLength={isRegister ? 3 : 1}
              maxLength={128}
            />
          </div>
          <div className="field">
            <label htmlFor="authPassword">Password</label>
            <input
              id="authPassword"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              required
              minLength={isRegister ? 6 : 1}
              maxLength={128}
            />
          </div>
          <button className="primary" type="submit" disabled={authLoading}>
            {authLoading ? "Processing..." : isRegister ? "Create Account ->" : "Sign In ->"}
          </button>
        </form>
        <div className="auth-divider"><span>or</span></div>
        <button className="google-button" type="button" onClick={() => window.location.assign(`${API_URL}/auth/google/login`)}>
          Continue with Google
        </button>
      </div>
    </div>
  );
}

// ── Root app ──────────────────────────────────────────────────────────────────

export default function App() {
  const [currentUser, setCurrentUser] = useState("");
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [jobDescription, setJobDescription] = useState("");
  const [resume, setResume] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [history, setHistory] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [showMetrics, setShowMetrics] = useState(false);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    async function restoreSession() {
      try {
        const response = await fetch(`${API_URL}/auth/me`, { credentials: "include" });
        if (response.ok) setCurrentUser((await response.json()).user_id);
      } catch { /* User can still sign in manually if the API is unavailable. */ }
    }
    restoreSession();
  }, []);

  useEffect(() => {
    if (currentUser) loadHistory(true);
  }, [currentUser]);

  async function logout() {
    await fetch(`${API_URL}/auth/logout`, { method: "POST", credentials: "include" });
    setCurrentUser("");
    setHistory([]);
    setAnalysis(null);
    setMetrics(null);
    setShowMetrics(false);
    setMessage("Signed out successfully.");
  }

  async function clearHistory() {
    if (!currentUser) return;
    if (!window.confirm("Permanently delete all saved analyses for your account?")) return;
    try {
      const response = await fetch(`${API_URL}/history/${encodeURIComponent(currentUser)}`, {
        method: "DELETE",
        credentials: "include",
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Could not delete history.");
      setHistory([]);
      setAnalysis(null);
      if (showMetrics) {
        setMetrics({
          total_analyses: 0,
          avg_score: 0,
          recent_count: 0,
          score_distribution: { low: 0, fair: 0, good: 0, strong: 0 },
          top_missing_skills: [],
          top_matched_skills: [],
        });
      }
      setMessage(payload.message || "History cleared.");
    } catch (error) {
      setMessage(error.message || "Unable to delete history.");
    }
  }

  async function submit(event) {
    event.preventDefault();
    if (!currentUser) {
      setAuthModalOpen(true);
      setMessage("Please sign in or create an account to analyze your resume.");
      return;
    }
    if (!resume) return setMessage("Please select a PDF resume.");
    setLoading(true);
    setMessage("");
    setAnalysis(null);

    const body = new FormData();
    body.append("job_description", jobDescription);
    body.append("resume", resume);

    try {
      const response = await fetch(`${API_URL}/analyze`, {
        method: "POST",
        body,
        credentials: "include",
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Analysis could not be completed.");
      setAnalysis(payload);
      setMessage("Analysis saved to your account.");
      loadHistory(true);
    } catch (error) {
      setMessage(error.message || "Unable to reach SkillBridge.");
    } finally {
      setLoading(false);
    }
  }

  async function loadHistory(silent = false) {
    if (!currentUser) {
      if (!silent) setAuthModalOpen(true);
      return;
    }
    try {
      const response = await fetch(`${API_URL}/history`, {
        credentials: "include",
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Could not load history.");
      setHistory(payload.analyses);
      if (!silent) {
        setMessage(payload.analyses.length ? "History loaded." : "No saved analyses yet.");
      }
    } catch (error) {
      if (!silent) setMessage(error.message || "Unable to load history.");
    }
  }

  async function toggleMetrics() {
    if (showMetrics) { setShowMetrics(false); return; }
    if (!currentUser) {
      setAuthModalOpen(true);
      setMessage("Please sign in to view your performance dashboard.");
      return;
    }
    try {
      const response = await fetch(`${API_URL}/metrics`, {
        credentials: "include",
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Could not load metrics.");
      setMetrics(payload);
      setShowMetrics(true);
    } catch (error) {
      setMessage(error.message || "Unable to load metrics.");
    }
  }

  return (
    <main>
      <nav>
        <a className="brand" href="#top"><span>^</span> SkillBridge</a>
        <div className="nav-actions">
          {currentUser ? (
            <div className="user-badge-wrap">
              <span className="user-badge">@{currentUser}</span>
              <button className="ghost" onClick={() => loadHistory(false)}>My History</button>
              <button className="ghost ghost-danger" onClick={logout}>Sign out</button>
            </div>
          ) : (
            <button className="ghost ghost-primary" onClick={() => setAuthModalOpen(true)}>
              Sign in / Register
            </button>
          )}
          <button className={`ghost ${showMetrics ? "ghost-active" : ""}`} onClick={toggleMetrics}>
            {showMetrics ? "Hide Dashboard" : "Dashboard"}
          </button>
        </div>
      </nav>

      <header id="top">
        <p className="eyebrow">Resume intelligence, made practical</p>
        <h1>See what stands between you and your next role.</h1>
        <p className="intro">Upload your resume and compare it to any job description. SkillBridge turns the gap into an actionable plan.</p>
      </header>

      <section className="workspace">
        <form className="analyzer" onSubmit={submit}>
          {currentUser ? (
            <div className="account-tag">
              Analyzing as <strong>@{currentUser}</strong> (results save to your private history)
            </div>
          ) : (
            <div className="account-tag-guest">
              Account required - <button type="button" className="link-btn" onClick={() => setAuthModalOpen(true)}>Sign in or create account</button> to analyze and save resumes.
            </div>
          )}

          <div className="field">
            <label htmlFor="resume">Resume (PDF)</label>
            <label className="file-drop" htmlFor="resume">
              <span className="upload-icon">^</span>
              <strong>{resume ? resume.name : "Choose your resume"}</strong>
              <small>{resume ? `${Math.ceil(resume.size / 1024)} KB selected` : "PDF, up to 10 MB"}</small>
            </label>
            <input id="resume" type="file" accept="application/pdf" onChange={(e) => setResume(e.target.files?.[0] || null)} hidden />
          </div>
          <div className="field">
            <label htmlFor="jobDescription">Target job description</label>
            <textarea id="jobDescription" value={jobDescription} onChange={(e) => setJobDescription(e.target.value)} placeholder="Paste the full job description here..." minLength="30" required />
          </div>
          <button className="primary" type="submit" disabled={loading}>
            {loading ? "Analyzing your fit..." : "Analyze my fit ->"}
          </button>
          {message && (
            <p className={`message ${message.includes("saved") || message.includes("loaded") || message.includes("Welcome") || message.includes("Deleted") || message.includes("cleared") || message.includes("Signed out") ? "success" : ""}`}>
              {message}
            </p>
          )}
        </form>

        <aside>
          <span className="number">01</span>
          <h2>Evidence-based, not keyword stuffing.</h2>
          <p>SkillBridge compares demonstrated experience with the role requirements, then distinguishes missing skills from skills that need stronger proof.</p>
          <div className="mini-stat"><strong>5 areas</strong><span>of actionable feedback</span></div>
        </aside>
      </section>

      {analysis && <Results analysis={analysis} />}

      {showMetrics && <MetricsPanel metrics={metrics} user={currentUser} />}

      {history.length > 0 && (
        <section className="history">
          <div className="history-header">
            <div>
              <p className="eyebrow">Saved analyses for @{currentUser}</p>
              <h2>My History</h2>
            </div>
            <button type="button" className="ghost ghost-danger" onClick={clearHistory}>
              Clear History
            </button>
          </div>
          <div className="history-list">
            {history.map((item) => (
              <button
                key={item.analysis_id}
                onClick={() => setAnalysis({ resume_filename: item.resume_filename, result: item.result })}
              >
                <span>{item.resume_filename}</span>
                <strong>{item.result.overall_match_score}/100</strong>
                <small>{new Date(item.created_at).toLocaleDateString()}</small>
              </button>
            ))}
          </div>
        </section>
      )}

      <AuthModal
        isOpen={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        onAuthSuccess={(uid) => {
          setCurrentUser(uid);
          setMessage(`Welcome, @${uid}!`);
        }}
      />

      <footer>SkillBridge - Competency gap analysis</footer>
    </main>
  );
}
