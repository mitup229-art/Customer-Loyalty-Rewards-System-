# Engineering Assumptions & Decision Rationale

This document details all business and technical assumptions made to address ambiguities in the assignment brief, along with the reasoning behind each decision.

---

### 1. Customer Identity & Authentication
- **Assumption:** Customers authenticate using **Google OAuth 2.0 / OpenID Connect (OIDC)**. The primary unique key for a customer in the database is Google's stable subject identifier (`sub`), not their email address.
- **Why this option was chosen:**
  - **No Password Liability:** Eliminates storing, hashing, salting, or resetting passwords.
  - **Verified Identity:** Google handles email verification and MFA, reducing fake account bot creation compared to unverified email/password forms.
  - **Immutable Identifier:** Users can change their Google primary email address; using the stable `sub` claim ensures customer loyalty records remain linked to the actual account.
- **Trade-off & Fraud Mitigation:** Google accounts are free to create, meaning bad actors could hypothetically create multiple Google accounts to redeem codes. However, since each physical product box contains only one single-use code, generating 10 accounts does not multiply reward value unless physical boxes were obtained. In addition, per-IP rate limits and a per-user daily redemption cap (20 codes/day) are enforced.
- **Testing & Grader Convenience:** To allow graders to test the system without configuring Google Cloud Console OAuth keys, an optional `ENABLE_DEV_LOGIN=true` mode is provided. This is clearly separated from the production OIDC flow.

---

### 2. Physical Proof of Purchase
- **Assumption:** A high-entropy, 12-character alphanumeric code formatted as `XXXX-XXXX-XXXX` is printed **inside the box** or concealed under a scratch-off latex panel.
- **Why this option was chosen over alternatives:**
  - *Receipt OCR / Upload:* Fragile, easy to forge with Photoshop or receipt generators, high human review cost.
  - *Retailer POS Integration:* Completely unrealistic for an independent manufacturing factory selling through varied wholesale and third-party retail channels.
  - *Inside Box / Scratch Card:* The factory controls the printing process during packaging. A code inside the box cannot be viewed or photographed in store aisles without visibly tampering with the product packaging.

---

### 3. Code Security & Cryptographic Storage
- **Assumption:** Codes are generated using a cryptographically secure pseudorandom number generator (`secrets` module) and stored in the database exclusively as **SHA-256 hashes**.
- **Why this option was chosen:**
  - **High Entropy:** 12 uppercase alphanumeric characters (excluding ambiguous characters like `0`/`O` and `1`/`I`) yield over $32^{12} \approx 1.15 \times 10^{18}$ combinations, rendering brute-force guessing mathematically infeasible.
  - **Zero Database Exposure:** Even if the database is leaked or accessed by an unauthorized employee, plain codes cannot be recovered or pre-redeemed because SHA-256 is a one-way cryptographic hash.
  - **Factory Printing Workflow:** The plain codes are generated in memory and exported directly to a downloadable CSV for the factory print shop, after which only the hashes remain stored.

---

### 4. Product Catalog & Points per Box
- **Assumption:** The factory manufactures **multiple products / batch runs**, and the points value is configured per batch at creation time (e.g., standard box = 100 points, premium box = 250 points).
- **Why this option was chosen:**
  - Real-world factories sell product tiers of varying retail prices. Flat points across all products fails to incentivize higher-margin product sales.
  - Configuring points at the batch level allows the factory owner to run promotional campaigns (e.g., "Double points holiday batch") without modifying application code.

---

### 5. Double-Redemption & Concurrency Prevention
- **Assumption:** Code redemption must be strictly atomic at the database level.
- **Why this option was chosen:**
  - In high-concurrency environments, two parallel requests with the same code could read `status == 'unused'` simultaneously and both credit points.
  - We use an atomic `UPDATE codes SET status = 'redeemed', redeemed_by = :user_id, redeemed_at = :now WHERE code_hash = :hash AND status = 'unused'` pattern inside an isolated database transaction. If the affected row count is 0, the code was already consumed or does not exist.
  - Pytest includes automated concurrent execution simulating simultaneous redemption requests.

---

### 6. Reward Types & Fulfillment Model
- **Assumption:** The rewards catalog supports two distinct reward types:
  1. **Digital Rewards (Instant):** E-vouchers, coupon codes, and discount links generated and delivered immediately upon redemption.
  2. **Physical Rewards (Merchandise / Factory Gifts):** Physical items requiring customer shipping details, tracked via an admin fulfillment queue (`pending` $\rightarrow$ `shipped` $\rightarrow$ `fulfilled` or `cancelled`).
- **Why this option was chosen:**
  - Balances instant customer gratification (digital vouchers) with factory branding (branded physical merchandise).
  - The admin dashboard provides a dedicated claims pipeline so factory staff can fulfill physical shipments and mark tracking numbers.

---

### 7. Points & Code Expiration
- **Assumption:**
  - **Codes:** Remain valid indefinitely unless explicitly voided by the factory owner (or set with an optional batch expiry date).
  - **Points:** Do not expire by default. A points expiration policy in a box-based loyalty program causes customer frustration and churn unless explicitly required by local compliance.

---

### 8. System Roles & Scale
- **Assumption:**
  - **Roles:** Two primary roles: `Customer` and `Factory Admin`. Admin privileges are assigned by matching authenticated Google emails against an environment allowlist (`ADMIN_EMAILS`).
  - **Scale Scope:** Designed to support batches of 1,000 to 100,000 codes per production run, with SQLite (dev/grading) and full compatibility with PostgreSQL for multi-node production deployment.
