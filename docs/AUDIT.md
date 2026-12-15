# Spendora -> AI Personal Finance Guardian: Phase 0 Audit

**Captured:** 2026-12-15  
**Repository:** `c:\Users\pranav\Downloads\Project\Spendora`  
**Live Deployment:** `https://expense-tracker-backend-hk6r.onrender.com/` (Page title: `Expense Tracker Dashboard`)  
**Pre-AI Git Snapshot:** commit `53090f6` (`pre-ai snapshot`), tag `before-ai`

---

## 1. Stack, Runtime & Entry Points

| Layer | Actual Implementation | Notes vs. Prompt Template |
|---|---|---|
| **Backend** | Node.js `v22.14.0`, Express `^5.2.1`, MongoDB Node Driver `^7.2.0`, `@simplewebauthn/server` `^13.3.2`, `cors`, `dotenv` | Not FastAPI/PostgreSQL. Express serves both APIs and the built React SPA. |
| **Frontend** | React `^18.3.1` (JSX, not TypeScript), `react-router-dom` `^6.26.2`, `gsap` `^3.12.5`, Vite `^5.4.11` | Custom vanilla CSS (`frontend/src/styles/styles.css`, 9,612 lines) and custom inline SVG charts (no external chart package). |
| **Database** | MongoDB Atlas (`expenseTrackerDB`) | Collections: `expenses`, `categories`, `users`. Includes an in-memory fallback (`createMemoryCollection`) if MongoDB connection fails. |
| **Python Runtime** | Python `3.13.3` (`pip 25.0.1`) installed locally with `scikit-learn 1.6.0`, `pandas 2.2.3`, `numpy 2.4.2`, `scipy 1.14.1`, `statsmodels 0.14.4`, `pydantic 2.10.3`, `joblib 1.4.2`, `openai 1.57.4`, `httpx 0.28.1`, `pytest 9.2.0` | `backend/streamlit_app.py` exists as a standalone auxiliary visualization script (`altair`, `streamlit`). No `requirements.txt` exists yet. |
| **Package Managers** | `npm 10.9.2` (`backend/package.json`, `frontend/package.json`), `pip` for Python | Both JS packages have `package-lock.json`. |
| **Entry Points** | Backend: `backend/server.js` (`npm start` -> `node server.js`, `npm run dev` -> `node --watch server.js`)<br>Frontend dev: `frontend/src/main.jsx` (`npm run dev` -> `vite` on port `5173`, proxying `/api`, `/auth`, `/login` -> `http://127.0.0.1:3000`)<br>Frontend build: `npm run build` -> `frontend/dist/` | `backend/server.js` checks `frontend/dist/index.html` at startup; when present, Express serves the React production bundle same-origin on port `PORT` (default `3000`). |

### How the Live URL (`https://expense-tracker-backend-hk6r.onrender.com/`) Is Served
- Verified live via HTTP checks on `2026-12-15`:
  - First request to `/` aborted at `15s` timeout due to Render free-tier cold start.
  - Subsequent requests returned `200 OK` (`server: cloudflare`):
    - `GET /` -> `text/html; charset=utf-8`, `<title>Expense Tracker Dashboard</title>`, Vite hashed asset links (`/assets/index-*.js`), confirming `backend/server.js` serves `frontend/dist`.
    - `GET /api/auth/me` -> `{"authenticated":false,"user":{"id":"guest","name":"Pranav","email":"","picture":""}}`.
    - `GET /api/categories` -> 7 default categories (`Food`, `Transport`, `Shopping`, `Bills`, `Entertainment`, `Health`, `Other`).
    - `GET /api/expenses` -> 24 expenses matching the MongoDB Atlas `expenseTrackerDB` cluster.

---

## 2. Existing Pages & Routes (`frontend/src/App.jsx` + `backend/server.js`)

| Route | Component | Legacy Redirect | Purpose |
|---|---|---|---|
| `/` | `Dashboard` | `/index.html` | KPI cards, Add/Edit Expense form, Recent Expenses table, Category Insight, Quick Actions |
| `/analytics` | `Analytics` | `/analytics.html` | 6M/10M/12M range selector, summary metrics, SVG Spending Trends chart, Expense Insights |
| `/transactions` | `Transactions` | — | Full expense ledger table with edit/delete |
| `/wallet` | `Wallet` | `/wallet.html` | Bifold card stack, balance pocket, ID photo upload (server-backed), Monthly Budget Manager (`localStorage`) |
| `/search` | `Search` | `/search.html` | Search bar, category/payment/date filters, sort, matching ledger |
| `/categories` | `Categories` | `/categories.html` | 3M/6M/12M/All filters, category flow donut, breakdown, trend chart, detail cards |
| `/login` | `Login` | `/login.html` | Password login, Signup with WebAuthn passkey challenge, Google OAuth2 PKCE |
| `/switch-user-mode` | `SwitchUserMode` | `/switch-user-mode.html` | Account switching view |

