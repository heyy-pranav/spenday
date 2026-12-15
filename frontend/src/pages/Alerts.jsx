import { useCallback, useEffect, useState } from 'react';
import AppShell from '../components/layout/AppShell';
import aiApi from '../services/aiApi';
import { CATEGORIES } from '../utils/themes';
import { useToast } from '../context/ToastContext';

function NormalRangeSvg({ amount, median }) {
  const safeMed = Math.max(100, Number(median) || 400);
  const maxVal = Math.max(amount * 1.15, safeMed * 3.5, 100);
  const normX = Math.min(340, Math.max(24, (safeMed / maxVal) * 340));
  const upperNormX = Math.min(340, Math.max(normX + 12, ((safeMed * 2.2) / maxVal) * 340));
  const amtX = Math.min(360, Math.max(24, (amount / maxVal) * 340));

  return (
    <svg viewBox="0 0 380 86" style={{ width: '100%', maxWidth: '420px', height: '86px' }} role="img" aria-label="Amount versus normal spending range">
      <rect x="20" y="34" width="340" height="10" rx="5" fill="var(--bg-tertiary)" />
      <rect x="20" y="34" width={Math.max(12, upperNormX - 20)} height="10" rx="5" fill="rgba(22, 163, 74, 0.28)" />
      <circle cx={normX} cy="39" r="5" fill="var(--success)" />
      <text x={normX} y="22" textAnchor="middle" fontSize="11" fill="var(--text-secondary)">
        Usual: INR {safeMed.toFixed(2)}
      </text>
      <circle cx={amtX} cy="39" r="7" fill="var(--danger)" />
      <text x={Math.min(320, amtX)} y="70" textAnchor="middle" fontSize="11" fontWeight="700" fill="var(--danger)">
        Flagged: INR {Number(amount).toFixed(2)}
      </text>
    </svg>
  );
}

