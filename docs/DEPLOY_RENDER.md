# Deploying Spendora AI Guardian on Render (`docs/DEPLOY_RENDER.md`)

## 1. Architecture on Render (Single Web Service)
Spendora runs as a single Render web service (`backend/server.js` serving `frontend/dist` and reverse-proxying `/api/ai/*` to the local Python FastAPI worker on `127.0.0.1:8001`).

Because Render's native Node runtime does not guarantee `scikit-learn`/`statsmodels` Python wheels pre-installed alongside Node 22, we provide a lightweight [`Dockerfile`](../Dockerfile) combining **Node 22 + Python 3.13**, or you can use a Docker Render Web Service.

- **Build steps (Docker):**
  1. `cd frontend && npm ci && npm run build` (builds `frontend/dist`)
  2. `cd backend && npm ci --omit=dev`
  3. `pip install --no-cache-dir -r backend/requirements.txt` (pinned lightweight ML deps — no PyTorch)
- **Start command:** `cd backend && npm start` (binds `$PORT` immediately for Render health check, then lazily starts `uvicorn ai.api:app` on `127.0.0.1:8001`).
- **Migrations:** Run idempotently via `ai/schema/migrator.py` on first DB connection (`AIRepository.from_env()`) or `python -c "import sys; sys.path.insert(0, 'backend'); from ai.repo import AIRepository; AIRepository.from_env()"`. Do **not** run ML training during Docker build.

## 2. Environment Variables (Set in Render Dashboard)
Set only the variable names below (never commit secret values to git):

| Variable | Required? | Description |
|---|---|---|
| `MONGODB_URI` | **Yes** | MongoDB Atlas connection string (`expenseTrackerDB`) |
| `LLM_PROVIDER` | Optional | `gemini`, `openai`, `anthropic`, or `deepseek` (leave unset for template-only mode) |
| `LLM_MODEL` | Optional | e.g., `gemini-2.5-flash`, `gpt-4o-mini`, `claude-3-5-haiku-latest`, `deepseek-chat` |
| `LLM_API_KEY` | Optional | Provider API key (if unset, all insights use deterministic templates safely) |
| `ENABLE_SIMULATION_LAB` | Optional | `true` (default for demo) or `false` to disable `/api/ai/lab/inject` |
| `MODEL_STORE` | Optional | `mongodb` (default; stores `joblib` blobs in `model_registry`, safe across Render redeploys) |
| `FRONTEND_ORIGIN` | Optional | Exact deployed origin (`https://expense-tracker-backend-hk6r.onrender.com`) for strict CORS |
| `DATABASE_URL` | Optional | Fallback DB URI alias if `MONGODB_URI` is not set |

## 3. Render Free-Tier Constraints & Mitigations
- **Cold starts (15–55s):** After 15 minutes of inactivity, Render spins down the container. Express responds to `/api/health` immediately upon Node boot, while the React UI displays `"Starting the server, this can take up to a minute..."` if `/api/ai/*` takes >3.5s or returns `503 cold_start`.
- **Ephemeral disk:** All trained models live as BSON `Binary` blobs in MongoDB `model_registry` (`MODEL_STORE=mongodb`) and load lazily into RAM.
- **512 MB Memory limit:** `backend/requirements.txt` excludes PyTorch/TensorFlow/SHAP-numba; pinned `scikit-learn==1.6.0`, `scipy==1.14.1`, `statsmodels==0.14.4`, `pandas==2.2.3` fit comfortably within free-tier RAM.