---

## 3. Existing API Endpoints (`backend/server.js`)

### Authentication & Wallet
- `GET /api/auth/me` -> `{ authenticated: boolean, user: { id, name, email, picture } }` (guest default: `id: "guest"`, `name: "Pranav"`)
- `GET /api/auth/oauth-status` -> `{ configured, providerName, origin, redirectUri }`
- `POST /api/auth/password-login` -> `{ success, message, user }` (sets `spendora_session` HttpOnly cookie; sessions stored in in-memory `Map` with 7d TTL)
- `POST /api/auth/signup-challenge` -> `{ success, challengeId, options }`
- `POST /api/auth/signup` -> `{ success, message, user }`
- `POST /api/auth/forgot-password` -> `{ success, message }`
- `GET /auth/login`, `GET /auth/callback`, `GET /oauth2callback` -> OAuth2 PKCE flow
- `POST /api/auth/logout`, `GET /auth/logout` -> clears `spendora_session`
- `GET /api/wallet/photo` -> `{ authenticated, photo }`
- `PUT /api/wallet/photo`, `POST /api/wallet/photo` -> requires session; persists `walletPhoto` on `users`
- `DELETE /api/wallet/photo` -> requires session; removes `walletPhoto`

### Expenses, Categories & Analytics
- `POST /api/expenses` -> body `{ description, amount, category, date, paymentMethod }` -> `{ success: true, message, id }`
- `GET /api/expenses` -> query `category, startDate, endDate` -> returns array sorted `{ date: -1, createdAt: -1 }`
- `GET /api/expenses/:id` -> returns expense document or `404`
- `PUT /api/expenses/:id` -> updates `{ description, amount, category, date, paymentMethod, updatedAt }` -> `{ success, message, modified }`
- `DELETE /api/expenses/:id` -> `{ success, message }`
- `GET /api/categories` -> array of `{ _id, name, budget, color, icon }`
- `POST /api/categories` -> `{ name, budget, color, icon }` -> `{ success: true, id }`
- `GET /api/analytics/summary?month=YYYY-MM` -> `{ month, total, transactionCount, byCategory: [{ _id, total, count }] }`
- `GET /api/analytics/daily-trend?month=YYYY-MM` -> `[{ _id: date, total, count }]`

---

## 4. Database Schema & Baseline (`expenseTrackerDB`)

Snapshot saved to `docs/baseline.json`.

### Collections
1. **`expenses`** (`24` documents, total `INR 31,240.00`, SHA-256 `93451f54a4923950dfc23fb65f8d9492cd7f95e848cadf73147c9969ae5e32aa`)
   - Columns/fields: `_id` (ObjectId), `description` (string), `amount` (positive number), `category` (string), `date` (string `YYYY-MM-DD`, range `2026-03-01` to `2026-12-14`), `paymentMethod` (string: `Cash`, `Credit Card`, `Debit Card`, `UPI`, `Net Banking`), `createdAt` (Date), `updatedAt` (Date, optional).
   - Indexes: `[{ _id: 1 }]`.
   - **Amount sign convention:** Positive numbers (`80` to `10000`, `0` negative rows) represent outgoing spend.
   - **Currency:** `INR` (formatted as `INR X.XX` or `₹` in Wallet).
   - **Category source:** User-selected from 7 default categories on `ExpenseForm`.
   - **User scoping:** Currently `0` of `24` expenses have a `userId`/`user_id` field; `GET /api/expenses` returns all rows regardless of session.
2. **`categories`** (`7` documents)
   - Fields: `_id`, `name`, `budget` (number), `color` (hex), `icon` (emoji).
   - Defaults: `Food` (10000), `Transport` (5000), `Shopping` (8000), `Bills` (7000), `Entertainment` (4000), `Health` (6000), `Other` (3000).
3. **`users`** (`12` documents)
   - Fields: `_id`, `userId`, `displayName`, `displayNameLower`, `username`, `usernameLower`, `email`, `emailLower`, `firstName`, `secondName`, `passwordHash` (`salt:pbkdf2_sha256`), `authType`, `passkeyCredentialId`, `passkeyPublicKey`, `passkeyCounter`, `walletPhoto`, `user` (`{ id, name, email, picture }`), `createdAt`, `updatedAt`.
   - Unique indexes on `userId`, `displayNameLower`, `emailLower`, `usernameLower`.