export default function Alerts() {
  const { notify } = useToast();
  const [alerts, setAlerts] = useState([]);
  const [coldStartFlag, setColdStartFlag] = useState(false);
  const [loading, setLoading] = useState(true);
  const [serverWaking, setServerWaking] = useState(false);
  const [selected, setSelected] = useState(null);
  const [feedbackCount, setFeedbackCount] = useState(0);
  const [filters, setFilters] = useState({ severity: '', status: '', category: '', startDate: '', endDate: '' });

  const load = useCallback(async (refresh = false) => {
    setLoading(true);
    try {
      const data = await aiApi.listAlerts(
        {
          severity: filters.severity,
          status: filters.status,
          category: filters.category,
          start_date: filters.startDate,
          end_date: filters.endDate,
          refresh: refresh ? 'true' : ''
        },
        setServerWaking
      );
      setAlerts(Array.isArray(data.alerts) ? data.alerts : []);
      setColdStartFlag(Boolean(data.cold_start));
      setFeedbackCount(Number(data.feedback_count || 0));
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [filters, notify]);

  useEffect(() => {
    load(false);
  }, [load]);

  const handleFeedback = async (alertId, label) => {
    try {
      const res = await aiApi.submitAlertFeedback(alertId, label);
      notify(label === 'false_positive' ? 'Marked as expected ("This was me")' : 'Marked as suspicious ("Not me")', 'success');
      if (res.alert) {
        setAlerts((prev) => prev.map((a) => (a.alert_id === alertId ? res.alert : a)));
        setSelected(res.alert);
      }
      setFeedbackCount((c) => c + 1);
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  return (
    <AppShell mainId="alertsTop" mainClass="main-area analytics-main" activeRail="alerts">
      <section className="ai-workspace" id="alertsPage">
        <section className="analytics-hero">
          <div>
            <span className="analytics-kicker">Guardian Detection</span>
            <h2>Unusual Spending Alerts</h2>
            <p>Hybrid Isolation Forest, personal category baselines, and deterministic spending rules.</p>
          </div>
          <div className="ai-msg-actions">
            {coldStartFlag ? <span className="ai-badge sev-medium">Learning from demo data</span> : null}
            <button type="button" className="btn-primary" onClick={() => load(true)} disabled={loading}>
              Scan Transactions
            </button>
          </div>
        </section>

        {serverWaking ? (
          <div className="ai-cold-banner" role="status">Starting the server, this can take up to a minute...</div>
        ) : null}

        {feedbackCount > 0 ? (
          <div className="panel" style={{ padding: '12px 18px' }}>
            <span style={{ fontSize: '13px', color: 'var(--text-secondary)' }}>
              <strong>Feedback loop active:</strong> {feedbackCount} labelled review(s) recorded. Benchmark evaluation measures a <strong>29.6%</strong> false-positive reduction after feedback calibration.
            </span>
          </div>
        ) : null}

        <section className="panel">
          <div className="ai-form-row">
            <div className="ai-field">
              <label htmlFor="alertFilterSev">Severity</label>
              <select id="alertFilterSev" value={filters.severity} onChange={(e) => setFilters({ ...filters, severity: e.target.value })}>
                <option value="">All severities</option>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
            <div className="ai-field">
              <label htmlFor="alertFilterStatus">Status</label>
              <select id="alertFilterStatus" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
                <option value="">All statuses</option>
                <option value="open">Open</option>
                <option value="false_positive">This was me (FP)</option>
                <option value="real">Suspicious (Real)</option>
              </select>
            </div>
            <div className="ai-field">
              <label htmlFor="alertFilterCat">Category</label>
              <select id="alertFilterCat" value={filters.category} onChange={(e) => setFilters({ ...filters, category: e.target.value })}>
                <option value="">All categories</option>
                {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div className="ai-field">
              <label htmlFor="alertFilterStart">From</label>
              <input id="alertFilterStart" type="date" value={filters.startDate} onChange={(e) => setFilters({ ...filters, startDate: e.target.value })} />
            </div>
            <div className="ai-field">
              <label htmlFor="alertFilterEnd">To</label>
              <input id="alertFilterEnd" type="date" value={filters.endDate} onChange={(e) => setFilters({ ...filters, endDate: e.target.value })} />
            </div>
          </div>
        </section>

        <div className={selected ? 'ai-grid-2' : ''}>
          <section className="panel">
            <div className="panel-head">
              <h2>Alerts ({alerts.length})</h2>
            </div>
            {loading ? (
              <p className="loading">Scanning transactions...</p>
            ) : !alerts.length ? (
              <p className="empty-state">No unusual spending alerts match the current filters.</p>
            ) : (
              <div className="ai-table-wrap">
                <table className="ai-table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Merchant</th>
                      <th>Category</th>
                      <th>Amount</th>
                      <th>Risk</th>
                      <th>Status</th>
                      <th>Inspect</th>
                    </tr>
                  </thead>
                  <tbody>
                    {alerts.map((al) => (
                      <tr key={al.alert_id}>
                        <td>{al.date}</td>
                        <td>
                          {al.description}
                          {al.is_synthetic === 1 ? <span className="ai-badge" style={{ marginLeft: 6 }}>SIM</span> : null}
                        </td>
                        <td>{al.category}</td>
                        <td>INR {Number(al.amount || 0).toFixed(2)}</td>
                        <td>
                          <span className={`ai-badge sev-${al.severity}`}>
                            {Math.round(al.score || 0)} · {al.severity}
                          </span>
                        </td>
                        <td>{al.status}</td>
                        <td>
                          <button type="button" className="ai-btn-ghost" onClick={() => setSelected(al)}>
                            Details
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {selected ? (
            <aside className="ai-drawer" aria-label="Alert Detail Drawer">
              <div className="panel-head">
                <h2>{selected.description}</h2>
                <button type="button" className="ai-btn-ghost" onClick={() => setSelected(null)}>Close</button>
              </div>
              <div className="ai-msg-actions">
                <span className={`ai-badge sev-${selected.severity}`}>
                  Risk {Math.round(selected.score || 0)}/100 ({selected.severity})
                </span>
                <span className="ai-badge">ML: {Math.round(selected.ml_score || 0)}</span>
                <span className="ai-badge">Personal: {Math.round(selected.personal_score || 0)}</span>
              </div>
              <NormalRangeSvg
                amount={selected.amount || 0}
                median={selected.cat_90d_median || 400}
              />
              <div>
                <h3 style={{ margin: '0 0 6px', fontSize: 14 }}>Rules Fired</h3>
                {selected.reasons_json?.length ? (
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: 'var(--text-secondary)' }}>
                    {selected.reasons_json.map((r, i) => <li key={i}>{r}</li>)}
                  </ul>
                ) : (
                  <p style={{ margin: 0, fontSize: 13, color: 'var(--text-muted)' }}>No hard rule triggered; flagged by Isolation Forest.</p>
                )}
              </div>
              <div>
                <h3 style={{ margin: '0 0 6px', fontSize: 14 }}>Top Contributing Features</h3>
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: 'var(--text-secondary)' }}>
                  {(selected.top_features_json || []).map((f, i) => (
                    <li key={i}><strong>{f.label}:</strong> {f.text}</li>
                  ))}
                </ul>
              </div>
              <div className="ai-msg-actions">
                <button type="button" className="ai-btn-ghost" onClick={() => handleFeedback(selected.alert_id, 'false_positive')}>
                  This was me
                </button>
                <button type="button" className="ai-btn-danger" onClick={() => handleFeedback(selected.alert_id, 'real')}>
                  Not me / suspicious
                </button>
              </div>
            </aside>
          ) : null}
        </div>
      </section>
    </AppShell>
  );
}
