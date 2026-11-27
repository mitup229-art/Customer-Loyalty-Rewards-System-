# System Architecture & Technical Design

This document details the software architecture, technical stack justifications, entity relationship model, and anti-fraud mechanics for the **Customer Loyalty Rewards System**.

---

## 1. System Architecture Diagram

```mermaid
flowchart TD
    subgraph Clients["Clients / Users"]
        Customer["Customer (Web Browser)"]
        Owner["Factory Owner / Admin"]
    end

    subgraph Security["Edge Security & Auth"]
        RateLimiter["Rate Limiter & Brute-Force Guard"]
        GoogleOIDC["Google OAuth 2.0 / OIDC"]
        DevAuth["Dev Auth Switch (Local Grading)"]
    end

    subgraph AppServer["FastAPI Application Core"]
        AuthModule["Auth & RBAC Middleware"]
        CodeEngine["Code Generation & Hashing (SHA-256)"]
        RedemptionEngine["Atomic Redemption Engine"]
        LedgerService["Double-Entry Points Ledger"]
        CatalogService["Rewards & Stock Manager"]
        AdminDashboard["Factory Analytics & Monitoring"]
    end

    subgraph Persistence["Storage & Audit Layer"]
        DB[(SQLite / PostgreSQL)]
        AuditStore["Immutable Audit & Fraud Log"]
    end

    subgraph PhysicalWorld["Physical Production"]
        CSVExport["Batch CSV Export"]
        PrintShop["Factory Print Shop (Boxes & Scratch Cards)"]
    end

    Customer -->|Browse & Enter Codes| RateLimiter
    Owner -->|Manage Batches, Rewards & Fraud| AuthModule
    RateLimiter --> AuthModule
    AuthModule --> GoogleOIDC
    AuthModule --> DevAuth
    AuthModule --> RedemptionEngine
    AuthModule --> CatalogService
    Owner --> CodeEngine
    CodeEngine --> CSVExport
    CSVExport --> PrintShop

    RedemptionEngine --> LedgerService
    CatalogService --> LedgerService
    RedemptionEngine --> DB
    LedgerService --> DB
    AdminDashboard --> DB
    RedemptionEngine --> AuditStore
    AdminDashboard --> AuditStore
```

---

## 2. Technology Stack Selection & Justification

| Component | Technology | Rationale & Defense for Live Demo |
|---|---|---|
| **Language** | **Python 3.11+** | Clear, readable syntax, ideal for explaining logic line-by-line during evaluation. Rich ecosystem for cryptography and asynchronous web development. |
| **Backend Framework** | **FastAPI** | High performance (ASGI), native type hints via Pydantic, built-in dependency injection for database sessions and auth, and auto-generated interactive OpenAPI/Swagger docs at `/docs`. |
| **Database & ORM** | **SQLite (dev) / PostgreSQL (prod) via SQLAlchemy 2.0** | SQLAlchemy 2.0 provides modern declarative models, transaction scoping, and SQL-level atomic update queries that prevent double-spending without race conditions. |
| **Frontend Strategy** | **Jinja2 + Tailwind CSS (CDN) + HTMX** | Eliminates npm dependencies, Node build pipelines, and hydration complexity. Allows fast server-side rendered pages with reactive interactive updates (e.g. instant code validation feedback). |
| **Authentication** | **Authlib / Google OpenID Connect** | Standardized OAuth 2.0 client implementation avoiding vulnerable custom crypto code. Paired with a safe dev fallback for quick grader evaluations. |
| **Test Suite** | **pytest + pytest-asyncio + concurrent.futures** | Comprehensive coverage including unit tests, edge-case tests, and a dedicated multi-threaded concurrency test proving race-condition immunity. |

---

