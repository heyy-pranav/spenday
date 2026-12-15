import { useCallback, useEffect, useState } from 'react';
import aiApi from '../../services/aiApi';
import { useToast } from '../../context/ToastContext';

// AiInsightsPanel — lazily loaded dashboard panel showing stored verified messages from ai_messages.
export default function AiInsightsPanel() {
  const { notify } = useToast();
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [coldStart, setColdStart] = useState(false);
  const [error, setError] = useState('');
  const [expandedId, setExpandedId] = useState(null);

  const loadMessages = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await aiApi.listMessages(setColdStart);
      setMessages(Array.isArray(data.messages) ? data.messages : []);
    } catch (err) {
      setError(err.coldStart ? 'Starting the AI server, this can take up to a minute.' : err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMessages();
  }, [loadMessages]);

  const handleRefresh = async () => {
    setLoading(true);
    try {
      const data = await aiApi.refreshMessages();
      setMessages(Array.isArray(data.messages) ? data.messages : []);
      notify('AI insights refreshed from latest account figures', 'success');
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleMarkRead = async (messageId) => {
    try {
      await aiApi.markMessageRead(messageId);
      setMessages((prev) =>
        prev.map((m) => (m.message_id === messageId ? { ...m, read_at: new Date().toISOString() } : m))
      );
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  return (
    <section className="panel" aria-label="AI Financial Insights">
      <div className="panel-head">
        <div>
          <h2>AI Guardian Insights</h2>
        </div>
        <div className="ai-msg-actions">
          <button type="button" className="ai-btn-ghost" onClick={handleRefresh} disabled={loading}>
            Refresh
          </button>
        </div>
      </div>

      {coldStart ? (
        <div className="ai-cold-banner" role="status">
          Starting the server, this can take up to a minute...
        </div>
      ) : null}

      {error ? <p className="empty-state">{error}</p> : null}

      {loading && !messages.length ? (
        <p className="loading">Loading AI insights...</p>
      ) : !messages.length ? (
        <p className="empty-state">No verified AI insights yet. Add expenses or click Refresh.</p>
      ) : (
        <div className="ai-msg-list">
          {messages.slice(0, 5).map((msg) => {
            const isExpanded = expandedId === msg.message_id;
            return (
              <article
                key={msg.message_id}
                className={`ai-msg-card${msg.read_at ? '' : ' is-unread'}`}
              >
                <div className="ai-msg-head">
                  <div className="ai-msg-actions">
                    <span className={`ai-badge sev-${msg.severity || 'info'}`}>
                      {String(msg.kind || 'insight').toUpperCase()} · {msg.severity || 'info'}
                    </span>
                    <strong>{msg.title}</strong>
                  </div>
                  <span className="ai-badge">{msg.source === 'llm' ? 'AI Phrased' : 'Verified Template'}</span>
                </div>
                <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: '13.5px' }}>{msg.body}</p>
                <div className="ai-msg-actions">
                  <button
                    type="button"
                    className="ai-btn-ghost"
                    aria-expanded={isExpanded}
                    onClick={() => setExpandedId(isExpanded ? null : msg.message_id)}
                  >
                    {isExpanded ? 'Hide facts' : 'Why?'}
                  </button>
                  {!msg.read_at ? (
                    <button
                      type="button"
                      className="ai-btn-ghost"
                      onClick={() => handleMarkRead(msg.message_id)}
                    >
                      Mark read
                    </button>
                  ) : (
                    <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Read</span>
                  )}
                </div>
                {isExpanded ? (
                  <pre className="ai-facts-pre">{JSON.stringify(msg.facts_json || {}, null, 2)}</pre>
                ) : null}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
