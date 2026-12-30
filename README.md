# PhantomAI — First Review Demo

> **Demo scorer: Gemini API. LSTM Autoencoder not yet implemented.**
>
> All users, 5-day baselines, and events in this repository are fictional demo data.
> No accuracy, F1, or other ML evaluation metrics are reported in this demo.

PhantomAI is a student Deep Learning PBL project on insider data leakage prevention.
This first-review demo proves the end-to-end decision pipeline:

```text
User Activity → Behavioral Scorer (0–1) → Mamdani Fuzzy Engine (0–100) → Allow / Warn / Hold / Block → Dashboard
```

- The **scorer** (`backend/app/scorer.py`) currently uses the **Gemini API** (`google-genai`) as a temporary stand-in. It evaluates behavioral deviation only and never chooses risk or action.
- The **fuzzy engine** (`backend/app/fuzzy_engine.py`) uses `scikit-fuzzy` with a 27-rule Mamdani controller and centroid defuzzification.
- Storage uses a local **SQLite database** (`backend/data/phantomai.db`, WAL mode — **no external database keys required**) with `activity_events` (inbound feed queue), `incidents`, and `alerts`.

---

## Project Structure

```text
phantomai/
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   ├── app/
│   │   ├── demo_data.py     # 4 fictional users, 5-day baselines, 4 presets
│   │   ├── scorer.py        # Isolated score(history, today) contract
│   │   ├── fuzzy_engine.py  # 27-rule Mamdani centroid engine
│   │   ├── storage.py       # Single JSON file incident store
│   │   ├── models.py        # Pydantic schemas
│   │   └── main.py          # FastAPI routes
│   └── tests/
│       ├── test_fuzzy_engine.py
│       ├── test_scorer.py
│       └── test_api.py
└── frontend/
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── App.jsx
        ├── api.js
        ├── index.css
        ├── components/
        └── pages/           # Simulate, Incidents, Overview
```

---

## Setup & Run Steps

### 1. Backend (FastAPI + scikit-fuzzy + google-genai)

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:

- **Windows (PowerShell):** `.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure environment variables:

```bash
cp .env.example .env
```

Edit `backend/.env`:

```env
GEMINI_API_KEY=your_real_key_here
GEMINI_MODEL=gemini-3.8-flash
DEMO_OFFLINE=false
```

- Never commit `backend/.env` (it is already in `.gitignore`).
- If the Gemini API fails and `DEMO_OFFLINE=false`, the API returns an HTTP 502 error so the dashboard shows the real failure.
- Set `DEMO_OFFLINE=true` **only** if you need an offline fallback; those results are explicitly labeled `"offline fallback"`.

Start the API server:

```bash
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (React + Vite + Recharts)

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

---

## Running Tests

From `backend/` (with the venv activated):

```bash
pytest -v
```

This verifies:
- All **27 Mamdani fuzzy rules** against their exact expected centroids
- Sensitivity/trust mappings and action boundary thresholds (`<30 Allow`, `30–<50 Warn`, `50–<75 Hold`, `>=75 Block`)
- Input validation and monotonicity
- `scorer.py` range validation, reason cap (`<= 3`), error behavior, and `"offline fallback"` labeling
- All 5 FastAPI endpoints and Hold-only approve/reject rules

---

## API Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/users` | Returns the 4 demo users, 5-day baselines, options, and presets |
| `POST` | `/analyze` | Calls `scorer.score()`, evaluates fuzzy risk, stores incident & alerts |
| `GET` | `/incidents?action=` | Lists stored incidents, optionally filtered by `Allow`/`Warn`/`Hold`/`Block` |
| `POST` | `/incidents/{id}/approve` | Approves a `Hold` incident |
| `POST` | `/incidents/{id}/reject` | Rejects a `Hold` incident |
| `GET` | `/monitor/status` | Returns running state, interval, events checked, unread alerts |
| `POST` | `/monitor/start` | Starts continuous simulated monitoring (`interval_seconds`: 2–60) |
| `POST` | `/monitor/stop` | Pauses background monitoring |
| `POST` | `/monitor/step` | Evaluates one simulated demo event immediately |
| `GET` | `/alerts?acknowledged=` | Lists early-warning and action alerts |
| `POST` | `/alerts/{id}/acknowledge` | Acknowledges a single alert |
| `POST` | `/alerts/acknowledge-all` | Acknowledges all unread alerts |
| `GET` | `/feed/events?status=&limit=` | Reads live SQLite `activity_events` rows & status counts |
| `POST` | `/feed/events` | Inserts a `PENDING` event row into SQLite `activity_events` |
| `POST` | `/feed/auto-run` | Runs a bounded auto-feed (`count`: default `10`, `interval_seconds`: default `2`) |
| `POST` | `/feed/stop` | Stops the auto-feed producer early |

