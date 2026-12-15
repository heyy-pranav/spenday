import { useState } from 'react';
import { Link } from 'react-router-dom';
import AppShell from '../components/layout/AppShell';
import aiApi from '../services/aiApi';
import { useAuth } from '../context/AuthContext';

const SUGGESTED = [
  'How much did I spend by category this month?',
  'What are my top merchants over the last 3 months?',
  'Am I at risk of exceeding any category budget?',
  'What is my expense forecast for next month?',
  'Can I afford a INR 12000 purchase right now?'
];

export default function Assistant() {
  const { isAuthenticated } = useAuth();
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  const [waking, setWaking] = useState(false);
  const [unconfiguredNote, setUnconfiguredNote] = useState('');
  const [modelBadge, setModelBadge] = useState('Tool-grounded');

  const sendQuestion = async (text) => {
    const q = (text ?? question).trim();
    if (!q || busy) return;
    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    if (!text) setQuestion('');
    setBusy(true);
    try {
      const res = await aiApi.assistantChat(q, setWaking);
      if (res.configured === false) {
        setUnconfiguredNote(res.status_message || 'AI assistant is not configured (no LLM_API_KEY set).');
      } else {
        setUnconfiguredNote('');
        if (res.model) setModelBadge(`${res.model} · Tool-grounded`);
      }
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: res.answer,
          citations: res.citations || [],
          source: res.source
        }
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: err.message, citations: [], source: 'error' }
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AppShell mainId="assistantTop" mainClass="main-area analytics-main" activeRail="assistant">
      <section className="ai-workspace" id="assistantPage">
        <section className="analytics-hero">
          <div>
            <span className="analytics-kicker">Grounded Q&amp;A</span>
            <h2>Personal Finance Assistant</h2>
            <p>Uses fixed read-only, user-scoped account tools — never invents figures or runs free SQL.</p>
          </div>
          <span className="ai-badge">{modelBadge}</span>
        </section>

        {waking ? <div className="ai-cold-banner" role="status">Starting the server, this can take up to a minute...</div> : null}

        {!isAuthenticated ? (
          <section className="panel">
            <p className="empty-state">
              Sign in to query your personal spending tools securely.{' '}
              <Link to="/login?next=/assistant" style={{ color: 'var(--border-focus)', fontWeight: 600 }}>Login or sign up</Link>
            </p>
          </section>
        ) : (
          <section className="panel">
            {unconfiguredNote ? (
              <div className="ai-cold-banner" style={{ marginBottom: 12 }}>
                <strong>AI assistant is not configured:</strong> {unconfiguredNote} Deterministic tool-backed summaries are shown below.
              </div>
            ) : null}

            <div className="ai-chip-row" style={{ marginBottom: 14 }}>
              {SUGGESTED.map((s) => (
                <button key={s} type="button" className="ai-chip-btn" onClick={() => sendQuestion(s)}>
                  {s}
                </button>
              ))}
            </div>

            <div className="ai-chat-log" aria-live="polite">
              {!messages.length ? (
                <p className="empty-state">Ask a question above or click one of the suggested prompts.</p>
              ) : (
                messages.map((m, idx) => (
                  <div key={idx} className={`ai-chat-bubble ${m.role === 'user' ? 'is-user' : 'is-assistant'}`}>
                    <div>{m.text}</div>
                    {m.citations?.length ? (
                      <div style={{ marginTop: 6, fontSize: 11.5, color: 'var(--text-muted)' }}>
                        {m.citations.join(' · ')}
                      </div>
                    ) : null}
                  </div>
                ))
              )}
            </div>

            <form
              className="ai-form-row"
              style={{ marginTop: 14 }}
              onSubmit={(e) => {
                e.preventDefault();
                sendQuestion();
              }}
            >
              <div className="ai-field" style={{ flex: 1 }}>
                <label htmlFor="assistantInput">Ask about your spending, budgets, forecast, or goals</label>
                <input
                  id="assistantInput"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="e.g. How much did I spend by category this month?"
                />
              </div>
              <button type="submit" className="btn-primary" disabled={busy}>
                {busy ? 'Thinking...' : 'Ask'}
              </button>
            </form>
            <p style={{ margin: '10px 0 0', fontSize: 11.5, color: 'var(--text-muted)' }}>
              Informational only — not financial, tax, or legal advice.
            </p>
          </section>
        )}
      </section>
    </AppShell>
  );
}
