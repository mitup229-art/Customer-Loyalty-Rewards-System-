# Customer Loyalty Rewards System 🏭🎁

A robust, fraud-resistant loyalty rewards application designed for manufacturing clients who sell physical products in packaging boxes. 

The system implements cryptographic single-use code redemption, double-entry points accounting, brute-force security controls, a rewards redemption marketplace, and a real-time factory operations management dashboard.

---

## 🌟 Key Capabilities & Problems Solved

### 1. Proof of Purchase via Packaging Codes
- **Physical Verification:** High-entropy 12-character unique codes (e.g. `WX9K-87TQ-2M4V`) printed under a scratch panel or inside product boxes so codes cannot be scanned or copied in store aisles.
- **Unambiguous Alphabet:** Codes use Crockford Base32 characters (`23456789ABCDEFGHJKLMNPQRSTUVWXYZ`), eliminating easily confused characters like `0/O` and `1/I`.
- **Zero Plaintext Storage:** Plain codes are generated in memory and exported directly to CSV for the box print shop. The database persists **only SHA-256 hashes**. Even if the database is leaked, codes cannot be reversed or pre-redeemed.

### 2. Multi-Layer Anti-Fraud & Race Condition Immunity
- **Atomic Single-Use State Transitions:** Redemptions execute an atomic SQL update (`UPDATE codes SET status = 'redeemed' ... WHERE code_hash = :hash AND status = 'unused'`). Simultaneous race-condition attempts are physically incapable of double-spending.
- **Brute-Force Rate Limiting:** 5 consecutive invalid code submissions triggers an immediate 15-minute IP and account lockout.
- **Daily Redemption Caps:** Caps max redemptions to 20 codes per user per day to stop automated reward farming.
- **Auditable Double-Entry Ledger:** Balances are backed by an immutable `points_ledger` table recording every credit, debit, and adjustment.
- **Administrative Controls:** Factory owners can instantly void entire production batches, void single suspect codes, or suspend abusive accounts.

### 3. Factory Owner Operations Dashboard
- **Production Batch Generation:** Generate 1 to 50,000 codes per batch with custom points per product, with 1-click CSV download formatted for package printing.
- **Catalog & Stock Management:** Configure digital discount vouchers (with instant auto-generated promo codes) and physical merchandise.
- **Physical Fulfillment Pipeline:** Track orders (`pending` $\rightarrow$ `shipped` $\rightarrow$ `fulfilled` or `cancelled`), enter courier tracking numbers, and automatically issue point refunds upon order cancellations.
- **Real-Time Analytics & Anomaly Monitor:** Live redemption rate percentages, total points in circulation, and flagged suspicious IP addresses.

---

## 🛠️ Technology Stack

| Layer | Component | Description & Rationale |
|---|---|---|
| **Backend** | Python 3.11+, FastAPI | High-performance async framework with typed Pydantic models and auto-generated OpenAPI documentation (`/docs`). |
| **Authentication** | Google OAuth 2.0 / OIDC + Dev Mode | Zero password liability using Google's immutable `sub` claim. Includes a 1-click Dev login toggle for local evaluation without external Google Cloud setup. |
| **Database & ORM** | SQLite (WAL mode) / SQLAlchemy 2.0 | Full ACID transaction isolation with Write-Ahead Logging and foreign key constraints enabled. Fully compatible with PostgreSQL for production scale. |
| **Frontend** | Jinja2 + Tailwind CSS + HTMX | Clean, modern UI rendered server-side without complex Node.js build pipelines or JavaScript framework bloat. |
| **Testing** | pytest, pytest-asyncio, concurrent.futures | Comprehensive automated test suite including concurrency stress testing simulating multi-threaded double-redemption attacks. |

---

## 🚀 Quickstart & Setup Instructions

### 1. Clone & Set Up Virtual Environment

```bash
# Clone the repository
git clone <your-repository-url>
cd "Customer Loyalty Rewards system"

# Create and activate a Python virtual environment
python -m venv venv

# On Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# On macOS / Linux:
source venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

The application runs immediately with standard defaults. To configure Google OAuth for production, supply your credentials from Google Cloud Console:
```env
GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-google-client-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/google/callback
ADMIN_EMAILS=factory.owner@example.com,admin@example.com
ENABLE_DEV_LOGIN=true
```

### 4. Run the Application

```bash
uvicorn app.main:app --reload --port 8000
```

Open your browser to:
- **Application Portal:** [http://localhost:8000](http://localhost:8000)
- **Interactive Swagger API Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)

> [!NOTE]
> When `ENABLE_DEV_LOGIN=true`, the login page provides 1-click evaluation buttons ("👤 As Customer" and "🏭 As Factory Admin"), allowing you or your evaluator to test all roles instantly without setting up Google credentials!

---

## 🧪 Running the Automated Test Suite

Run the full pytest suite:

```bash
pytest -v
```

### Concurrency Stress Test Highlight
To specifically run the multi-threaded race condition stress test:

```bash
pytest tests/test_concurrency.py -v
```
*This test spawns 10 concurrent threads simultaneously submitting the exact same physical code at the same millisecond, verifying that strictly 1 thread succeeds and exactly 9 threads are rejected.*

---

## 📁 Repository Structure & Required Deliverables

- `README.md` &mdash; Project overview, tech stack, setup, and test instructions.
- `ASSUMPTIONS.md` &mdash; Thorough analysis and justification of every business and engineering assumption.
- `ARCHITECTURE.md` &mdash; System architecture diagram, ER diagram, and security workflows.
- `AI_LOG.md` &mdash; Detailed log of 5–10 key AI prompts and reviews, including 2+ documented cases of AI errors and how they were caught and corrected.
- `.env.example` &mdash; Safe environment template without committed credentials.
- `tests/` &mdash; Automated test suite covering code generation, atomic redemption, brute-force rate-limiting, and reward catalog.
- `app/` &mdash; Complete, modular FastAPI application code.
