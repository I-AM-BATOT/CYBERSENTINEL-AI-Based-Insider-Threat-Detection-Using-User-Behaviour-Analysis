# CyberSentinel Backend (FastAPI)

REST + WebSocket API for the CyberSentinel insider-threat dashboard. It serves the risk scores and the
trained XGBoost model produced in your Colab notebook (Cell 28, the "v4" files).

## 1. Setup (Windows)

```
cd CyberSentinel\backend            (this folder)
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Put the four files from Google Drive (`FYP_data`) into the `data` folder, keeping the names:

| File | What it is |
|---|---|
| `risk_scores_oof_v4.csv` | risk score (0-100) for every user-day (honest, out-of-fold) |
| `features_v4.csv` | the 32 model features per user-day (needed for explanations and charts) |
| `xgb_final_v4.json` | final trained model |
| `final_features_v4.json` | the column list the model expects |

No files yet? `python scripts/make_demo_data.py` creates clearly-labelled **synthetic demo data** so you can
start the API and build the dashboard. Never report numbers from the demo data.

## 2. Run

```
run.bat
```
or `python -m uvicorn app.main:app --reload`. Open http://localhost:8000/docs for the interactive API.
Check http://localhost:8000/api/health: `model_loaded`, `data_loaded` and `features_loaded` should all be true.

Default logins (change them in `.env`, copy `.env.example`): `admin / admin123`, `analyst / analyst123`.

## 3. Endpoints (all need `Authorization: Bearer <token>` except login and health)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/login` | form fields `username`, `password` -> token + user |
| GET | `/api/auth/me` | current user |
| GET | `/api/health` | status, data range, alert counts (no login) |
| GET | `/api/overview?days=90` | KPIs, weekly trend, risk distribution, top users, recent high alerts |
| GET | `/api/users` | list: `search`, `level`, `sort`, `order`, `page`, `page_size` |
| GET | `/api/users/{id}` | risk timeline, daily activity, top alerts, main risk drivers |
| GET | `/api/alerts` | list: `severity`, `status`, `user`, `date_from`, `date_to`, `min_score`, `sort`, `page` |
| GET | `/api/alerts/{alert_id}` | one alert with "why flagged" feature impacts. `alert_id` looks like `AAE0190\|2010-08-21` |
| PATCH | `/api/alerts/{alert_id}/status` | body `{"status": "open\|investigating\|resolved\|false_positive", "note": "..."}` |
| GET | `/api/alerts/export.csv` | CSV report (same filters as the list) |
| GET | `/api/export/users.csv` | CSV of all users with risk summary |
| GET | `/api/model/performance` | verified results from Colab (CV table, thresholds, SHAP, limitations) |
| GET | `/api/analytics/risk-distribution` | histogram of risk scores |
| POST | `/api/score/features` | upload a CSV with the 32 feature columns -> scores + explanations |
| POST | `/api/score/raw-logs` | upload CERT-format `logon`, `device`, `file`, `email`, `http` CSVs -> features -> scores |
| POST | `/api/stream/events` | **real-time:** send a batch of log events (up to 5,000); affected users are re-scored and new alerts are pushed |
| POST | `/api/stream/seed?before=YYYY-MM-DD` | admin: load every user's past days so rolling baselines exist before streaming |
| POST | `/api/stream/reset` | admin: clear running state and live alerts |
| GET | `/api/live/status` | events processed, alerts raised, users tracked, connected dashboards |
| GET | `/api/live/alerts` | alerts raised by the real-time engine (newest first) |
| WS | `/ws/live?token=...` | **real-time:** each alert is pushed the moment it is raised (heartbeat every 15 s) |
| WS | `/ws/alerts?token=...&interval=3` | older demo feed that just replays stored alerts (not needed any more) |

Risk levels: **High >= 70, Medium 30-70, Low < 30** (change with `CS_HIGH_THRESHOLD` / `CS_MEDIUM_THRESHOLD`).
An "alert" is a user-day at Medium or High.

## 4. For the React frontend

- CORS already allows `http://localhost:5173` (Vite) and `http://localhost:3000`.
- Log in with `POST /api/auth/login` (form-encoded), keep `access_token`, send it as a Bearer header.
- Live alerts: `new WebSocket("ws://localhost:8000/ws/live?token=" + token)`. Messages: `hello`, `alert`, `heartbeat`.
  An `alert` has `alert_id`, `user`, `day`, `risk_score`, `severity`, `partial_day`, `trigger`, `escalated_from`,
  `detected_at` and `explanation` (top reasons).

## 5. Real-time alerts

How it works: events arrive at `POST /api/stream/events` -> the engine updates that user's running totals for today
and their last 14 finished days -> the XGBoost model re-scores the user -> if the score reaches a new level (Medium,
then High) an alert is saved and pushed to every connected `/ws/live` client. Finished days produce exactly the same
32 features as the batch pipeline (tested on randomised messy logs).

**Demo (two windows):**
1. Window 1: `run.bat` (the API).
2. Window 2, with the venv active: `python scripts/simulate_stream.py`

The script picks a 7-day window with plenty of high-risk activity, loads each user's earlier history, then sends events
like a log forwarder (default about 150 events/s). Alerts print in the window and are pushed to `/ws/live`.
Options: `--start 2010-10-18 --days 7 --users 25 --rate 150`.

Limits to state honestly:
- The model was trained on **complete days**. Mid-day scores use partial totals, so detection timing within a day
  has **not been validated**. `partial_day: true` marks those alerts.
- The streamed events are **reconstructed from daily totals** (the original raw events are not used), so the stream is
  a replay of historical CERT days, not a live network.
- `trigger` is the latest event for that user in the batch that crossed the threshold, not proof it caused it.
- Sending the same events twice counts them twice (no de-duplication yet).

## 6. Tests

`pytest` generates its own demo data in a temp folder and runs 19 tests: auth, overview, users, alerts, status
updates, exports, both scoring endpoints, and the real-time engine (matches the batch features on randomised logs,
seeding, late/ignored events, alerts only escalate, end-to-end WebSocket push).

## 7. Honest notes (also good for your report)

- **Tested here** with Python 3.12, on pandas 2.2 and pandas 3.0, using synthetic demo data. **Not yet run
  against your real CERT files**, and not tested on Python 3.14 (your version). If installing a package fails on
  3.14, install Python 3.12 and recreate the venv.
- The raw-log pipeline (`app/services/pipeline.py`) copies the notebook's feature logic but has not been
  compared row-by-row with `features_v4.csv` from Colab. Do that comparison once on a few real users.
- Explanations ("why flagged") use the final model trained on all users, while risk scores are out-of-fold, so
  they can differ slightly.
- `ground_truth_insider` and `ground_truth_malicious_day` come from CERT's answer key and exist only because this is
  an evaluation demo. A real deployment would not have them.
- Alert status and accounts are stored in a local SQLite file (`cybersentinel.db`). Default passwords and the
  secret key must be changed before any real use.
- `app/static/model_performance.json` holds the numbers recorded from Colab. Edit it if you retrain.

## 8. Layout

```
app/
  main.py  config.py  security.py  database.py  labels.py
  routers/   auth overview users alerts scoring export live stream
  services/  store.py (data + analytics)  model.py (XGBoost)  pipeline.py (raw logs -> features)
             stream.py (real-time engine)  hub.py (WebSocket fan-out)  replay.py (features -> events)
  static/model_performance.json
scripts/make_demo_data.py  simulate_stream.py
tests/
```
