import { useCallback, useEffect, useState } from 'react';
import AppShell from '../components/layout/AppShell';
import BudgetManager from '../components/wallet/BudgetManager';
import BalanceModal from '../components/wallet/BalanceModal';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import { getBudgetStatus, getCategoryTotals } from '../utils/analytics';

const BALANCE_KEY = 'spendora-wallet-balance';
const BUDGET_KEY = 'spendora-monthly-budget';

// Wallet — Budget & Balance command center (premium bifold removed).
export default function Wallet() {
  const { notify } = useToast();

  const [budgetInput, setBudgetInput] = useState(() => {
    const saved = Number(localStorage.getItem(BUDGET_KEY) || 0);
    return saved > 0 ? String(saved) : '';
  });
  const [budget, setBudget] = useState(() => Number(localStorage.getItem(BUDGET_KEY) || 0));
  const [monthRecords, setMonthRecords] = useState([]);

  const [balanceModalOpen, setBalanceModalOpen] = useState(false);
  const [balanceInput, setBalanceInput] = useState('');
  const [balanceError, setBalanceError] = useState('');

  const loadBudgetData = useCallback(async () => {
    try {
      const records = await api.listExpenses();
      const list = Array.isArray(records) ? records : [];
      const currentMonth = new Date().toISOString().slice(0, 7);
      setMonthRecords(list.filter(e => e.date && e.date.slice(0, 7) === currentMonth));
      setBudget(Number(localStorage.getItem(BUDGET_KEY) || 0));
    } catch {
      // handled cleanly by empty defaults
    }
  }, []);

  useEffect(() => {
    loadBudgetData();
    const timer = window.setInterval(() => {
      if (!document.hidden) loadBudgetData();
    }, 8000);
    const onVis = () => {
      if (!document.hidden) loadBudgetData();
    };
    document.addEventListener('visibilitychange', onVis);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, [loadBudgetData]);

  useEffect(() => {
    if (!balanceModalOpen) return;
    const onKey = (e) => {
      if (e.key === 'Escape') setBalanceModalOpen(false);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [balanceModalOpen]);

  const spent = monthRecords.reduce((s, e) => s + Number(e.amount || 0), 0);
  const percent = budget > 0 ? (spent / budget) * 100 : 0;
  const status = getBudgetStatus(percent, budget);
  const remaining = budget - spent;
  const average = monthRecords.length ? spent / monthRecords.length : 0;
  const topCategory = getCategoryTotals(monthRecords)[0];
  const statusClass = status.className;

  const balance = Number(localStorage.getItem(BALANCE_KEY) || 0);
  const hasSavedBalance = (() => {
    try {
      return localStorage.getItem(BALANCE_KEY) !== null;
    } catch {
      return false;
    }
  })();

  const saveBudget = () => {
    const amount = Number(budgetInput || 0);
    if (budgetInput !== '' && (Number.isNaN(amount) || amount < 0)) {
      notify('Enter a valid budget amount.', 'error');
      return;
    }
    localStorage.setItem(BUDGET_KEY, String(amount));
    setBudget(amount);
    notify(amount > 0 ? 'Monthly budget updated' : 'Budget tracking paused', 'success');
    loadBudgetData();
  };

  const commitBalance = (mode) => {
    const amount = Number(balanceInput || 0);
    if (Number.isNaN(amount) || amount < 0) {
      setBalanceError('Enter a valid amount. Balance cannot be negative.');
      return;
    }
    const current = Number(localStorage.getItem(BALANCE_KEY) || 0);
    const next = mode === 'add' ? current + amount : amount;
    localStorage.setItem(BALANCE_KEY, String(next));
    setBalanceModalOpen(false);
    setBalanceInput('');
    setBalanceError('');
    notify(mode === 'add' ? 'Balance added' : 'Wallet balance updated', 'success');
    loadBudgetData();
  };

  return (
    <AppShell mainId="walletTop" mainClass="main-area wallet-main" activeRail="wallet">
      <section className="wallet-workspace" id="walletPage">
        <section className="wallet-hero-panel">
          <div>
            <span className="wallet-kicker">Wallet</span>
            <h2>Budget command center</h2>
            <p>Track your Spenday balance and this month’s expenses against your budget.</p>
          </div>
          <div className="ai-msg-actions">
            <span className="ai-badge" style={{ fontSize: 14, padding: '8px 14px' }}>
              Balance: <strong>INR {balance.toFixed(2)}</strong>
            </span>
            <button
              className="wallet-add-link"
              type="button"
              id="walletAddBalanceBtn"
              onClick={() => {
                setBalanceInput('');
                setBalanceError('');
                setBalanceModalOpen(true);
              }}
            >
              {hasSavedBalance ? 'Update balance' : 'Add balance'}
            </button>
          </div>
        </section>

        <BudgetManager
          budget={budget}
          spent={spent}
          percent={percent}
          remaining={remaining}
          status={status}
          statusClass={statusClass}
          txCount={monthRecords.length}
          average={average}
          topCategory={topCategory}
          budgetInput={budgetInput}
          onBudgetInput={setBudgetInput}
          onSaveBudget={saveBudget}
        />
      </section>

      <BalanceModal
        open={balanceModalOpen}
        balance={balance}
        hasSavedBalance={hasSavedBalance}
        input={balanceInput}
        error={balanceError}
        onInput={(v) => {
          setBalanceInput(v);
          if (Number(v || 0) >= 0) setBalanceError('');
        }}
        onClose={() => setBalanceModalOpen(false)}
        onAdd={() => commitBalance('add')}
        onSet={() => commitBalance('set')}
      />
    </AppShell>
  );
}
