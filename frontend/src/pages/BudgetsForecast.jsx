import { useCallback, useEffect, useState } from 'react';
import AppShell from '../components/layout/AppShell';
import aiApi from '../services/aiApi';
import { useToast } from '../context/ToastContext';

function ForecastBandSvg({ categories }) {
  if (!categories.length) return <p className="empty-state">No category forecasts available yet.</p>;
  const width = 760;
  const height = 260;
  const left = 64;
  const top = 26;
  const plotW = 660;
  const plotH = 180;
  const maxVal = Math.max(...categories.map((c) => Number(c.p90 || 0)), 100);
  const step = plotW / Math.max(categories.length, 1);

  return (
    <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: 'auto' }} role="img" aria-label="Category forecast p10 to p90 band chart">
      {[0, 0.5, 1].map((f) => {
        const y = top + plotH * (1 - f);
        return (
          <g key={f}>
            <line x1={left} x2={left + plotW} y1={y} y2={y} stroke="var(--chart-grid)" strokeDasharray="3 3" />
            <text x={left - 8} y={y + 4} textAnchor="end" fontSize="11" fill="var(--chart-axis)">
              {Math.round(maxVal * f)}
            </text>
          </g>
        );
      })}
      {categories.map((c, idx) => {
        const cx = left + step * idx + step / 2;
        const y10 = top + plotH - (Number(c.p10 || 0) / maxVal) * plotH;
        const y50 = top + plotH - (Number(c.p50 || 0) / maxVal) * plotH;
        const y90 = top + plotH - (Number(c.p90 || 0) / maxVal) * plotH;
        return (
          <g key={c.category}>
            <line x1={cx} x2={cx} y1={y90} y2={y10} stroke="rgba(37, 99, 235, 0.35)" strokeWidth="14" strokeLinecap="round" />
            <circle cx={cx} cy={y50} r="5.5" fill="#2563EB">
              <title>{`${c.category}: p10 ${Number(c.p10).toFixed(2)}, p50 ${Number(c.p50).toFixed(2)}, p90 ${Number(c.p90).toFixed(2)}`}</title>
            </circle>
            <text x={cx} y={top + plotH + 22} textAnchor="middle" fontSize="11" fill="var(--text-secondary)">
              {c.category}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export default function BudgetsForecast({ defaultTab = 'budgets' }) {
  const { notify } = useToast();
  const [tab, setTab] = useState(defaultTab);
  const [budgetData, setBudgetData] = useState(null);
  const [forecastData, setForecastData] = useState(null);
  const [edits, setEdits] = useState({});
  const [loading, setLoading] = useState(true);
  const [waking, setWaking] = useState(false);

  useEffect(() => {
    setTab(defaultTab);
  }, [defaultTab]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [b, f] = await Promise.all([
        aiApi.budgetsStatus(undefined, setWaking),
        aiApi.forecast(undefined, setWaking)
      ]);
      setBudgetData(b);
      setForecastData(f);
      const initEdits = {};
      (b.categories || []).forEach((c) => { initEdits[c.category] = String(c.limit_amount); });
      setEdits(initEdits);
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSaveLimit = async (category) => {
    const val = Number(edits[category]);
    if (Number.isNaN(val) || val < 0) {
      notify('Enter a valid non-negative limit', 'error');
      return;
    }
    try {
      await aiApi.saveBudget({
        category,
        month: budgetData.month,
        limit_amount: val,
        alert_threshold_pct: 80
      });
      notify(`Updated ${category} budget to INR ${val.toFixed(2)}`, 'success');
      load();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  return (
    <AppShell mainId="budgetsTop" mainClass="main-area analytics-main" activeRail={tab === 'forecast' ? 'forecast' : 'budgets'}>
      <section className="ai-workspace" id="budgetsForecastPage">
        <section className="analytics-hero">
          <div>
            <span className="analytics-kicker">Planning & Prediction</span>
            <h2>{tab === 'budgets' ? 'Category Budgets & Pace Alerts' : 'Expense Forecast (p10 - p90)'}</h2>
            <p>Monitor pace-based budget overshoots and backtested monthly expense intervals.</p>
          </div>
          <div className="analytics-range" role="tablist" aria-label="Budgets or Forecast">
            <button type="button" role="tab" aria-selected={tab === 'budgets'} className={tab === 'budgets' ? 'active' : ''} onClick={() => setTab('budgets')}>
              Budgets
            </button>
            <button type="button" role="tab" aria-selected={tab === 'forecast'} className={tab === 'forecast' ? 'active' : ''} onClick={() => setTab('forecast')}>
              Forecast
            </button>
          </div>
        </section>

        {waking ? <div className="ai-cold-banner" role="status">Starting the server, this can take up to a minute...</div> : null}

        {loading ? (
          <section className="panel"><p className="loading">Loading budgets and forecasts...</p></section>
        ) : tab === 'budgets' && budgetData ? (
          <>
            <section className="metric-strip">
              <article className="metric-card">
                <div className="metric-top"><span>Month</span></div>
                <div className="metric-bottom"><strong>{budgetData.month}</strong></div>
              </article>
              <article className="metric-card">
                <div className="metric-top"><span>Spent</span></div>
                <div className="metric-bottom"><strong>INR {Number(budgetData.total_spent || 0).toFixed(2)}</strong></div>
              </article>
              <article className="metric-card">
                <div className="metric-top"><span>Total Limit</span></div>
                <div className="metric-bottom"><strong>INR {Number(budgetData.total_limit || 0).toFixed(2)}</strong></div>
              </article>
              <article className="metric-card">
                <div className="metric-top"><span>Projected EOM</span></div>
                <div className="metric-bottom"><strong>INR {Number(budgetData.total_projected || 0).toFixed(2)}</strong></div>
              </article>
            </section>

            <section className="panel">
              <div className="panel-head"><h2>Per-Category Budgets</h2></div>
              <div className="ai-msg-list">
                {(budgetData.categories || []).map((c) => (
                  <article key={c.category} className="ai-msg-card">
                    <div className="ai-msg-head">
                      <div className="ai-msg-actions">
                        <strong>{c.category}</strong>
                        <span className={`ai-badge status-${c.state}`}>
                          {c.state.replace('_', ' ')} ({Math.round(c.pct_used)}%)
                        </span>
                      </div>
                      <div className="ai-msg-actions">
                        <input
                          type="number"
                          aria-label={`${c.category} budget limit`}
                          value={edits[c.category] ?? ''}
                          onChange={(e) => setEdits({ ...edits, [c.category]: e.target.value })}
                          style={{ width: 110, padding: '6px 10px', borderRadius: 10, border: '1px solid var(--border-default)' }}
                        />
                        <button type="button" className="ai-btn-ghost" onClick={() => handleSaveLimit(c.category)}>Save</button>
                      </div>
                    </div>
                    <div className="ai-progress-track">
                      <div className={`ai-progress-fill ${c.state}`} style={{ width: `${Math.min(100, c.pct_used)}%` }} />
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, fontSize: 12.5, color: 'var(--text-secondary)' }}>
                      <span>Spent: INR {Number(c.spent).toFixed(2)} / INR {Number(c.limit_amount).toFixed(2)}</span>
                      <span>
                        Projected EOM: INR {Number(c.projected_spend).toFixed(2)}
                        {c.overshoot_day ? ` (overshoot ~day ${c.overshoot_day})` : ''}
                      </span>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          </>
        ) : forecastData ? (
          <>
            <section className="metric-strip">
              <article className="metric-card">
                <div className="metric-top"><span>Next Month ({forecastData.target_month}) p50</span></div>
                <div className="metric-bottom"><strong>INR {Number(forecastData.total_forecast?.p50 || 0).toFixed(2)}</strong></div>
              </article>
              <article className="metric-card">
                <div className="metric-top"><span>Likely Band (p10 - p90)</span></div>
                <div className="metric-bottom">
                  <strong>INR {Number(forecastData.total_forecast?.p10 || 0).toFixed(0)} - {Number(forecastData.total_forecast?.p90 || 0).toFixed(0)}</strong>
                </div>
              </article>
              <article className="metric-card">
                <div className="metric-top"><span>Rest of Current Month</span></div>
                <div className="metric-bottom"><strong>INR {Number(forecastData.total_forecast?.projected_rest_of_month || 0).toFixed(2)}</strong></div>
              </article>
              <article className="metric-card">
                <div className="metric-top"><span>Backtest Winner</span></div>
                <div className="metric-bottom"><strong>{forecastData.backtest?.winner || 'robust_run_rate'}</strong></div>
              </article>
            </section>

            <section className="panel">
              <div className="panel-head">
                <h2>Category Prediction Intervals (p10 / p50 / p90)</h2>
                <span className="ai-badge">Model: {forecastData.total_forecast?.model_name}</span>
              </div>
              <ForecastBandSvg categories={forecastData.by_category || []} />
              <p style={{ margin: '10px 0 0', fontSize: 12.5, color: 'var(--text-secondary)' }}>
                Rolling-origin backtest ({forecastData.backtest?.folds || 0} folds): Ladder MAE INR {Number(forecastData.backtest?.models?.ladder?.mae || 0).toFixed(2)} (sMAPE {Number(forecastData.backtest?.models?.ladder?.smape || 0).toFixed(1)}%, coverage {Number(forecastData.backtest?.models?.ladder?.coverage || 0).toFixed(3)}) vs Naive last-month MAE INR {Number(forecastData.backtest?.models?.naive_last_month?.mae || 0).toFixed(2)} &amp; 3M Moving Avg MAE INR {Number(forecastData.backtest?.models?.moving_avg_3m?.mae || 0).toFixed(2)}.
              </p>
            </section>
          </>
        ) : null}
      </section>
    </AppShell>
  );
}
