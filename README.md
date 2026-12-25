![UPI Fraud Detection System — cover](upi-project.jpg)

# UPI Fraud Detection System

**A real-time risk engine that scores every UPI payment *before the money moves*, then approves, warns, steps up, holds or blocks it — and explains the decision in plain language.**

India reported **19.45 lakh UPI fraud cases worth ₹1,701 crore** from April to November 2026 — more than the whole of FY26. Most losses happen when the victim enters the *correct* PIN, so a password check cannot stop them. This engine judges the **payee, the context and the behaviour** instead.

> **Synthetic data only.** Live UPI data is private banking data and is not available to student or independent projects, so the platform generates its own realistic stream (users, merchants, devices and scripted scams). It **never** collects a real UPI PIN, OTP or bank detail; every identifier is fictional (`user123@demo`) under a fictional bank and app name.

| Live demo | Walkthrough | Identity |
| --- | --- | --- |
| _add your deployment URL_ | _add your 2-minute video link_ | signs in as **Fraud Analyst** · **Demo** (read-only) |

---

## Table of contents

- [The problem](#the-problem)
- [Architecture](#architecture)
- [What it detects](#what-it-detects)
- [Features](#features)
- [Models and results](#models-and-results)
- [Held-out scam recall](#held-out-scam-recall)
- [Known limitations](#known-limitations)
- [Tech stack](#tech-stack)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Security and authorisation](#security-and-authorisation)
- [Customer App — end-to-end test results](#customer-app--end-to-end-test-results)
- [Evaluation methodology](#evaluation-methodology)
- [Project structure](#project-structure)
- [Screenshots](#screenshots)
- [License](#license)

---

## The problem

A UPI transfer is instant and irreversible, so fraud has to be judged **at the moment of payment** — not after a complaint is filed. The system therefore:

1. builds a feature vector from the transaction **and everything known before it** (payee reputation, payer velocity, device, channel, hour),
2. combines a **supervised model**, an **unsupervised anomaly detector**, **network/graph** signals and a **transparent rules layer** into one risk score,
3. maps the score to a graded action, and
4. writes a human-readable reason for every flagged payment.

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                     Analyst Console  (Next.js)                     │
│  Command Center · Transactions · Alerts · Cases · Rules Engine     │
│  Model Health · Customer App        (Scam Checker · optional)      │
└───────────────┬──────────────────────────────▲────────────────────┘
                │ REST / JSON over HTTPS        │ WebSocket live feed
                ▼                               │
┌──────────────────────────────────────────────────────────────────┐
│                 Scoring API  ·  FastAPI (async)                    │
│  /score  /transactions  /alerts  /cases  /rules  /models  /team …  │
│  ── decision engine ──  rules + ML + graph + anomaly → 0..1 score  │
└───┬─────────────┬───────────────┬───────────────┬─────────────────┘
    │             │               │               │
┌───▼───────┐ ┌───▼────────┐ ┌────▼────────┐ ┌────▼──────────────┐
│ Combined  │ │  Features  │ │  SQLite /   │ │  Event bus         │
│  scorer   │ │ (47 cols)  │ │ PostgreSQL  │ │  in-proc  or Kafka │
│ LightGBM  │ │ precompute │ │  records    │ │                    │
│ + Iso-F   │ │            │ │             │ │                    │
└───▲───────┘ └────────────┘ └─────────────┘ └────▲──────────────┘
    │                                              │
┌───┴──────────────────────────────────────────────┴───────────────┐
│  Simulator → data/events.parquet → replay loop                     │
│  10k users · 1k merchants · 5 scam archetypes · <1% fraud          │
└──────────────────────────────────────────────────────────────────┘
```

The backend ships with an **in-process event bus** and **SQLite** so it runs anywhere with no infrastructure; set `BUS_BACKEND=kafka` and `DATABASE_URL=postgresql+pyscopg://…` to switch on the durable, production-shaped path.

---

## What it detects

| Fraud type | Strongest signals |
| --- | --- |
| Impersonation ("digital arrest", fake officer / KYC call) | New payee, unusually large amount, long active call, repeat transfers |
| Fake QR / "scan to receive money" | First-time QR payee, payee-name mismatch, young account |
| Merchant collect-request / payment-link scam | Unknown requester, misleading note, rapid approval |
| SIM swap / device takeover | New device or SIM, then PIN reset and large transfers |
| Mule accounts | Many unrelated senders, fast outflow, low retained balance |

---

## Features

**Core**

- **Real-time risk scoring** — a 0–100 score and an action for every payment.
- **Graded response** — approve, warn, step-up check, cooling-off hold, or block.
- **Rules engine** — editable rules (velocity limits, blocklists) with no redeploy.
- **Explainable alerts** — plain-language reasons plus SHAP feature contributions.
- **Live transaction feed** — streaming list, filterable by risk, amount, city and bank.
- **Case management** — queue, assign, confirm fraud or false alarm, add notes.
- **Feedback loop** — analyst decisions become training labels.
- **Payee risk profile** — account age, payer count, past complaints.

**Advanced**

- **Mule network graph** — a visual map of money moving between linked accounts.
- **Customer simulator** — a mock UPI app that sends normal and scam payments.
- **Fraud scenario generator** — one click launches a SIM-swap, mule ring or QR scam.
- **Model monitoring** — drift (PSI), precision, recall, latency and version history.
- **Report a fraud** — a victim complaint form that freezes linked accounts and traces funds.

**Stretch**

- **Scam message checker** — flags suspicious SMS and payment notes, in English, Hindi and Hinglish.

---

## Models and results

Measured on a **leakage-free, time-based** test split (train on earlier weeks, test on later ones; every feature is computed only from events *before* the payment). The rare class is handled with **class weights**; a **SMOTE** variant (applied to the training set only) is trained alongside for comparison.

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | FPR | p95 latency |
| --- | --: | --: | --: | --: | --: | --: | --: |
| Rules baseline | 0.0999 | 0.5329 | 0.1682 | 0.3059 | 0.7517 | 3.95% | — |
| Logistic Regression | 0.5285 | 0.9280 | 0.6735 | 0.9241 | 0.9920 | 0.68% | 2.6 ms |
| **LightGBM (served)** | **0.9572** | **0.9219** | **0.9392** | **0.9683** | **0.9980** | **0.034%** | **4.1 ms** |
| LightGBM + SMOTE | 0.9738 | 0.9122 | 0.9420 | 0.9677 | 0.9988 | 0.020% | 9.1 ms |
| Isolation Forest | 0.3112 | 0.7032 | 0.4315 | 0.6359 | 0.9632 | 1.28% | 119.9 ms |

**Combined score** served at inference = `0.60 × supervised + 0.15 × anomaly + 0.15 × graph + 0.10 × rules`.
**SHAP** (`TreeExplainer`) produces the per-transaction reasons. The single strongest feature is `ip_risk`, followed by `payee_account_age_days`, `amount`, `amount_vs_payer_avg` and `payer_seconds_since_last`.

> Accuracy is misleading here (approving everything scores > 99 % when fraud is under 1 %), so the system reports precision, recall, F1, PR-AUC, FPR, rupees saved against genuine payments delayed, and p95 latency.

---

## Held-out scam recall

One archetype — **`qr_scam`** — is *removed from training* and kept in the test set, so we can measure detection of a pattern the model has **never seen**:

| Operating point | Recall on `qr_scam` | Notes |
| --- | --: | --- |
| naive 0.5 cut-off | 0.0267 (2/75) | the model is deliberately conservative at 0.5 |
| deployed threshold (`0.000184`) | **0.6667 (50/75)** | the served operating point |
| overall test recall | 0.9219 (1050/1139) | across all held-in fraud types |

The gap is honest and expected: an unseen archetype is recovered mostly by the **rules and anomaly** layers, which is exactly why the combined score exists.

---

## Known limitations

- **Synthetic training data.** The models are fitted on a simulator, not real bank traffic; absolute metrics will not transfer unchanged to production.
- **High in-distribution AUC (~0.998).** Because the simulator and the training set share a generator, separability is easier than reality. The held-out archetype, PSI drift monitoring and the rules baseline are the honest counterweights — treat the 0.998 as an *upper bound*.
- **Latency budget.** p95 is ~4 ms for LightGBM; the Isolation Forest path is ~120 ms and is only used where the latency budget allows.
- **Demo is read-only.** Configuration writes (rules, threat feed, team/RBAC) are refused by the backend unless the owner presents `ADMIN_KEY`.
- **Graph view is capped.** The network graph renders flagged nodes and their neighbours by default so it stays readable.

---

## Tech stack

Each technology below is shown with its **official brand mark** (rendered from [Simple Icons](https://simpleicons.org)) and explains exactly **what it does in this project**.

### Frontend — the analyst console

| | Technology | Role in this project |
| --- | --- | --- |
| <img src="https://cdn.simpleicons.org/nextdotjs/888888" width="30" height="30" alt="Next.js" /> | **Next.js 14** | React framework (App Router): routing, streaming SSR and the production build for the whole console. |
| <img src="https://cdn.simpleicons.org/react/61DAFB" width="30" height="30" alt="React" /> | **React 18** | Component model for every screen — dashboards, tables, charts and the customer simulator. |
| <img src="https://cdn.simpleicons.org/typescript/3178C6" width="30" height="30" alt="TypeScript" /> | **TypeScript 5** | End-to-end type safety: API contracts, props and hooks are checked at build time. |
| <img src="https://cdn.simpleicons.org/tailwindcss/06B6D4" width="30" height="30" alt="Tailwind CSS" /> | **Tailwind CSS** | Utility-first styling; the dark (royal-blue) and light (indigo→purple) themes are CSS variables driven by Tailwind tokens. |
| <img src="https://cdn.simpleicons.org/reactquery/FF4154" width="30" height="30" alt="TanStack Query" /> | **TanStack Query** | Server-state layer: caching, background refetch and instant section switching (`staleTime`, `gcTime` tuned). |
| <img src="https://cdn.simpleicons.org/framer/0055FF" width="30" height="30" alt="Framer Motion" /> | **Framer Motion** | Page/panel transitions and micro-interactions. |
| <img src="https://cdn.simpleicons.org/lucide/888888" width="30" height="30" alt="Lucide" /> | **Lucide** | The icon set used across the navigation and cards. |
| <img src="https://cdn.simpleicons.org/html5/E34F26" width="30" height="30" alt="HTML5" /> | **HTML5** | Semantic document structure rendered by the app. |
| <img src="https://cdn.simpleicons.org/css/1572B6" width="30" height="30" alt="CSS3" /> | **CSS3** | Theme variables, gradients, glass surfaces and responsive layout. |

_Also used on the client:_ **Recharts** (all charts), **Zustand** (lightweight UI state), **clsx / tailwind-merge** (class composition).

### Backend and machine learning — the scoring engine

| | Technology | Role in this project |
| --- | --- | --- |
| <img src="https://cdn.simpleicons.org/python/3776AB" width="30" height="30" alt="Python" /> | **Python 3.11+** | Language for the API, the ML pipeline and the traffic simulator. |
| <img src="https://cdn.simpleicons.org/fastapi/009688" width="30" height="30" alt="FastAPI" /> | **FastAPI** | Async REST API **and** the WebSocket endpoint that streams the live feed. |
| <img src="https://cdn.simpleicons.org/pydantic/E92063" width="30" height="30" alt="Pydantic" /> | **Pydantic v2** | Request/response schemas and typed settings; validates every payload at the boundary. |
| <img src="https://cdn.simpleicons.org/sqlalchemy/D71F00" width="30" height="30" alt="SQLAlchemy" /> | **SQLAlchemy 2** | ORM for transactions, alerts, cases, rules, team, threats and the audit log. |
| <img src="https://cdn.simpleicons.org/sqlite/888888" width="30" height="30" alt="SQLite" /> | **SQLite** | Zero-config default datastore; swap in Postgres with one env var. |
| <img src="https://cdn.simpleicons.org/pandas/888888" width="30" height="30" alt="pandas" /> | **pandas** | Loading the event log and building the modelling matrices. |
| <img src="https://cdn.simpleicons.org/numpy/888888" width="30" height="30" alt="NumPy" /> | **NumPy** | Vectorised numeric computation throughout features and scoring. |
| <img src="https://cdn.simpleicons.org/scikitlearn/F7931E" width="30" height="30" alt="scikit-learn" /> | **scikit-learn** | Logistic-regression benchmark, Isolation Forest, metrics and the preprocessing pipeline. |

_Also used in the ML stack (no public brand mark):_ **LightGBM** (the served gradient-boosted model), **SHAP** (`TreeExplainer` for explanations), **imbalanced-learn** (the SMOTE comparison), **NetworkX** (fan-in/fan-out mule-ring graph features), **Uvicorn / Gunicorn** (ASGI servers), **PyArrow** (Parquet I/O).

### Delivery and infrastructure

| | Technology | Role in this project |
| --- | --- | --- |
| <img src="https://cdn.simpleicons.org/nodedotjs/5FA04E" width="30" height="30" alt="Node.js" /> | **Node.js 18+** | Runtime for the Next.js console and the toolchain. |
| <img src="https://cdn.simpleicons.org/npm/CB3837" width="30" height="30" alt="npm" /> | **npm** | Installs and scripts for the frontend. |
| <img src="https://cdn.simpleicons.org/docker/2496ED" width="30" height="30" alt="Docker" /> | **Docker** | Containerises the API and the web app; `docker compose up` runs the full stack. |
| <img src="https://cdn.simpleicons.org/git/F05032" width="30" height="30" alt="Git" /> | **Git** | Version control. |
| <img src="https://cdn.simpleicons.org/github/888888" width="30" height="30" alt="GitHub" /> | **GitHub** | Source hosting and the README/portfolio surface. |

_Optional, production-shaped path:_ <img src="https://cdn.simpleicons.org/apachekafka/888888" width="18" height="18" alt="Kafka" /> **Apache Kafka** (durable event bus), <img src="https://cdn.simpleicons.org/redis/DC382D" width="18" height="18" alt="Redis" /> **Redis** (feature cache / stream counters), <img src="https://cdn.simpleicons.org/postgresql/4169E1" width="18" height="18" alt="PostgreSQL" /> **PostgreSQL** (records).

---

## Quick start

Prerequisites: **Python 3.11+** and **Node.js 18+**.

```powershell
# 1. Install dependencies (backend + web)
python run.py --install

# 2. Start everything: scoring API + web console
python run.py
```

Then open:

- **Web console** — <http://localhost:3000>
- **Scoring API** — <http://127.0.0.1:8000>
- **API docs (Swagger)** — <http://127.0.0.1:8000/docs>

Useful flags: `python run.py --backend-only`, `--web-only`, `--backend-port 8000`, `--web-port 3000`.

### Retraining

```powershell
cd backend
python -m pipeline.train
```

Writes the model artifacts and the aggregate `models/metrics.json` that the **Model Health** screen reads.

### Docker (optional)

```powershell
docker compose up --build
```

---

## Configuration

Copy [`backend/.env.example`](backend/.env.example) to `backend/.env` and adjust. All values are optional. The most important settings:

| Setting | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLite by default; any SQLAlchemy URL works (e.g. `postgresql+psycopg://…`). |
| `MODEL_DIR` | Where the trained `.pkl` artifacts and metrics JSON live. |
| `SIMULATE`, `SIM_INTERVAL_S` | Toggle and pace the live replay loop. |
| `WARN_/STEP_UP_/HOLD_/BLOCK_THRESHOLD` | The graded-response cut-offs on the 0–1 risk score. |
| `AUTH_ENABLED`, `JWT_SECRET`, `TOKEN_TTL_MINUTES` | Token auth for real deployments. |
| `RATE_LIMIT_PER_MIN` | Per-IP token-bucket limit (returns HTTP 429). |
| `DEMO_READONLY` | Keeps the public demo read-only for anonymous visitors. |
| `ADMIN_KEY` | The owner's secret that unlocks configuration writes. |
| `BUS_BACKEND`, `KAFKA_BOOTSTRAP` | In-process bus (default) or the durable Kafka path. |

---

## Security and authorisation

This is a **portfolio / research prototype on synthetic data**, published for viewing only — see [License](#license). The application itself is hardened so that visitors cannot reconfigure it:

**Owner-gated configuration (enforced in the backend, not by hiding buttons).**

Every write to rules, the threat feed and team/RBAC is protected by a FastAPI dependency that requires the owner's `ADMIN_KEY` via the `X-Admin-Key` header:

```python
# backend/app/security.py  (simplified)
def require_admin(request: Request, x_admin_key: str = Header(default="")):
    expected = _configured_admin_key(request)          # settings.admin_key
    if not expected or not x_admin_key or not hmac.compare_digest(x_admin_key, expected):
        raise HTTPException(status_code=403, detail="Admin access only")

# backend/app/routers/rules.py
@router.patch("/rules/{rule_id}", dependencies=[Depends(require_admin)])
def update_rule(rule_id: str, payload: RuleUpdate): ...
```

- The same protection covers `POST /rules`, `POST/PATCH /threats` and `PATCH /team`.
- A `PermissionMiddleware` additionally maps `/api/rules → manage_rules`, `/api/threats → manage_threats`, `/api/team → manage_team`; when `AUTH_ENABLED=false` **and** `DEMO_READONLY=true`, all such writes are rejected with **HTTP 403** so an anonymous visitor can never change settings, while scoring / investigation flows keep working.
- **Set `ADMIN_KEY` to a long random value in your host's environment settings.** Never commit it, and never put it in frontend code — hiding a button is never enough, because the API can always be called directly.

**Other safeguards**

- **PBKDF2** password hashing (120k iterations, per-user salt) and **HMAC-signed** bearer tokens with expiry.
- **Role-based access control** with a permission catalog; owner override for break-glass writes.
- **Identifier masking** (`user123@upi → u***3@upi`) on display surfaces.
- **Token-bucket rate limiting** (HTTP 429, health checks exempt).
- **Hash-chained, tamper-evident audit log** — each row commits to the previous row's SHA-256 digest (`services/audit.py`), so editing or deleting any row breaks verification of every later row.
- **Data safety** — never stores or logs a PIN, OTP or bank secret; a human review path always exists and a model score alone never permanently freezes an account.

---

## Customer App — end-to-end test results

The **Customer App** is the centre of the demo: pick a scenario, watch the payment being stopped, then open the alert and read why. Each row below was run against the live stack — scam buttons via `POST /api/simulate/scenario`, the normal payment via `POST /api/transactions` — using the served combined model.

| Scenario | Expected decision | Actual decision | Risk score | Records created | Pass |
| --- | --- | --- | --: | --- | :--: |
| SIM-swap / device takeover | Block | **BLOCK** | 0.918 | txn + alert + case | ✅ |
| Mule ring | Block | **BLOCK** | 0.939 | txn + alert + case | ✅ |
| Fake QR (`qr_scam`) | Block | **BLOCK** | 0.934 | txn + alert + case | ✅ |
| Collect-request / payment link | Block | **BLOCK** | 0.906 | txn + alert + case | ✅ |
| Impersonation ("digital arrest") | Block | **BLOCK** | 0.940 | txn + alert + case | ✅ |
| Normal payment (₹200, regular merchant) | Approve | **APPROVE** | 0.074 | txn only | ✅ |

For every scenario the payer sees a plain-language **reason** (e.g. *"New device and unusually high amount"*), the transaction appears in **Transactions**, any alert appears in **Alerts**, the dashboard counters update, a **Case** can be opened from the alert and shows the same transaction id, and re-running the scenario produces a **distinct new record** without duplicating the previous one.

---

## Evaluation methodology

| Metric | Why it matters |
| --- | --- |
| Precision / Recall / F1 | Balance caught fraud against false alarms |
| PR-AUC | The right curve when the fraud class is rare |
| FPR | The share of genuine payments wrongly flagged |
| Rupees saved vs. genuine payments delayed | The business trade-off |
| p95 latency | The sub-200 ms serving goal (**achieved ≈ 4 ms**) |
| PSI drift | Detects when live traffic stops resembling training data |

**Discipline enforced in code, not just documented:** time-based splits only, no look-ahead features, held-out scam archetype, and class weighting compared against SMOTE.

---

## Project structure

```
├── run.py              # one-command local launcher (API + web)
├── docker-compose.yml  # optional containerised stack
├── backend/            # FastAPI scoring API, rules engine, ML pipeline, simulator
│   ├── app/            # ASGI app, config, ORM, schemas, services, routers, ML, security
│   ├── pipeline/       # leakage-free training + evaluation
│   └── simulator/      # 10k-user / 1k-merchant UPI traffic generator
├── web/                # Next.js analyst console
│   └── src/app/        # Command Center · Transactions · Alerts · Cases · Rules ·
│                       #   Model Health · Customer App (+ optional routes)
├── models/             # trained artifacts + metrics.json (feature contract)
├── data/               # generated dataset (events, users, merchants, manifest)
└── Github Readme Screenshots/   # console screenshots used in this README
```

---

## Screenshots

Every capture below is from the running app on **synthetic data**. Each name is followed by a short note on **what the screen does and how it works**.

### Command Center — the landed overview
![Command Center overview](./Github%20Readme%20Screenshots/command-center-overview.png)

The default landing screen. KPI cards (payments, fraud rate, rupees blocked, p95 latency), the decision-mix donut, the fraud-rate trend and the newest flagged payments are all recomputed from **persisted rows** on every request — never random numbers.

### Command Center — live transaction stream
![Command Center live stream](./Github%20Readme%20Screenshots/ommand-center-live-stream.png)

The real-time feed. Every payment scored by the simulator or the Customer App is pushed over a **WebSocket** and slides in with its decision, risk score and top reason — the same value you see when you open the transaction.

### Command Center — identity / profile menu
![Command Center profile menu](./Github%20Readme%20Screenshots/command-center-profile-menu.png)

The top-right identity control. The public demo signs in as **Fraud Analyst** with a small **Demo** badge; the menu exposes the theme toggle and the read-only demo reset. Identity is read from the API, not hard-coded in the button.

### Transactions — full list
![Transactions all approved](./Github%20Readme%20Screenshots/transactions-all-approved.png)

The payments table with no filter: decision chip, amount, merchant, city, channel and risk score. Search and filters run **server-side** (`?decision=`, `?min_risk=`, `?q=`) so the table stays fast on large volumes.

### Transactions — filtered to high risk
![Transactions filtered high risk](./Github%20Readme%20Screenshots/transactions-filtered-high-risk.png)

The same table filtered to the small high-risk slice (STEP_UP / HOLD / BLOCK and a minimum risk), which is how an analyst triages a queue that is otherwise dominated by genuine payments.

### Transactions — manual scoring
![Transactions manual scoring](./Github%20Readme%20Screenshots/transactions-manual-scoring.png)

Manually score one payment: enter amount, merchant and city and submit. It is posted to `POST /api/transactions/ingest` and runs through the **exact same** features → model → rules → decision pipeline as live traffic, returning the waterfall and reasons.

### Alerts — analyst queue
![Alerts queue](./Github%20Readme%20Screenshots/alerts-queue.png)

Alerts are raised only for HOLD and BLOCK decisions, with a severity, the linked transaction and an acknowledge action. Because STEP_UP is handled customer-side, the queue size stays **proportionate to the real fraud rate** instead of flooding.

### Cases — investigation workspace
![Cases investigation workspace](./Github%20Readme%20Screenshots/cases-investigation-workspace.png)

Open a case from an alert, assign it, add timestamped notes and mark it fraud or false alarm. Confirmed outcomes are written back as **training labels** through the feedback loop, so the case queue becomes the model's supervision.

### Rules Engine
![Rules Engine](./Github%20Readme%20Screenshots/rules-engine.png)

The transparent, configurable layer: amount, velocity, device-risk, geo-mismatch and night-time-high-value rules, each with a threshold and severity, plus a live "test against recent transactions" preview. In the public demo the **save buttons are disabled and the backend independently rejects writes** via `ADMIN_KEY`, so hiding the button is not the only protection.

### Model Health — metrics & top features
![Model Health overview](./Github%20Readme%20Screenshots/model-health-overview.png)

The served model's held-out metrics (precision, recall, F1, PR-AUC, ROC-AUC, FPR, p95 latency), the combined-score weights and the SHAP feature importances that drive the explanations.

### Model Health — drift & versions
![Model Health drift versions](./Github%20Readme%20Screenshots/model-health-drift-versions.png)

Population Stability Index (PSI) per feature plus the model version history — the monitored distance between the training distribution and live traffic, and which artifact is currently active.

### Customer App — scam simulation
![Customer App scam simulation](./Github%20Readme%20Screenshots/customer-app-scam-simulation.png)

The centre of the demo: a mock UPI payer with one-tap scam buttons (SIM swap, mule ring, fake QR, collect request, digital arrest) and a normal-payment field. Each button runs the **real** scoring pipeline and returns the decision together with the reason the payer is shown.

### Customer App — stopped payment (hold / block)
![Customer App payment hold](./Github%20Readme%20Screenshots/customer-app-payment-hold.png)

The payer's view of a stopped payment: the graded action, the plain-language reason and the next step — so a flagged payment is explained to the user rather than silently failing.

### Scam Checker — message risk
![Scam Checker](./Github%20Readme%20Screenshots/scam-checker.png)

Paste a suspicious SMS or payment note and get a risk verdict with the matched signals. Runs in English, Hindi and Hinglish.

### Scam Checker — digital-arrest message
![Scam Checker digital arrest](./Github%20Readme%20Screenshots/scam-checker-digital-arrest.png)

An English "digital arrest" / fake-officer message flagged as high risk.

### Scam Checker — Hindi KYC fraud
![Scam Checker Hindi KYC](./Github%20Readme%20Screenshots/scam-checker-hindi-kyc.png)

A Hindi KYC-fraud message flagged — the checker is not English-only.

### Scam Checker — Hinglish QR scam
![Scam Checker Hinglish QR](./Github%20Readme%20Screenshots/scam-checker-hinglish-qr.png)

A Hinglish (Hindi + English) QR-scam message flagged, matching how real messages are written.

### Scam Checker — fake refund link
![Scam Checker refund link](./Github%20Readme%20Screenshots/scam-checker-refund-link.png)

A fake refund / payment-link message flagged.

---

## License

**Proprietary — all rights reserved. No use without written permission.**

This repository (code, models, datasets, documentation, designs and screenshots) is the exclusive property of the copyright holder. Copying, forking, cloning, mirroring, re-uploading, deploying, training on, or using any part of it — for any purpose, commercial or non-commercial — requires prior, explicit, written authorisation. Viewing the repository does **not** grant a licence. See the full [LICENSE](LICENSE) for the exact terms.

> © 2026 S K Ismail. All Rights Reserved.

---

## Author

**S K Ismail**
Built as an end-to-end, honest-about-its-limits fraud-detection portfolio project.