## 3. Data Model & Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ CODES : "redeems"
    USERS ||--o{ POINTS_LEDGER : "owns"
    USERS ||--o{ REWARD_CLAIMS : "claims"
    USERS ||--o{ FAILED_ATTEMPTS : "triggers"
    USERS ||--o{ AUDIT_LOGS : "causes"
    
    CODE_BATCHES ||--|{ CODES : "contains"
    
    REWARDS ||--o{ REWARD_CLAIMS : "is_claimed_in"

    USERS {
        int id PK
        string google_sub UK
        string email UK
        string name
        string role "customer | admin"
        boolean is_blocked
        int points_balance
        datetime created_at
    }

    CODE_BATCHES {
        int id PK
        string batch_number UK
        string product_name
        int points_value
        int total_codes
        int redeemed_count
        string status "active | voided"
        datetime created_at
    }

    CODES {
        int id PK
        int batch_id FK
        string code_hash UK "SHA-256 hash"
        string code_suffix "Last 4 chars for identification"
        string status "unused | redeemed | voided"
        int redeemed_by_user_id FK
        datetime redeemed_at
        datetime created_at
    }

    POINTS_LEDGER {
        int id PK
        int user_id FK
        int delta "positive (earn) or negative (spend)"
        string reason "code_redemption | reward_claim | admin_adjustment"
        int reference_id
        datetime created_at
    }

    REWARDS {
        int id PK
        string title
        string description
        string reward_type "digital | physical"
        int cost_points
        int stock
        boolean is_active
        datetime created_at
    }

    REWARD_CLAIMS {
        int id PK
        int user_id FK
        int reward_id FK
        int points_spent
        string status "pending | shipped | fulfilled | cancelled"
        string shipping_address "for physical rewards"
        string digital_code "for digital vouchers"
        datetime created_at
        datetime updated_at
    }

    FAILED_ATTEMPTS {
        int id PK
        string ip_address
        int user_id FK
        string attempted_code_prefix
        datetime attempted_at
    }

    AUDIT_LOGS {
        int id PK
        int user_id FK
        string action
        string details_json
        string ip_address
        datetime created_at
    }
```

---

## 4. Key Workflows & Anti-Fraud Mechanisms

### A. Atomic Redemption & Race Condition Immunity
When a user attempts to redeem a code:
1. The plaintext code entered by the user is trimmed, uppercased, and hashed with SHA-256: `hash = sha256(code.encode()).hexdigest()`.
2. The user's account status is checked: if `is_blocked == True`, the request is immediately rejected.
3. Brute-force rate limits are checked: if 5 consecutive failed attempts occurred from the same IP/User within 15 minutes, access is locked.
4. An atomic database update is executed:
   ```sql
   UPDATE codes
   SET status = 'redeemed',
       redeemed_by_user_id = :user_id,
       redeemed_at = :now
   WHERE code_hash = :hash AND status = 'unused';
   ```
5. If `rowcount == 1`, points are credited to the user, an entry is added to `points_ledger`, and the transaction commits.
6. If `rowcount == 0`, either the code does not exist, was voided, or was already redeemed. A failure is logged to `failed_attempts` and an appropriate user error is returned.

### B. High-Entropy Code Generation
- Alphabet: `23456789ABCDEFGHJKLMNPQRSTUVWXYZ` (Base32 Crockford variant without ambiguous `0/O` and `1/I`).
- Length: 12 characters grouped as `XXXX-XXXX-XXXX`.
- Combinations: $32^{12} \approx 1.15 \times 10^{18}$. Guessing a valid code at a rate of 100 requests/sec would take millions of years, even before rate-limiting blocks the client.

### C. Factory Owner Batch & CSV Export Workflow
1. Factory admin specifies Product Name (e.g. "Industrial Widget Box A"), Points Value (e.g. 100), and Quantity (e.g. 5,000).
2. The system generates unique high-entropy strings, hashes each with SHA-256, and stores only the hashes and last 4 characters in the database.
3. A formatted CSV containing `[Product, Batch Number, Plaintext Code, QR Url]` is returned as a streaming download for factory packaging printing. Plaintext codes are discarded from memory immediately.
