# Nexus — Security

| | |
|---|---|
| **Status** | **Approved as the Phase 1 baseline** by the project owner, 2026-12-24, as of commit `22452b7`. Items marked Open, Proposed or Deferred keep that status. Phase 1 is not authorized by this approval |
| **Last updated** | 2026-12-25 (**Phase 2 authorized** by the project owner, [DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1); earlier the same day (Batches 1 to 5 and the design-decision closures, ADR-005 §6, points 9 and 10; Phase 2 not authorized); earlier the same day (`auth_consume_token` adoption recorded, §4.8); before that 2026-12-24 (`OQ-19` visibility clarified by the project owner, §9); before that 2026-12-12 (revision 2.7 — see [REVISION_SUMMARY](REVISION_SUMMARY.md)) |
| **Related** | [TENANT_ISOLATION](TENANT_ISOLATION.md) (multi-tenant controls live there), [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §5–§7, [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §6–§9, [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md), [ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md), [ADR-008](decisions/ADR-008-OBJECT-STORAGE.md), [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md), [TESTING](TESTING.md) |

This document sets the security baseline for Nexus. The target is the **OWASP ASVS Level 2** controls that apply to the system (NFR-02). Tenant isolation is the most important security property and has its own document.

---

## 1. Security Principles

1. **Deny by default.** No authorization rule means no access.
2. **Defense in depth.** No single control is relied on.
3. **Least privilege.** Separate DB roles, scoped secrets, minimal grants.
4. **Fail closed.** A missing context, an unknown role or a failed check results in denial.
5. **Never trust the client.** That includes tenant identifiers, IDs, roles and hidden UI.
6. **Secure by default in code.** Safe helpers are the easiest path, and unsafe patterns are blocked by linting or review.

## 2. Assets and Trust Boundaries

| Asset | Sensitivity |
|---|---|
| Tenant business data (projects, tasks, comments, attachments) | High: customer confidential |
| User credentials and sessions | Critical |
| Personal data (names, emails) | High: GDPR-relevant (`OQ-11`) |
| Audit logs | High: integrity matters |
| Secrets (DB passwords, signing keys, provider keys) | Critical |

Trust boundaries: **browser ↔ API** (untrusted input), **API ↔ PostgreSQL/Redis** (internal network, authenticated), **API/worker ↔ external providers** (email, IdP, storage), **operator ↔ production** (privileged access, §10).

## 3. Authentication — Agreed (review), recorded in [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) (Accepted, §6 scope)

| Control | Requirement |
|---|---|
| Method (MVP) | Email and password. All flows are REST `/auth/*`. |
| Password storage | **Argon2id** using the **`argon2-cffi`** library (`OQ-23`, Answered by the project owner, 2026-12-19). Parameters are tuned against the production hardware; the values still depend on the hosting target (`OQ-09`). |
| Password policy | Minimum 12 characters, no forced composition rules (following NIST SP 800-63B), checked against known-breached passwords (`OQ-23`, Answered, 2026-12-19) |
| Breached-password check | **Have I Been Pwned Pwned Passwords API, k-anonymity.** Runs on registration, password change and password reset. The application computes the SHA-1 hash locally, sends **only its first five characters**, and compares the returned suffixes locally. The password and the full hash are **never** sent. **Fail closed:** if HIBP is unavailable, the password-setting operation is rejected. Outbound requests are permitted **only** to the fixed, approved HIBP endpoint, for this purpose (§4.6). |
| Brute-force protection | Rate limits per account and per IP (Redis), with progressive delay; values, and refusal of sign-in while Redis is unavailable, in [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.10 (*project owner, 2026-12-25*). Responses look the same whether or not the email exists (`R-11`). |
| Email verification | **Required** before the user can create or join a tenant |
| Sessions | Opaque token (≥ 256 bits), stored as a hash in **PostgreSQL**; cookie `__Host-nexus_session; Secure; HttpOnly; Path=/; SameSite=Lax`, no `Domain`; rotated on login, password change and authentication-strength change; idle expiry 24 hours, absolute expiry 14 days (*project owner, 2026-12-25*; security review signed off, `OQ-26` closed) |
| Logout | Server-side revocation. "Log out everywhere" is supported. A password reset ends all sessions; *(2026-12-25)* a password change ends all other sessions. |
| Tokens (invitations, password resets, email verification) | High-entropy, stored **hashed**, single-use, short expiry. Derived by the restricted email-delivery worker from a canonical, domain-separated HMAC input bound to purpose, event, tenant, user, subject and expiry; consumed atomically; superseded by newer requests (revision 2.2, [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2). Never placed in the outbox, Celery messages, Redis or logs. *Revision 2.4:* the plaintext token exists only in the email-delivery worker's memory and is transmitted only inside the email body to the provider; its hash is committed before sending; link rewriting and click tracking are disabled for these emails; *Revision 2.5:* the link carries the token in the **URL fragment** (Proposed, `OQ-31`, [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.9): never sent to servers or in `Referer`; removed from the address bar immediately; held only in memory; no third-party scripts on landing routes. The database cannot verify that a stored hash matches the emailed token, or that a reported provider success is genuine; both are explicit trust boundaries on the email-delivery worker, narrowed by checks in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.5. |
| MFA | **Deferred.** Data-model and session hooks exist (`user_credentials.kind`, `sessions.auth_methods`). Gate: first customer requirement or before the public beta. |
| SSO (OIDC/SAML), SCIM | **Deferred**, same gate. Needs its own ADR. |
| **Identity linking** | **Agreed (review):** external identities are keyed by the immutable `(identity_provider_id, subject)`. **No automatic linking by email address alone.** A session created by tenant A's identity provider can enter only tenant A (`R-17`, T11). |

## 4. Web and API Protections

### 4.1 CSRF

Cookie-based authentication requires CSRF protection. **Same-origin deployment** (Agreed (review), [ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.4) serves the SPA, `/auth/*` and `/graphql` from one origin, so the application needs **no CORS at all**. The controls, enforced by **Nexus's own middleware** on `/auth/*` and `/graphql` rather than by framework defaults, are:

1. `SameSite=Lax` on the `__Host-` session cookie (`Strict` is **Open**, `OQ-26`).
2. **POST only** for every state-changing request; no state changes on `GET`.
3. `Content-Type: application/json` only. Form encodings and `multipart/form-data` are rejected.
4. A required custom header `X-Nexus-Client: web`, which a cross-origin page cannot set without a CORS preflight. Same-origin deployment never grants that preflight. `X-Nexus-Tenant` is also non-simple and adds the same protection.
5. The `Origin` header, when present, must equal the application origin.
6. Login is covered by the same rules (login CSRF).
7. Public marketing pages live on a **different registrable domain**, so they are not same-site with the application.
8. GraphQL multipart uploads are **not** enabled (`C-01`). Files go directly to object storage ([ADR-008](decisions/ADR-008-OBJECT-STORAGE.md), Deferred).
9. Future OIDC flows use `state`, `nonce` and PKCE.

### 4.2 XSS

- Vue escapes interpolated content by default. **`v-html` is forbidden for user content**, enforced by the lint rule `vue/no-v-html` ([ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md)).
- **Structured rich text (Agreed (review)).** Task descriptions and comments are stored as a structured JSON document, validated against an allow-listed schema on the server, and rendered node by node through Vue components. Nothing user-written is ever parsed as HTML. The schema, editor and link rules are **Deferred** to [ADR-009](decisions/ADR-009-RICH-TEXT-FORMAT.md) (gate: before Phase 5). *(Revision 2: replaces "sanitize HTML on the server".)*
- Uploaded files are never served inline from the application origin (§4.7).
- **Content Security Policy:** `default-src 'self'`, no `unsafe-inline` scripts, `frame-ancestors 'none'`, `connect-src 'self'` (same origin), `img-src` adding only the object-storage download domain when attachments exist.
- **CSP compatibility check (Phase 1):** a Nuxt SPA build may contain inline bootstrap scripts. The built `index.html` must be tested under this CSP. If inline scripts exist, they are allowed by hash, never by `unsafe-inline`.

### 4.3 Security headers

`Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` (minimal), and CSP as above. They are set at the same-origin reverse proxy or in the API middleware (location **Open**, `OQ-09`).

### 4.4 Input validation

- GraphQL types give structural validation. Pydantic service inputs enforce semantics: lengths, formats, allowed values.
- Every string has a maximum length. Every list has a maximum size.
- The request body size is capped (100 KB for GraphQL).

### 4.5 GraphQL-specific

- **Trusted documents in production (Agreed (review))**: only operations from the frontend build manifest are executed ([ADR-007](decisions/ADR-007-GRAPHQL-CLIENT.md) §2.4).
- Depth, alias and token limits, a nested-connection cap, pagination caps, POST only, no batching, field suggestions off, errors masked in production, introspection disabled in production. See [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §9.
- **Visibility-aware DataLoaders (Agreed (review))**: nested fields and `node(id:)` enforce the same visibility rules as top-level queries ([GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §8, `R-16`).

### 4.6 SSRF

There are no user-supplied URLs fetched by the server in the MVP scope. The only approved outbound request is the breached-password check to the fixed HIBP Pwned Passwords endpoint (§3, `OQ-23`); it takes no user-supplied URL. If one is added later (webhooks, link previews, avatar URLs), it needs an allow-list or egress controls and a block on private IP ranges.

### 4.7 File storage — pattern Agreed (review), details Deferred ([ADR-008](decisions/ADR-008-OBJECT-STORAGE.md))

- GraphQL manages metadata and **authorizes before signing**. The browser uploads to and downloads from **private** object storage directly, through **short-lived signed URLs**. File bytes never pass through the API.
- Object keys are generated by the server (`tenants/{tenant_id}/attachments/{attachment_id}`). User filenames are stored only in the database.
- Downloads force `Content-Disposition: attachment` (except an allow-list of raster images) and are served from the storage/CDN domain, **never from the application origin**.
- Signed URLs are bearer credentials: never logged, never cached by the GraphQL client.
- The tenant prefix is not a security boundary while one credential can sign for the whole bucket. Authorization before signing is, and it is tested.

### 4.8 Database privilege boundary (revision 2.6)

The full role-versus-operation matrix, `PUBLIC` revocations and guard-trigger hardening are in [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.6. In summary:
- no runtime role is a superuser, has `BYPASSRLS`, owns a table, holds `TRUNCATE`, `TRIGGER` or `REFERENCES`, is a member of the migrator, owner or predefined roles, or may `SET session_replication_role`;
- `PUBLIC` has no `CONNECT` or `TEMPORARY` on the application database or on `postgres`, `template1` and `template0`, so a Nexus login role reaches the application database only (project owner, 2026-12-25; [ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.1);
- guard triggers are `ENABLE ALWAYS`;
- every `SECURITY DEFINER` function is on a reviewed allow-list;
- *(revision 2.7)* each `SECURITY DEFINER` function has its own `NOLOGIN` owner holding only that function's column privileges (three mail owners; `nexus_token_consume_owner`, adopted 2026-12-25; one owner for each of the three outbox terminal-state functions and one for the global security-event writer, 2026-12-25);
- token consumption moves into `auth_consume_token` (adopted by the project owner, 2026-12-25; function contract approved the same day), which removes `nexus_app`'s access to token hashes. This is justified by correctness, not as protection against a compromised `nexus_app`, which can still rewrite password hashes ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.8).

These are design requirements. They are demonstrated by the catalog and privilege tests ([TESTING](TESTING.md) §5.5), not by this document.

### 4.9 Email provider webhooks (revision 2.6)

Delivery-event webhooks are authenticated by **signature verification over the raw body and a timestamp, before parsing**, with a constant-time comparison, a replay window and secret rotation. IP allow-lists or Basic authentication alone are not accepted. Events are de-duplicated by provider event ID and tolerate out-of-order delivery ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.7). Error-reporting tools must scrub URL fragments and `/auth/*` request bodies ([ADR-003](decisions/ADR-003-AUTHENTICATION-AND-SESSIONS.md) §2.9.1).

## 5. Authorization

The full model is in [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §7 and [GRAPHQL_ARCHITECTURE](GRAPHQL_ARCHITECTURE.md) §7. In summary: two-level RBAC (tenant and project), named permissions, **authoritative checks in the service layer**, deny by default, `NOT_FOUND` for resources outside the tenant, and **visibility-aware DataLoaders** so that no nested path bypasses a visibility rule. Tenant membership and role are verified on every request with no cache ([ADR-004](decisions/ADR-004-TENANT-RESOLUTION.md)).

Sensitive operations need extra protection:

| Operation | Extra control |
|---|---|
| Give or remove the `owner`/`admin` role, or invite, resend or revoke for these roles | Owner only; audited. All Phase 2 tenant permissions: [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) §7.1 |
| Remove the last owner | Blocked, with a lock on the active Owner rows *(2026-12-25)* |
| Deactivate a member *(2026-12-25)* | Owners: anyone. Admins: Members and Guests only |
| Delete a tenant | *Not in Phase 2 (project owner, 2026-12-25).* Owner only; re-authentication (proposed); delayed purge; deletion request audited (`OQ-19`) |
| Export tenant data | Admin+; audited; download link expires |

## 6. Data Protection

| Area | Control |
|---|---|
| In transit | TLS 1.2+ everywhere public. TLS to managed PostgreSQL and Redis in production (`OQ-09`). |
| At rest | Disk and volume encryption from the hosting provider (`OQ-09`). Backups encrypted. |
| Field-level | Only token and secret **hashes** are stored. No field-level encryption of business data in the MVP (**Open**, compliance-driven). |
| PII minimization | Collect only the name and email for users. Logs exclude PII where possible and never include secrets or tokens. |
| Retention and deletion | Policy **Open** (`OQ-11`). Deletion behaviour is in [DATABASE_DESIGN](DATABASE_DESIGN.md) §7. |

## 7. Secrets Management

- No secrets in the repository, in Docker images or in the frontend bundle. Only `.env.example` with placeholder values is committed.
- Local development uses `.env` files (git-ignored). Production uses the secret store of the hosting platform (`OQ-09`).
- Separate credentials for each environment and each role (`nexus_app`, `nexus_migrator`, and from revision 2.1 `nexus_outbox_relay`, available only to the relay process).
- *(2.1, revised 2.2)* The email-token derivation keys ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2 g) and the email-provider credentials are available **only to the email-delivery worker** (`nexus_mailer`). Never to the API, the relay or ordinary workers. Keys are versioned by `key_id`, rotated and retired by the documented procedure, with a compromise procedure. `nexus_mailer` database credentials are likewise restricted to that worker. *(2.3)* The relay is a separate process and never holds token keys; keys have `active`/`retiring`/`revoked` states, and a compromised key is handled by the emergency-invalidation runbook ([ADR-005](decisions/ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.2 g).
- A rotation procedure is documented for each secret before the beta.
- Secret scanning in CI. The tool is **Open** and needs approval as an additional technology.

## 8. Supply Chain

- Lockfiles committed: `uv.lock`, `pnpm-lock.yaml`. Installs in CI are frozen and lockfile-only.
- Minimal, pinned base images, rebuilt regularly. Containers run as a non-root user.
- Dependency vulnerability scanning in CI (tool **Open**, e.g. `pip-audit` or the hosting platform's native scanning; needs approval).
- New dependencies are added by pull request with justification (working rule 5).

## 9. Logging, Auditing and Monitoring

| Log type | Content | Retention |
|---|---|---|
| Application logs | Structured: `request_id`, `tenant_id`, `user_id`, operation, latency, error code | **Open** |
| Audit events | Security-relevant actions ([DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6), MVP scope per `OQ-19` (Answered, project owner, 2026-12-19): successful and failed sign-ins; sign-outs and session revocations; password changes and resets; email verification; invitation creation, acceptance and revocation; membership activation, deactivation and removal; tenant role changes; important tenant settings changes; data exports; tenant deletion requests. Append-only. Visible to tenant Owners and Admins for their own tenant only; no cross-tenant visibility and no platform-operator access (`OQ-13`). *Clarified by the project owner, 2026-12-24:* this visibility covers `audit_events` only; tenant Owners and Admins cannot read account-wide events in `global_security_events` ([DEVELOPMENT_ROADMAP](DEVELOPMENT_ROADMAP.md) §1.1, C14). `audit_events` records only the listed events that have verified tenant context; for those without it, see [DATABASE_DESIGN](DATABASE_DESIGN.md) §4.6.1. | `audit_events` only: 12 months, **provisional** (`OQ-19`), subject to `OQ-11` and future compliance or customer requirements. `global_security_events`: 12 months, **provisional** (project owner, 2026-12-25), no purge before `OQ-11` is resolved |
| Security alerts | Bursts of failed logins, rate-limit spikes, repeated `NOT_FOUND` patterns that suggest ID enumeration; *(2026-12-25)* mail failures and failed security-event writes | *(Project owner, 2026-12-25)* Structured logs and counters with fixed codes now; a real alert channel before production. Tooling **Open** (`OQ-14`) |

## 10. Operational Security

- Production access is limited to named operators, uses MFA, and is audited.
- Operator access to tenant data follows [TENANT_ISOLATION](TENANT_ISOLATION.md) §8.
- Backups are tested by restoring them regularly (RPO/RTO placeholders in NFR-06).
- An incident response plan, including tenant notification for breaches, must exist before the beta (**Open**).

## 11. Security Testing

Full strategy: [TESTING](TESTING.md).

| Activity | When |
|---|---|
| Ruff security rules (`S` / flake8-bandit equivalent) | Every commit (no new tool needed) |
| Mypy strict | Every commit |
| ESLint including `vue/no-v-html` ([ADR-002](decisions/ADR-002-FRONTEND-QUALITY-TOOLING.md)) | Every commit |
| Tenant isolation suite ([TENANT_ISOLATION](TENANT_ISOLATION.md) §9), **run as `nexus_app`** | Every commit, as a blocking gate |
| AuthN/AuthZ tests (role matrix per operation; visibility through every edge) | Every commit |
| CSRF, cookie-attribute and trusted-document tests | Every commit |
| Invitation lookup function tests (grants, exact match, minimal columns) | Every commit |
| CSP compatibility check of the built SPA | Phase 1, then every merge to main |
| Dependency scanning | Every commit / daily (tool **Open**) |
| Playwright security smoke tests (session expiry, logout, tenant switch clears data) | Every merge to main |
| External penetration test | Before the public beta (Phase 8) |

## 12. Known Security Gaps in the Agreed Stack

These need decisions, not assumptions:

1. ~~A password hashing library and a breached-password check (`OQ-23`).~~ *Answered by the project owner, 2026-12-19: `argon2-cffi` (Argon2id) and the HIBP Pwned Passwords k-anonymity API, fail closed (§3). Argon2id parameter values still depend on `OQ-09`. (The authentication method itself is Agreed (review), ADR-003.)*
2. SSO/MFA implementation and its libraries (**Deferred**, ADR-003 §2.7).
3. A rich-text editor and document schema (**Deferred**, ADR-009). An HTML sanitizer is needed only if the structured approach fails.
4. A secret scanning tool and a dependency vulnerability scanner.
5. Observability and alerting (`OQ-14`).
6. Edge protection: WAF, TLS termination, DDoS protection and the same-origin reverse proxy, which depend on the hosting target (`OQ-09`).
7. *(new)* The AsyncSession concurrency strategy (`OQ-22`), which is a correctness and isolation concern until a prototype validates it (ADR-005 §2.5).
8. *(new)* Session timeout values and the `SameSite` level (`OQ-26`).