### External SQLite Feeder Script (Zero DB Keys)

To prove PhantomAI watches real database writes made by another process, start the watcher in the dashboard (**Monitor & Alerts → Start Watcher**), then run in a separate terminal:

```bash
cd backend
.venv\Scripts\python.exe feed_writer.py --count 10 --interval 2
```

Every row written into `backend/data/phantomai.db` (`activity_events`) appears as `PENDING`, gets picked up automatically by the watcher, scored, evaluated by the fuzzy engine, and flips to `PROCESSED` with its linked incident ID and early-warning alerts.

### Early-Warning Notifier Rules

The automatic monitor (`backend/app/monitor.py`) evaluates a simulated demo stream through the exact same `scorer.score()` → `fuzzy_engine.evaluate()` pipeline and raises alerts **before** data loss happens:
- **ESCALATING** (Early Warning): user risk jumps `>= +15` points vs. their previous event (or rises for 3 consecutive events) while still below `Block (75)`
- **MEDIUM** (Watch): `Warn` (`30–<50`)
- **HIGH** (Pre-Exfiltration Hold): `Hold` (`50–<75`) — paused for human Approve/Reject
- **CRITICAL**: `Block` (`>=75`) — automatically blocked

---

## Fuzzy Engine Specification

**Inputs (0–1):** `anomaly`, `sensitivity`, `trust`
- `Low`: `trap(0, 0, 0.2, 0.45)`
- `Medium`: `tri(0.25, 0.5, 0.75)`
- `High`: `trap(0.55, 0.8, 1, 1)`

**Output (0–100, centroid):** `risk`
- `Low (L)`: `trap(0, 0, 15, 35)`
- `Medium (M)`: `tri(25, 40, 55)`
- `High (H)`: `tri(50, 62, 75)`
- `Critical (C)`: `trap(70, 85, 100, 100)`

**27 Rules (outputs ordered for Trust: High, Medium, Low):**

| Anomaly | Sensitivity | Trust High | Trust Medium | Trust Low |
| --- | --- | --- | --- | --- |
| Low | Low | L | L | L |
| Low | Medium | L | L | M |
| Low | High | L | M | H |
| Medium | Low | L | M | M |
| Medium | Medium | M | M | H |
| Medium | High | M | H | C |
| High | Low | M | M | H |
| High | Medium | M | H | C |
| High | High | H | C | C |

**Mappings:**
- **Sensitivity:** Public `0.10`, Internal `0.40`, Confidential `0.70`, Highly Confidential `1.00`
- **Trust:** Approved storage `1.00`, Unknown `0.40`, Personal upload `0.10`
- **Action:** `< 30` Allow, `30 to < 50` Warn, `50 to < 75` Hold, `>= 75` Block

---

## Next Step: Replacing Gemini with an LSTM Autoencoder

Because scoring lives solely inside `backend/app/scorer.py` behind:

```python
score(history: list[dict], today: dict) -> {"anomaly": float, "reasons": list[str], "source": str}
```

the planned upgrade swaps only the internals of `scorer.py`:
1. Preprocess daily user activity sequences from the CERT Insider Threat dataset into the 6 feature counts (normalized per user/role).
2. Train an LSTM Autoencoder on benign sequences to minimize reconstruction error.
3. Map reconstruction error (calibrated against training error quantiles) to `[0, 1]` and report per-feature error contributions as the top 3 reasons.
4. No changes required to `fuzzy_engine.py`, `main.py`, or the React dashboard.
