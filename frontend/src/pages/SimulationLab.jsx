import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import AppShell from '../components/layout/AppShell';
import aiApi from '../services/aiApi';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { CATEGORIES } from '../utils/themes';

const ATTACK_TYPES = [
  { id: 'I1', label: 'I1 — Spike (5-15x category norm)' },
  { id: 'I2', label: 'I2 — Duplicate charge (within minutes)' },
  { id: 'I3', label: 'I3 — Burst (8-20 rapid txns in 1h)' },
  { id: 'I4', label: 'I4 — New merchant, large amount' },
  { id: 'I5', label: 'I5 — Odd-hour late-night cluster' },
  { id: 'I6', label: 'I6 — Subscription creep (+30-100%)' },
  { id: 'I7', label: 'I7 — Decimal slip (10x / 100x)' },
  { id: 'I8', label: 'I8 — Slow burn (+20%/wk over 6w)' },
  { id: 'I9', label: 'I9 — Card-testing (tiny probes + large)' }
];

export default function SimulationLab() {
  const { isAuthenticated } = useAuth();
  const { notify } = useToast();
  const [form, setForm] = useState({
    anomaly_type: 'I1',
    intensity: '1.2',
    category: 'Food',
    persona: 'early_career',
    anchor_date: new Date().toISOString().slice(0, 10)
  });
  const [runs, setRuns] = useState([]);
  const [lastResult, setLastResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [waking, setWaking] = useState(false);

  const loadRuns = useCallback(async () => {
    if (!isAuthenticated) return;
    try {
      const data = await aiApi.listSimulationRuns(setWaking);
      setRuns(Array.isArray(data.runs) ? data.runs : []);
    } catch {
      setRuns([]);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    loadRuns();
  }, [loadRuns]);

  const handleInject = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await aiApi.injectSimulation({
        anomaly_type: form.anomaly_type,
        intensity: Number(form.intensity),
        category: form.category,
        persona: form.persona,
        anchor_date: form.anchor_date
      });
      setLastResult(res);
      notify(`Injected ${res.n_rows} synthetic row(s) (${res.anomaly_type})`, 'success');
      loadRuns();
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handlePurge = async (runId) => {
    try {
      const res = await aiApi.purgeSimulation(runId ? { run_id: runId } : { purge_all: true });
      notify(`Purged ${res.deleted_expenses} synthetic row(s) and ${res.deleted_alerts} alert(s)`, 'success');
      if (!runId) setLastResult(null);
      loadRuns();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  return (
    <AppShell mainId="simLabTop" mainClass="main-area analytics-main" activeRail="simulation-lab">
      <section className="ai-workspace" id="simulationLabPage">
        <section className="analytics-hero">
          <div>
            <span className="analytics-kicker">Evaluation Sandbox</span>
            <h2>Simulation Lab — Attack-Style Injector</h2>
            <p>Test anomaly detection against labelled I1-I9 spending anomalies without touching real training or totals.</p>
          </div>
          {isAuthenticated ? (
            <button type="button" className="ai-btn-danger" onClick={() => handlePurge(null)}>
              Purge All Synthetic
            </button>
          ) : null}
        </section>

        <div className="ai-sim-banner" role="note">
          <span>
            <strong>Simulation mode: injected transactions are synthetic, tagged, excluded from your real totals, and removable.</strong>
          </span>
        </div>

        {waking ? <div className="ai-cold-banner" role="status">Starting the server, this can take up to a minute...</div> : null}

        {!isAuthenticated ? (
          <section className="panel">
            <p className="empty-state">
              Simulation Lab requires an authenticated session.{' '}
              <Link to="/login?next=/simulation-lab" style={{ color: 'var(--border-focus)', fontWeight: 600 }}>Login or sign up</Link>
            </p>
          </section>
        ) : (
          <>
            <section className="panel">
              <div className="panel-head"><h2>Inject Synthetic Anomaly</h2></div>
              <form className="ai-form-row" onSubmit={handleInject}>
                <div className="ai-field">
                  <label htmlFor="simType">Attack Type</label>
                  <select id="simType" value={form.anomaly_type} onChange={(e) => setForm({ ...form, anomaly_type: e.target.value })}>
                    {ATTACK_TYPES.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
                  </select>
                </div>
                <div className="ai-field">
                  <label htmlFor="simIntensity">Intensity ({form.intensity}x)</label>
                  <input id="simIntensity" type="range" min="0.5" max="2.5" step="0.1" value={form.intensity} onChange={(e) => setForm({ ...form, intensity: e.target.value })} />
                </div>
                <div className="ai-field">
                  <label htmlFor="simCategory">Category</label>
                  <select id="simCategory" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                    {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </div>
                <div className="ai-field">
                  <label htmlFor="simPersona">Persona Baseline</label>
                  <select id="simPersona" value={form.persona} onChange={(e) => setForm({ ...form, persona: e.target.value })}>
                    <option value="early_career">Early Career</option>
                    <option value="student">Student</option>
                    <option value="freelancer">Freelancer</option>
                  </select>
                </div>
                <div className="ai-field">
                  <label htmlFor="simDate">Anchor Date</label>
                  <input id="simDate" type="date" value={form.anchor_date} onChange={(e) => setForm({ ...form, anchor_date: e.target.value })} />
                </div>
                <button type="submit" className="btn-primary" id="simInjectBtn" disabled={busy}>
                  {busy ? 'Injecting...' : 'Inject & Detect'}
                </button>
              </form>
            </section>

            {lastResult ? (
              <section className="panel">
                <div className="panel-head">
                  <h2>Run Result: {lastResult.run_id}</h2>
                  <div className="ai-msg-actions">
                    <span className={`ai-badge ${lastResult.detected ? 'sev-high' : 'sev-medium'}`}>
                      {lastResult.detected ? 'Detected: YES' : 'Detected: NO'}
                    </span>
                    <span className="ai-badge">TTD: {Number(lastResult.time_to_detect_s).toFixed(3)}s</span>
                  </div>
                </div>
                <div className="ai-table-wrap">
                  <table className="ai-table">
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Description</th>
                        <th>Amount</th>
                        <th>ML Score</th>
                        <th>Personal</th>
                        <th>Fused Risk</th>
                        <th>Severity</th>
                        <th>Rules &amp; Top Features</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(lastResult.rows || []).map((r) => (
                        <tr key={r.txn_id}>
                          <td>{r.date}</td>
                          <td>{r.description}</td>
                          <td>INR {Number(r.amount).toFixed(2)}</td>
                          <td>{Math.round(r.ml_score)}</td>
                          <td>{Math.round(r.personal_score)}</td>
                          <td><strong>{Math.round(r.score)}</strong></td>
                          <td><span className={`ai-badge sev-${r.severity}`}>{r.severity}</span></td>
                          <td>
                            {(r.rules_fired || []).join(', ') || 'Model-only'}
                            {r.top_features_json?.[0] ? ` — ${r.top_features_json[0].text}` : ''}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            ) : null}

            <section className="panel">
              <div className="panel-head"><h2>Injection Runs ({runs.length})</h2></div>
              {!runs.length ? (
                <p className="empty-state">No injection runs recorded yet.</p>
              ) : (
                <div className="ai-table-wrap">
                  <table className="ai-table">
                    <thead>
                      <tr>
                        <th>Run ID</th>
                        <th>Type</th>
                        <th>Rows</th>
                        <th>Detected</th>
                        <th>Time-to-Detect</th>
                        <th>Status</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {runs.map((r) => (
                        <tr key={r.run_id}>
                          <td>{r.run_id}</td>
                          <td>{r.anomaly_type}</td>
                          <td>{r.n_rows}</td>
                          <td>{r.detected ? 'Yes' : 'No'}</td>
                          <td>{r.time_to_detect_s != null ? `${Number(r.time_to_detect_s).toFixed(3)}s` : '—'}</td>
                          <td><span className="ai-badge">{r.status}</span></td>
                          <td>
                            <div className="ai-msg-actions">
                              <a className="ai-btn-ghost" href={`/api/ai/lab/runs/${encodeURIComponent(r.run_id)}/export`} style={{ textDecoration: 'none' }}>
                                Export CSV
                              </a>
                              {r.status === 'active' ? (
                                <button type="button" className="ai-btn-danger" onClick={() => handlePurge(r.run_id)}>
                                  Purge run
                                </button>
                              ) : null}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </section>
    </AppShell>
  );
}
