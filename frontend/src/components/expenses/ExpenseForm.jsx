import { useEffect, useState } from 'react';
import SpendoraSelect from '../SpendoraSelect';
import DatePicker from '../DatePicker';
import { getDateInputValue } from '../../utils/dates';
import { CATEGORIES, PAYMENT_METHODS } from '../../utils/themes';
import api from '../../services/api';
import aiApi from '../../services/aiApi';
import { useToast } from '../../context/ToastContext';

// React equivalent of the dashboard expense form + create/update submit handler.
// Same ids, same validation messages, same API payloads.
export default function ExpenseForm({ editing, onDone }) {
  const { notify } = useToast();
  const [description, setDescription] = useState('');
  const [amount, setAmount] = useState('');
  const [category, setCategory] = useState('');
  const [paymentMethod, setPaymentMethod] = useState('');
  const [date, setDate] = useState(() => getDateInputValue(new Date()));
  const [catHint, setCatHint] = useState('');

  useEffect(() => {
    if (editing) {
      setDescription(editing.description || '');
      setAmount(editing.amount ?? '');
      setCategory(editing.category || '');
      setPaymentMethod(editing.paymentMethod || '');
      setDate(typeof editing.date === 'string' ? editing.date.slice(0, 10) : getDateInputValue(new Date()));
    }
  }, [editing]);

  const reset = () => {
    setDescription('');
    setAmount('');
    setCategory('');
    setPaymentMethod('');
    setDate(getDateInputValue(new Date()));
    setCatHint('');
  };

  const handleAiSuggest = async () => {
    if (!description.trim()) {
      notify('Enter a description first for AI categorization.', 'info');
      return;
    }
    try {
      const res = await aiApi.categorize({
        description: description.trim(),
        amount: amount ? parseFloat(amount) : undefined
      });
      if (res.needs_confirmation) {
        setCatHint(`Uncategorized (${Math.round((res.category_conf || 0) * 100)}%) — please confirm`);
      } else {
        setCategory(res.category_pred);
        setCatHint(`AI: ${res.category_pred} (${Math.round((res.category_conf || 0) * 100)}%, ${res.category_source})`);
      }
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const expenseData = {
      description: description.trim(),
      amount: parseFloat(amount),
      category,
      paymentMethod,
      date
    };
    if (!expenseData.date) {
      notify('Choose a date before adding the expense.', 'error');
      return;
    }
    if (!expenseData.category) {
      notify('Choose a category before adding the expense.', 'error');
      return;
    }
    if (!expenseData.paymentMethod) {
      notify('Choose a payment method before adding the expense.', 'error');
      return;
    }
    try {
      let result;
      if (editing?._id) {
        result = await api.updateExpense(editing._id, expenseData);
      } else {
        result = await api.createExpense(expenseData);
      }
      if (result.success) {
        notify(result.message, 'success');
        reset();
        onDone({ mode: editing ? 'updated' : 'created' });
      } else {
        notify('Error: ' + result.error, 'error');
      }
    } catch (error) {
      notify('Error: ' + error.message, 'error');
    }
  };

  return (
    <section className="panel form-panel">
      <div className="panel-head">
        <h2>Add expense</h2>
        <div className="ai-msg-actions">
          <button type="button" className="ai-btn-ghost" id="aiCategorizeBtn" onClick={handleAiSuggest}>
            AI Categorize
          </button>
          <span className="dots">...</span>
        </div>
      </div>
      {catHint ? <p style={{ margin: '0 0 10px', fontSize: 12, color: 'var(--text-secondary)' }}>{catHint}</p> : null}
      <form id="expenseForm" onSubmit={handleSubmit}>
        <div className="form-grid">
          <input
            type="text"
            id="description"
            placeholder="Description"
            required
            value={description}
            onChange={e => setDescription(e.target.value)}
          />
          <input
            type="number"
            id="amount"
            placeholder="Amount (INR)"
            step="0.01"
            min="0"
            required
            value={amount}
            onChange={e => setAmount(e.target.value)}
          />
          <SpendoraSelect
            id="category"
            value={category}
            onChange={setCategory}
            placeholder="Category"
            kind="category"
            options={[{ value: '', label: 'Category' }, ...CATEGORIES.map(c => ({ value: c, label: c }))]}
          />
          <SpendoraSelect
            id="paymentMethod"
            value={paymentMethod}
            onChange={setPaymentMethod}
            placeholder="Payment method"
            kind="payment"
            options={[{ value: '', label: 'Payment method' }, ...PAYMENT_METHODS.map(m => ({ value: m, label: m }))]}
          />
          <div className="spendora-date-picker" id="expenseDatePicker">
            <DatePicker id="date" value={date} onChange={setDate} placeholder="Select date" defaultToday />
          </div>
          <button type="submit" className={`btn-primary${editing ? ' is-updating' : ''}`} id="submitBtn">
            {editing ? 'Update Expense' : 'Add Expense'}
          </button>
        </div>
      </form>
    </section>
  );
}
