import { useCallback, useEffect, useState } from 'react';
import AppShell from '../components/layout/AppShell';
import aiApi from '../services/aiApi';
import { useToast } from '../context/ToastContext';

export default function Guardian() {
  const { notify } = useToast();
  const [health, setHealth] = useState(null);
  const [goals, setGoals] = useState([]);
  const [freeCash, setFreeCash] = useState(0);
  const [loading, setLoading] = useState(true);
  const [waking, setWaking] = useState(false);

  const [goalForm, setGoalForm] = useState({
    name: '',
    target_amount: '',
    current_amount: '0',
    deadline: '2027-06-30'
  });

  const [advForm, setAdvForm] = useState({
    item_name: 'Laptop Upgrade',
    price: '45000',
    emi_months: '1',
    monthly_income: '75000',
    emergency_savings: '150000'
  });
  const [advice, setAdvice] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [h, g] = await Promise.all([
        aiApi.healthScore({}, setWaking),
        aiApi.listGoals(setWaking)
      ]);
      setHealth(h);
      setGoals(Array.isArray(g.goals) ? g.goals : []);
      setFreeCash(Number(g.free_cash_flow || h.free_cash_flow || 0));
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    load();
  }, [load]);

  const handleAddGoal = async (e) => {
    e.preventDefault();
    try {
      await aiApi.createGoal({
        name: goalForm.name.trim(),
        target_amount: Number(goalForm.target_amount),
        current_amount: Number(goalForm.current_amount || 0),
        deadline: goalForm.deadline
      });
      setGoalForm({ name: '', target_amount: '', current_amount: '0', deadline: '2027-06-30' });
      notify('Goal added', 'success');
      load();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const handleDeleteGoal = async (goalId) => {
    try {
      await aiApi.deleteGoal(goalId);
      notify('Goal removed', 'info');
      load();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const handleAdvise = async (e) => {
    e.preventDefault();
    try {
      const res = await aiApi.advisePurchase({
        item_name: advForm.item_name,
        price: Number(advForm.price),
        emi_months: Number(advForm.emi_months || 1),
        monthly_income: Number(advForm.monthly_income || 75000),
        emergency_savings: Number(advForm.emergency_savings || 150000)
      });
      setAdvice(res);
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  return (
    <AppShell mainId="guardianTop" mainClass="main-area analytics-main" activeRail="guardian">
      <section className="ai-workspace" id="guardianPage">
        <section className="analytics-hero">
          <div>
            <span className="analytics-kicker">Guardian Intelligence</span>
            <h2>Financial Health, Goals &amp; Purchase Advisor</h2>
            <p>Deterministic 5-component health scoring, goal feasibility, and purchase impact checks.</p>
          </div>
          {health ? (
            <span className="ai-badge" style={{ fontSize: 15, padding: '8px 16px' }}>
              Health Score: <strong>{Math.round(health.score)}/100</strong>
            </span>
          ) : null}
        </section>

        {waking ? <div className="ai-cold-banner" role="status">Starting the server, this can take up to a minute...</div> : null}

        {loading && !health ? (
          <section className="panel"><p className="loading">Computing health score and goals...</p></section>
        ) : (
          <>
            {health ? (
              <section className="panel">
                <div className="panel-head">
                  <h2>Health Score Breakdown ({health.month})</h2>
                  <span className="ai-badge">Free cash: INR {Number(health.free_cash_flow || 0).toFixed(2)}/mo</span>
                </div>
                <div className="ai-msg-list">
                  {(health.components || []).map((c) => (
                    <article key={c.key} className="ai-msg-card">
                      <div className="ai-msg-head">
                        <strong>{c.label} (weight {c.weight}%)</strong>
                        <span className="ai-badge">{Math.round(c.score)} / 100</span>
                      </div>
                      <div className="ai-progress-track">
                        <div className={`ai-progress-fill ${c.score < 45 ? 'exceeded' : c.score < 70 ? 'warning' : ''}`} style={{ width: `${Math.min(100, c.score)}%` }} />
                      </div>
                      <p style={{ margin: 0, fontSize: 12.5, color: 'var(--text-secondary)' }}>{c.reason}</p>
                    </article>
                  ))}
                </div>
              </section>
            ) : null}

            <div className="ai-grid-2">
              <section className="panel">
                <div className="panel-head">
                  <h2>Savings Goals</h2>
                  <span className="ai-badge">Cashflow: INR {freeCash.toFixed(0)}/mo</span>
                </div>
                <form className="ai-form-row" onSubmit={handleAddGoal} style={{ marginBottom: 14 }}>
                  <div className="ai-field">
                    <label htmlFor="goalName">Goal</label>
                    <input id="goalName" required placeholder="Emergency Fund" value={goalForm.name} onChange={(e) => setGoalForm({ ...goalForm, name: e.target.value })} />
                  </div>
                  <div className="ai-field">
                    <label htmlFor="goalTarget">Target (INR)</label>
                    <input id="goalTarget" type="number" min="1" required value={goalForm.target_amount} onChange={(e) => setGoalForm({ ...goalForm, target_amount: e.target.value })} />
                  </div>
                  <div className="ai-field">
                    <label htmlFor="goalSaved">Saved (INR)</label>
                    <input id="goalSaved" type="number" min="0" value={goalForm.current_amount} onChange={(e) => setGoalForm({ ...goalForm, current_amount: e.target.value })} />
                  </div>
                  <div className="ai-field">
                    <label htmlFor="goalDeadline">Deadline</label>
                    <input id="goalDeadline" type="date" required value={goalForm.deadline} onChange={(e) => setGoalForm({ ...goalForm, deadline: e.target.value })} />
                  </div>
                  <button type="submit" className="btn-primary">Add Goal</button>
                </form>

                {!goals.length ? (
                  <p className="empty-state">No goals yet. Add one above to track monthly savings requirements.</p>
                ) : (
                  <div className="ai-msg-list">
                    {goals.map((g) => (
                      <article key={g.goal_id} className="ai-msg-card">
                        <div className="ai-msg-head">
                          <strong>{g.name}</strong>
                          <div className="ai-msg-actions">
                            <span className={`ai-badge status-${g.status}`}>{g.status.replace('_', ' ')}</span>
                            <button type="button" className="ai-btn-ghost" onClick={() => handleDeleteGoal(g.goal_id)}>Delete</button>
                          </div>
                        </div>
                        <div className="ai-progress-track">
                          <div className="ai-progress-fill" style={{ width: `${Math.min(100, g.pct_complete || 0)}%` }} />
                        </div>
                        <p style={{ margin: 0, fontSize: 12.5, color: 'var(--text-secondary)' }}>
                          INR {Number(g.current_amount).toFixed(2)} / INR {Number(g.target_amount).toFixed(2)} · Need INR {Number(g.required_monthly_saving).toFixed(2)}/mo by {g.deadline}
                        </p>
                      </article>
                    ))}
                  </div>
                )}
              </section>

              <section className="panel">
                <div className="panel-head"><h2>Smart Purchase Advisor</h2></div>
                <form className="ai-form-row" onSubmit={handleAdvise} style={{ marginBottom: 14 }}>
                  <div className="ai-field">
                    <label htmlFor="advItem">Item</label>
                    <input id="advItem" required value={advForm.item_name} onChange={(e) => setAdvForm({ ...advForm, item_name: e.target.value })} />
                  </div>
                  <div className="ai-field">
                    <label htmlFor="advPrice">Price (INR)</label>
                    <input id="advPrice" type="number" min="1" required value={advForm.price} onChange={(e) => setAdvForm({ ...advForm, price: e.target.value })} />
                  </div>
                  <div className="ai-field">
                    <label htmlFor="advEmi">EMI Months</label>
                    <input id="advEmi" type="number" min="1" max="60" value={advForm.emi_months} onChange={(e) => setAdvForm({ ...advForm, emi_months: e.target.value })} />
                  </div>
                  <div className="ai-field">
                    <label htmlFor="advIncome">Monthly Income</label>
                    <input id="advIncome" type="number" min="1" value={advForm.monthly_income} onChange={(e) => setAdvForm({ ...advForm, monthly_income: e.target.value })} />
                  </div>
                  <div className="ai-field">
                    <label htmlFor="advEmergency">Emergency Fund</label>
                    <input id="advEmergency" type="number" min="0" value={advForm.emergency_savings} onChange={(e) => setAdvForm({ ...advForm, emergency_savings: e.target.value })} />
                  </div>
                  <button type="submit" className="btn-primary">Check Affordability</button>
                </form>

                {advice ? (
                  <div className="ai-msg-card is-unread">
                    <div className="ai-msg-head">
                      <strong>{advice.item_name} — INR {Number(advice.price).toFixed(2)}</strong>
                      <span className={`ai-badge verdict-${advice.verdict}`}>{advice.verdict.replaceAll('_', ' ')}</span>
                    </div>
                    <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: 'var(--text-secondary)' }}>
                      <li>Monthly outflow: INR {Number(advice.monthly_outflow).toFixed(2)} ({advice.emi_months} mo)</li>
                      <li>Free cash after purchase: INR {Number(advice.free_cash_after).toFixed(2)} (was INR {Number(advice.free_cash_before).toFixed(2)})</li>
                      <li>Remaining monthly budget after: INR {Number(advice.remaining_budget_after).toFixed(2)}</li>
                      <li>Emergency fund runway: {advice.emergency_fund_months_before} mo → {advice.emergency_fund_months_after} mo</li>
                      <li>Goal timeline impact: up to {advice.max_goal_delay_days} day(s) delay</li>
                    </ul>
                  </div>
                ) : (
                  <p className="empty-state">Enter an item price to calculate deterministic budget and goal impact.</p>
                )}
              </section>
            </div>
          </>
        )}
      </section>
    </AppShell>
  );
}
