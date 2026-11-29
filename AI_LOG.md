# AI Interaction & Decision Log (AI_LOG.md)

This log documents the collaborative engineering process between the developer and the AI assistant for Assignment 2: Customer Loyalty Rewards System. It adheres to the rubric requirement of documenting key prompts, strategic decisions, and at least 2 documented cases where the AI made an error or suboptimal suggestion, how it was noticed, and how it was resolved.

---

### Entry 1: Core Stack & Authentication Architecture
- **Date:** Phase 1
- **Prompt:**
  > *"We need to design a Customer Loyalty Rewards System for a factory producing goods in physical boxes. The core challenges are proof of purchase, fraud prevention, and factory owner management. Let's decide on the stack and authentication strategy using Python."*
- **AI Suggestion:**
  The AI suggested a decoupled React Single Page Application (SPA) frontend paired with a FastAPI REST backend, using traditional email/password login stored in the database with Bcrypt and JWT bearer tokens.
- **Developer Review & Correction (Mistake Case 1):**
  - **Issue Identified:**
    1. Introducing a React frontend introduces Node.js, npm dependencies, Vite/Webpack build steps, and CORS complexity. For an assignment with a live demo where "you must be able to explain every line," a separate JS frontend doubles the code surface area without adding core functionality.
    2. Storing user passwords adds unnecessary liability (salting, password resets, dictionary attacks) when the brief allows Google OAuth.
  - **How It Was Corrected:**
    The developer instructed the AI to pivot to **FastAPI with server-rendered Jinja2 templates, HTMX, and Tailwind CSS (via CDN)** for a clean, unified Python codebase. Furthermore, authentication was switched to **Google OAuth 2.0 / OpenID Connect (using the stable `sub` claim)**, along with a mock toggle (`ENABLE_DEV_LOGIN`) so evaluators can test the system locally without setting up Google Cloud API keys.

---

### Entry 2: Code Generation & Storage Security
- **Date:** Phase 2
- **Prompt:**
  > *"How should the unique codes printed inside the product boxes be generated and stored in the database so that factory admins can generate and verify them?"*
- **AI Suggestion:**
  The AI drafted a schema where raw generated alphanumeric codes (e.g. `ABCD-1234-EFGH`) were stored in plaintext in a `codes` table with an `is_redeemed: bool` column, verified via:
  ```python
  code_obj = db.query(Code).filter(Code.code == user_input).first()
  if not code_obj.is_redeemed:
      code_obj.is_redeemed = True
  ```
- **Developer Review & Correction (Mistake Case 2):**
  - **Issue Identified:**
    This approach contained two critical security vulnerabilities:
    1. **Data Breach Vulnerability:** Storing plain codes in the database means any employee, contractor, or hacker with read access to the database or SQL backups can steal all unredeemed codes and liquidate the loyalty points.
    2. **TOCTOU Race Condition:** The application-level check (`if not code_obj.is_redeemed`) is vulnerable to Time-of-Check to Time-of-Use race conditions. Two simultaneous HTTP requests with the exact same code could both read `is_redeemed == False` before either updates it, awarding double points.
  - **How It Was Corrected:**
    The developer rejected plaintext code storage and instructed the AI to implement:
    1. **One-Way Cryptographic Storage:** Plain codes are generated in-memory and immediately exported to a downloadable CSV for the factory print shop; **only their SHA-256 hashes are persisted** in the database.
    2. **Atomic SQL State Transition:** Redemptions execute an atomic database-level update:
       ```sql
       UPDATE codes
       SET status = 'redeemed', redeemed_by_user_id = :user_id, redeemed_at = :now
       WHERE code_hash = :hash AND status = 'unused'
       ```
       If the affected row count is 0, the code was either already redeemed or invalid, preventing race conditions entirely.

---

### Entry 3: Python Compatibility & F-String Syntax Error
- **Date:** Phase 3
- **Prompt:**
  > *"Implement the reward catalog fulfillment logic, including tracking numbers and cancellation status updates."*
- **AI Suggestion:**
  The AI implemented `update_claim_fulfillment` in `catalog_service.py` with the following audit logging statement:
  ```python
  details_json=f'{{"claim_id": {claim.id}, "old_status": "{old_status}", "new_status": "{new_status}", "tracking": "{tracking_number or \'\'}"}}'
  ```
