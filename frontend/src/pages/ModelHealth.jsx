import { useCallback, useEffect, useState } from 'react';
import AppShell from '../components/layout/AppShell';
import aiApi from '../services/aiApi';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

export default function ModelHealth() {
  const { isAuthenticated } = useAuth();
  const { notify } = useToast();
  const [models, setModels] = useState([]);
  const [drift, setDrift] = useState(null);
  const [loading, setLoading] = useState(true);
  const [waking, setWaking] = useState(false);
  const [job, setJob] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [m, d] = await Promise.all([
        aiApi.listModels(setWaking),
        aiApi.driftStatus(setWaking)
      ]);
      setModels(Array.isArray(m.models) ? m.models : []);
      setDrift(d);
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    load();
  }, [load]);

  const handleRetrain = async () => {
    try {
      const res = await aiApi.retrainModels();
      setJob(res);
      notify('Background model retraining started', 'info');
      const poll = window.setInterval(async () => {
        try {
          const status = await aiApi.retrainStatus(res.job_id);
          setJob(status);
          if (status.status !== 'running') {
            window.clearInterval(poll);
            if (status.status === 'completed') {
              notify('Models retrained and persisted to registry', 'success');
              load();
            } else {
              notify(status.error || 'Retraining failed', 'error');
            }
          }
        } catch {
          window.clearInterval(poll);
        }
      }, 1500);
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  return (
    <AppShell mainId="modelsTop" mainClass="main-area analytics-main" activeRail="models">
      <section className="ai-workspace" id="modelHealthPage">
        <section className="analytics-hero">
          <div>
            <span className="analytics-kicker">MLOps &amp; Governance</span>
            <h2>Model Health &amp; Distribution Drift</h2>
            <p>Versioned artifacts persisted in MongoDB model_registry (Render ephemeral-disk safe).</p>
          </div>
          {isAuthenticated ? (
            <button type="button" className="btn-primary" onClick={handleRetrain} disabled={job?.status === 'running'}>
              {job?.status === 'running' ? 'Retraining...' : 'Retrain Models'}
            </button>
          ) : (
            <span className="ai-badge">Sign in to retrain</span>
          )}
        </section>

        {waking ? <div className="ai-cold-banner" role="status">Starting the server, this can take up to a minute...</div> : null}

        {loading ? (
          <section className="panel"><p className="loading">Loading model registry and drift checks...</p></section>
        ) : (
          <>
            {drift ? (
              <section className="panel">
                <div className="panel-head">
                  <h2>KS Distribution Drift Monitor</h2>
                  <span className={`ai-badge ${drift.drift_detected ? 'sev-high' : 'sev-info'}`}>
                    {drift.status}
                  </span>
                </div>
                <p style={{ margin: '0 0 10px', fontSize: 13.5, color: 'var(--text-secondary)' }}>
                  {drift.message} Calibrated clean false-alarm rate: <strong>{Number(drift.calibrated_false_alarm_rate || 0).toFixed(3)}</strong>.
                </p>
                {drift.checks?.length ? (
                  <div className="ai-table-wrap">
                    <table className="ai-table">
                      <thead>
                        <tr>
                          <th>Metric</th>
                          <th>KS Stat</th>
                          <th>p-value</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {drift.checks.map((c) => (
                          <tr key={c.metric}>
                            <td>{c.metric}</td>
                            <td>{Number(c.ks_stat).toFixed(3)}</td>
                            <td>{Number(c.p_value).toFixed(4)}</td>
                            <td><span className={`ai-badge ${c.flagged ? 'sev-high' : 'sev-info'}`}>{c.flagged ? 'Drift' : 'Stable'}</span></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : null}
              </section>
            ) : null}

            <section className="panel">
              <div className="panel-head"><h2>Registered Models ({models.length})</h2></div>
              {!models.length ? (
                <p className="empty-state">No trained models found in the registry yet.</p>
              ) : (
                <div className="ai-table-wrap">
                  <table className="ai-table">
                    <thead>
                      <tr>
                        <th>Model</th>
                        <th>Version</th>
                        <th>Scope</th>
                        <th>Train Rows</th>
                        <th>Key Metrics</th>
                        <th>Data Hash</th>
                      </tr>
                    </thead>
                    <tbody>
                      {models.map((m) => (
                        <tr key={m.model_id}>
                          <td><strong>{m.name}</strong></td>
                          <td>{m.version}</td>
                          <td>{m.user_id}</td>
                          <td>{m.train_row_count}</td>
                          <td><code style={{ fontSize: 12 }}>{JSON.stringify(m.metrics_json || {})}</code></td>
                          <td><code style={{ fontSize: 12 }}>{String(m.train_data_hash || '').slice(0, 12)}...</code></td>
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