### Authentication Findings
- **User model exists** (`users` collection + `spendora_session` cookie + guest fallback `id: "guest"`).
- **Gaps to address cleanly without breaking existing UI:**
  - Sessions are currently stored in-memory (`sessions = new Map()`); persisting sessions in MongoDB (with in-memory cache) or keeping compatibility avoids losing login on Render restart.
  - Existing 24 `expenses` documents have no `userId` (treated as shared/legacy demo data for `"guest"` or default account); new AI tables (`transactions_ai`, `injection_runs`, `anomaly_alerts`, `budgets`, `forecasts`, `health_scores`, `goals`, `ai_messages`, `model_registry`) will all carry `user_id` (defaulting to multi-user capable).

---

## 5. Visual Style & Existing Test Baseline

- **Visual Tokens (`frontend/src/styles/styles.css` & `frontend/src/utils/themes.js`):**
  - Light color scheme (`color-scheme: light`).
  - Display/brand font: `TorukSC` (`@import url('https://fonts.cdnfonts.com/css/toruksc')`) + system sans-serif UI typography.
  - Background / surface palette: `--bg-primary: #F5F6F7`, `--bg-secondary: #F8F9FA`, `--surface-primary: #FFFFFF`, `--border-subtle: #E2E5E8`, `--border-focus: #2563EB`, `--text-primary: #1F2328`, `--text-secondary: #5F6873`, `--text-muted: #7A838D`.
  - Semantic states: `--success: #16A34A`, `--warning: #D97706`, `--danger: #DC2626`, `--info: #2563EB`.
  - Category colors: Food `#16A34A`, Transport `#EA580C`, Shopping `#7C3AED`, Bills `#2563EB`, Entertainment `#D97706`, Health `#DC2626`, Other `#64748B`.
  - Navigation: Desktop left glassmorphic side-rail (`Sidebar.jsx`) with liquid pill indicator + topbar (`Topbar.jsx` with notification bell, messages, avatar/profile menu); Mobile/Tablet bottom center floating pill dock (`BottomNavigation.jsx`).
  - Charts: Custom responsive inline SVG (`SpendingChart.jsx`, `CategoryFlow.jsx`, `CategoryTrends.jsx`).
- **Before Screenshots:** Captured 16 full-page screenshots (`dashboard`, `analytics`, `transactions`, `wallet`, `search`, `categories`, `login`, `switch-user-mode` in `1440x900` desktop and `390x844` mobile) in `docs/ui/before/`.
- **Existing Tests (`frontend` Vitest):**
  - `tests/device.test.js`: 4/4 passed.
  - `tests/profile-login.test.jsx`: 1/1 passed.
  - `tests/wallet.test.jsx`: 1/2 passed, 1 pre-existing failure (`expected '9012 4432 8810' to match /5524/`) from the pre-AI `WalletBifold.jsx` card ordering commit (`53090f6`).

---

## 6. Render Hosting Constraints & Architecture Decision Preview

- **Free-tier cold starts:** ~15-50s spin-down wake-up delay observed on live URL (`https://expense-tracker-backend-hk6r.onrender.com/`). Frontend must show a cold-start message ("Starting the server, this can take up to a minute") when API calls exceed threshold.
- **Ephemeral disk & 512 MB RAM:** Files written at runtime are lost on redeploy. Trained ML model artifacts (`joblib` bytes) MUST be persisted in MongoDB `model_registry` (binary blob / `Binary`), with lazy load and in-memory cache (no training at import time or in request path).
- **Single-service Node + Python architecture:** Existing Render service runs `backend/server.js` (Node.js/Express). To support the required `ai/` Python ML + FastAPI router (`/api/ai`) cleanly without breaking existing routes or Render's port binding:
  - Express binds `PORT` immediately and serves `frontend/dist` + all existing `/api/*` and `/auth/*` routes untouched (filtering out `is_synthetic: true` from real totals).
  - Express launches/proxies `/api/ai/*` to a local Python FastAPI service (`uvicorn ai.api:app` on `127.0.0.1:8001`, started asynchronously so Express passes Render's health check immediately), OR runs on a multi-runtime Docker/Render build (`Dockerfile` / `render.yaml`) with Node 22 + Python 3.13 + pinned `requirements.txt` (avoiding PyTorch/heavy libs).
