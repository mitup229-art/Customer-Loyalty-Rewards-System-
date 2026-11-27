# AI Interaction & Decision Log (AI_LOG.md)

This log documents the collaborative development between the developer and AI assistant, adhering to the assignment requirement of documenting 5–10 key prompts/interactions, explicitly including cases where the AI made incorrect or suboptimal suggestions, how the mistake was detected, and how it was corrected.

---

### Entry 1: Project Scoping & Core Stack Selection
- **Prompt:**
  > *"We need to build a customer loyalty rewards system for a factory selling products in boxes. The core challenges are proof of purchase, fraud prevention, and factory owner management. Let's decide on the stack and authentication strategy using Python."*
- **AI Suggestion:**
  The AI suggested building a decoupled React frontend with a FastAPI backend and standard username/password authentication with JWTs.
- **Developer Review & Correction (Case 1 of AI Mistake / Bad Suggestion):**
  - **Issue Identified:** 
    1. A separate React frontend doubles the code surface area and maintenance overhead for a live demo, requiring npm dependencies, build scripts, and CORS management without adding grading value.
    2. Storing customer passwords adds unnecessary liability and security risks (salting, password resets, brute force dictionary attacks) when the brief specifically allows Google OAuth.
  - **How It Was Fixed:**
    The developer instructed the AI to pivot to **FastAPI with server-rendered Jinja2 templates, HTMX, and Tailwind CSS (via CDN)** for a unified, clean, single-language codebase. Furthermore, authentication was switched to **Google OAuth 2.0 / OpenID Connect**, with an optional developer mock toggle for easy grading without external Google API credentials.

---

### Entry 2: Anti-Fraud & Code Storage Security
- **Prompt:**
  > *"How should the codes printed inside the product boxes be stored in the database so that factory admins can generate and verify them?"*
- **AI Suggestion:**
  The AI initially provided a schema where the raw generated alphanumeric codes (e.g., `A1B2-C3D4-E5F6`) were stored directly in plaintext in a `codes` table with an `is_redeemed` boolean column.
- **Developer Review & Correction (Case 2 of AI Mistake / Vulnerability):**
  - **Issue Identified:**
    Storing raw redemption codes in plaintext is a critical security vulnerability:
    1. If the database is compromised, dumped, or inspected by unauthorized personnel, all unredeemed codes can be stolen and redeemed.
    2. A simple `if code.is_redeemed == False: code.is_redeemed = True` application-level check has a severe **time-of-check to time-of-use (TOCTOU) race condition**, allowing two simultaneous HTTP requests to both succeed in redeeming the same code.
  - **How It Was Fixed:**
    The developer rejected the plaintext schema and instructed the AI to implement:
    1. **One-Way Cryptographic Hashing:** Plain codes are generated in-memory, exported immediately to CSV for the box printer, and **only their SHA-256 hashes are persisted** in the database.
    2. **Atomic SQL Execution:** Redemption must use an atomic database-level update (`UPDATE codes SET status = 'redeemed' ... WHERE code_hash = :hash AND status = 'unused'`) or row-level transaction locks to guarantee that two concurrent threads cannot both redeem the same code.

---

### Entry 3: Designing the Double-Entry Points Ledger
- **Prompt:**
  > *"Design the balance tracking system for customer points. A simple `points_balance` column on the User model is easiest."*
- **AI Reasoning & Implementation:**
  While a single `points_balance` field is fast to query, it is non-auditable and prone to drift or unauthorized modifications. The AI collaborated with the developer to implement an immutable **`points_ledger`** table. Every balance change (earning points from a code, spending points on a reward, or admin adjustments) creates a discrete ledger entry with a signed `delta`, timestamp, and reference ID. The user's cached `points_balance` is updated synchronously within the same transaction and can be re-verified by summing the user's ledger rows.

---

### Upcoming Interactions to be Logged:
- Entry 4: Implementing Rate Limiting and Brute-Force Lockout
- Entry 5: Concurrency Pytest Design for Double-Redemption Immunity
- Entry 6: Physical vs. Digital Reward Claim Pipeline & Admin Control
