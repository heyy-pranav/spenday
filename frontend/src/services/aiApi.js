// API client for Spendora AI Guardian (/api/ai/*).
// All AI endpoints are lazily loaded so existing Spendora pages stay fast.

const AI_BASE = '/api/ai';

async function readJson(response) {
  const text = await response.text();
  try {
    return text ? JSON.parse(text) : {};
  } catch {
    return {};
  }
}

export async function aiRequest(path, options = {}, onColdStartChange) {
  let coldTimer = null;
  if (typeof onColdStartChange === 'function') {
    coldTimer = window.setTimeout(() => onColdStartChange(true), 3500);
  }
  try {
    const response = await fetch(`${AI_BASE}${path}`, {
      credentials: 'same-origin',
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {})
      }
    });
    const data = await readJson(response);
    if (!response.ok) {
      const err = new Error(data.detail || data.error || `Request failed (${response.status})`);
      err.status = response.status;
      err.coldStart = Boolean(data.cold_start || response.status === 503);
      throw err;
    }
    return data;
  } finally {
    if (coldTimer) window.clearTimeout(coldTimer);
    if (typeof onColdStartChange === 'function') onColdStartChange(false);
  }
}

export const aiApi = {
  categorize(payload, onCold) {
    return aiRequest('/transactions/categorize', { method: 'POST', body: JSON.stringify(payload) }, onCold);
  },
  listAlerts(params = {}, onCold) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return aiRequest(`/alerts${suffix}`, {}, onCold);
  },
  submitAlertFeedback(alertId, label) {
    return aiRequest(`/alerts/${encodeURIComponent(alertId)}/feedback`, {
      method: 'POST',
      body: JSON.stringify({ label })
    });
  },
  budgetsStatus(month, onCold) {
    const qs = month ? `?month=${encodeURIComponent(month)}` : '';
    return aiRequest(`/budgets/status${qs}`, {}, onCold);
  },
  saveBudget(payload) {
    return aiRequest('/budgets', { method: 'POST', body: JSON.stringify(payload) });
  },
  forecast(month, onCold) {
    const qs = month ? `?month=${encodeURIComponent(month)}` : '';
    return aiRequest(`/forecast${qs}`, {}, onCold);
  },
  healthScore(params = {}, onCold) {
    const qs = new URLSearchParams(params).toString();
    return aiRequest(`/health-score${qs ? `?${qs}` : ''}`, {}, onCold);
  },
  listGoals(onCold) {
    return aiRequest('/goals', {}, onCold);
  },
  createGoal(payload) {
    return aiRequest('/goals', { method: 'POST', body: JSON.stringify(payload) });
  },
  updateGoal(goalId, payload) {
    return aiRequest(`/goals/${encodeURIComponent(goalId)}`, { method: 'PATCH', body: JSON.stringify(payload) });
  },
  deleteGoal(goalId) {
    return aiRequest(`/goals/${encodeURIComponent(goalId)}`, { method: 'DELETE' });
  },
  advisePurchase(payload) {
    return aiRequest('/advisor/purchase', { method: 'POST', body: JSON.stringify(payload) });
  },
  listMessages(onCold) {
    return aiRequest('/messages', {}, onCold);
  },
  refreshMessages() {
    return aiRequest('/messages/refresh', { method: 'POST' });
  },
  markMessageRead(messageId) {
    return aiRequest(`/messages/${encodeURIComponent(messageId)}/read`, { method: 'POST' });
  },
  assistantChat(question, onCold) {
    return aiRequest('/assistant/chat', { method: 'POST', body: JSON.stringify({ question }) }, onCold);
  },
  injectSimulation(payload) {
    return aiRequest('/lab/inject', { method: 'POST', body: JSON.stringify(payload) });
  },
  purgeSimulation(payload) {
    return aiRequest('/lab/purge', { method: 'POST', body: JSON.stringify(payload) });
  },
  listSimulationRuns(onCold) {
    return aiRequest('/lab/runs', {}, onCold);
  },
  listModels(onCold) {
    return aiRequest('/models', {}, onCold);
  },
  retrainModels() {
    return aiRequest('/models/retrain', { method: 'POST' });
  },
  retrainStatus(jobId) {
    return aiRequest(`/models/retrain/${encodeURIComponent(jobId)}`);
  },
  driftStatus(onCold) {
    return aiRequest('/drift', {}, onCold);
  }
};

export default aiApi;