- **Developer Review & Correction (Mistake Case 3):**
  - **Issue Identified:**
    In Python versions prior to 3.12, backslashes (`\`) are strictly forbidden inside f-string expression brackets. Running the test suite immediately triggered a `SyntaxError: f-string expression part cannot include a backslash`. Additionally, using Pydantic's `EmailStr` in `schemas.py` failed during test loading because `email-validator` was not declared in `requirements.txt`.
  - **How It Was Corrected:**
    The developer noticed the test crash, extracted the expression into a standalone clean variable (`safe_tracking = tracking_number or ""`), and added `email-validator` to `requirements.txt` to guarantee clean execution across all standard Python 3.11+ environments.

---

### Entry 4: Multi-Threaded Concurrency Test Database Scoping
- **Date:** Phase 4
- **Prompt:**
  > *"Write an automated concurrency test simulating 10 concurrent threads attempting to redeem the exact same physical code at the same millisecond."*
- **AI Suggestion:**
  The AI created `test_concurrency.py` using `ThreadPoolExecutor`, but inside the worker threads it instantiated sessions using the production `SessionLocal` from `app.database` rather than the test fixture's isolated session factory.
- **Developer Review & Correction (Mistake Case 4):**
  - **Issue Identified:**
    When running `pytest`, the test suite initialized tables in `test_loyalty.db` via `conftest.py`, but the AI's worker threads attempted to execute queries against the uninitialized default database, resulting in `sqlite3.OperationalError: no such table: users`.
  - **How It Was Corrected:**
    The developer redirected the worker threads to import `TestingSessionLocal` and explicitly ensure SQLite Write-Ahead Logging (`PRAGMA journal_mode=WAL`) was active on the shared test engine, allowing all 10 threads to simultaneously battle for the same row lock. The test passed with flying colors: strictly 1 thread succeeded and 9 threads were rejected.

---

### Entry 5: Auditability & Double-Entry Ledger System
- **Date:** Phase 5
- **Prompt:**
  > *"Design the balance tracking for customers when redeeming codes and claiming physical or digital rewards."*
- **AI Suggestion:**
  The AI proposed directly incrementing and decrementing the `User.points_balance` column during transactions.
- **Developer Review & Refinement:**
  - **Discussion:**
    While updating `points_balance` alone is functional, it leaves no audit trail. If a customer questions why their balance changed, or if an administrator suspects fraud, there is no ledger of individual events.
  - **Implementation Decision:**
    The developer required an immutable **`PointsLedger`** table. Every credit or debit creates a discrete row with a signed delta (`+100`, `-250`), transaction reason (`code_redemption`, `reward_claim`, `reward_refund`), and foreign key reference. The user's cached `points_balance` is updated atomically within the same transaction.

---

### Entry 6: PowerShell Shell-Interpolation Glitch in Database Migration
- **Date:** Phase 6
- **Prompt:**
  > *"Change reward denominations from dollars to Indian Rupees (₹)."*
- **AI Suggestion:**
  The AI attempted an in-line PowerShell one-liner `python -c "... .replace('$10', '₹100').replace('$25', '₹250') ..."` to migrate the database values.
- **Developer Review & Correction (Mistake Case 5):**
  - **Issue Identified:**
    In Windows PowerShell, `$10` and `$25` within double quotes are evaluated as shell environment variables. Since `$10` was undeclared, PowerShell expanded it to an empty string `""`. Consequently, Python executed `.replace("", "₹250")`, which inserted `"₹250"` between every single character of the reward titles and descriptions (e.g. `₹250D₹250i₹250g₹250i₹250t₹250a₹250l...`), causing the text in the browser UI to glitch with repeated currency strings.
  - **How It Was Corrected:**
    The developer identified the glitch in the live UI, explained the PowerShell escaping failure, created an isolated script without shell interpolation (`reset_rewards`), sanitized the database tables, and re-seeded clean UTF-8 Rupee records.

---

### Summary of AI Collaboration & Governance
Throughout the project, AI was utilized as an accelerator for boilerplate code, HTML templating, and test scaffolding. However, every cryptographic decision, concurrency pattern, schema constraint, and error condition was critically inspected, tested, and corrected by the developer to ensure a sound, defensible software architecture.
