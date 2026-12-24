# ADR-003: Authentication, Sessions and Same-Origin Deployment

| | |
|---|---|
| **Status** | **Accepted** (2026-12-17) for the scope in §6. §2.9 remains **Proposed**. |
| **Date** | 2026-12-12 (2026-12-25: §2.10 session and sign-in rules and §2.11 security review added and signed off, `OQ-26` closed; amended in revision 2.1: §2.8 linking conditions; revision 2.5: §2.9 **proposed** email-link token transport, for review; revision 2.6: §2.9.1 Phase 2 verification criteria — §2.9 remains Proposed; 2026-12-17: acceptance scope §6, breached-password check and `OQ-26` gate clarified; 2026-12-19: `OQ-23` answered by the project owner — §2.1, §4, §5, §6 updated; 2026-12-24: §2.9.1 landing pages and invitation-link verification by phase (Phases 2, 3 and 4) stated — no criterion changed, §2.9 remains Proposed) |
| **Resolves** | `OQ-02` (MVP part only). SSO, SAML, SCIM and MFA remain **Deferred**. |
| **Related** | [SYSTEM_ARCHITECTURE](../SYSTEM_ARCHITECTURE.md) §5, [SECURITY](../SECURITY.md) §3–§4, [DATABASE_DESIGN](../DATABASE_DESIGN.md) §4.2–§4.3, [ADR-004](ADR-004-TENANT-RESOLUTION.md) |
| **Blocks** | Phase 2 |

## 1. Context

FastAPI has no built-in authentication (ADR-001 §5.2). B2B buyers will eventually expect SSO and MFA, but the MVP needs a simple, secure sign-in that does not block that path. The architecture review found three problems with the earlier baseline:

1. Sessions stored only in Redis can be evicted when Redis also acts as a cache, and Redis cannot easily list every session of a user.
2. Per-tenant SSO combined with globally unique emails allows **account takeover across tenants** if accounts are linked by email.
3. The API's origin was undecided. That affects cookie attributes, CORS and CSRF.

## 2. Decision

> **Direction: Agreed (review, 2026-12-12)** — email/password MVP, Argon2id, email verification, PostgreSQL-backed opaque sessions, same-origin deployment, CSRF protection, SSO/MFA designed for but not built, and the identity-linking rule in §2.8. **Proposed:** the details below unless marked otherwise.

### 2.1 MVP authentication method

| Element | Decision |
|---|---|
| Method | **Email and password** |
| Password hashing | **Argon2id**. Parameters are tuned to the production hardware and recorded in configuration (values depend on `OQ-09`). Library: **`argon2-cffi`** (`OQ-23`, Answered by the project owner, 2026-12-19). |
| Password policy | At least 12 characters. Checking against known breached passwords is **required**. Method (`OQ-23`, Answered, 2026-12-19): the **Have I Been Pwned Pwned Passwords API with k-anonymity**, on registration, password change and password reset. Only the first five characters of the locally computed SHA-1 hash are sent; returned suffixes are compared locally; the password and full hash are never sent. **Fail closed:** if HIBP is unavailable, the password-setting operation is rejected. Outbound requests are permitted only to the fixed, approved HIBP endpoint, for this purpose. No forced composition rules (NIST SP 800-63B). |
| Email verification | **Required** before a user can create or join a tenant |
| Password reset | High-entropy single-use token, stored as a hash, short expiry. Using it ends all existing sessions. |
| Brute-force protection | Rate limits per IP address and per account, with progressive delay. Responses look the same whether or not the account exists. |

The email sending provider remains **Open** (`OQ-08`). Until it is decided, verification and reset are tested through a development mail sink. Production sign-up cannot open before `OQ-08` is resolved.

### 2.2 Sessions: opaque and stored in PostgreSQL

| Element | Decision |
|---|---|
| Token | At least 256 random bits from a cryptographically secure generator, sent only in the cookie |
| Storage | **PostgreSQL `sessions` table** (global, not tenant-owned), keyed by `sha256(token)`. The raw token is never stored. |
| Columns (conceptual) | `id`, `user_id`, `token_hash` (unique), `created_at`, `last_seen_at`, `idle_expires_at`, `absolute_expires_at`, `auth_methods` (e.g. `{password}`), `auth_tenant_id` (NULL for password sessions; reserved for SSO), `user_agent`, `ip`, `revoked_at` |
| Lifetime | Idle timeout **and** absolute timeout. Values (*project owner, 2026-12-25*): idle **24 hours**, absolute **14 days** (§2.10). Security review signed off by the project owner, 2026-12-25 (§2.11; `OQ-26` closed). |
| Rotation | A new token is issued on login, on password change and on any change to authentication strength (for example after MFA, in the future) |
| Logout | Server-side revocation. "Log out everywhere" revokes every session of the user. |
| `last_seen_at` updates | Saved at most once a minute to avoid a write on every request |
| Clean-up | Expired and revoked rows are removed by a scheduled maintenance job, which does not run before `OQ-11` is resolved *(project owner, 2026-12-25)* |
| Tenant binding | **None.** A session identifies a user, not a tenant. Tenant access is checked per request ([ADR-004](ADR-004-TENANT-RESOLUTION.md)). |

A Redis cache in front of the sessions table is **Deferred**. It will be added only if measurements show the lookup matters, and if added, PostgreSQL stays the source of truth.

### 2.3 Cookie

`__Host-nexus_session=<token>; Secure; HttpOnly; Path=/; SameSite=Lax`, with **no** `Domain` attribute.

- The `__Host-` prefix makes the browser refuse the cookie unless it is `Secure`, has `Path=/` and has no `Domain`. Sibling subdomains therefore cannot set or overwrite it.
- `SameSite=Lax` is **selected** (*project owner, 2026-12-25*). `SameSite=Strict` is not used. It is possible under same-origin deployment, but it breaks session continuity when a user follows a link from email or chat into the app (the first request arrives without a cookie). The project owner signed off the security review (§2.11) on 2026-12-25; `OQ-26` is closed.

### 2.4 Same-origin deployment

**Proposed:** the SPA, the REST authentication endpoints and GraphQL are all served from **one origin** behind one reverse proxy:

| Path | Served by |
|---|---|
| `/` (and SPA routes) | Static Nuxt SPA assets |
| `/auth/*` | FastAPI REST |
| `/graphql` | FastAPI + Strawberry |
| `/health/*` | FastAPI REST (may be restricted to the internal network at the edge) |

Local development reproduces this with the Nuxt development proxy or a reverse proxy in Docker Compose. The choice between the two is made in Phase 1 and needs no ADR, as long as both use the same paths.

**Consequences:** no CORS configuration is needed for the application. Third-party cookie blocking does not apply. The CSP `connect-src` can be `'self'`. Public marketing pages, if any, live on a **different registrable domain**, so a compromise of the marketing site does not count as same-site to the application.

The production host and reverse proxy remain **Open** (`OQ-09`). Same-origin is a **requirement** on whatever is chosen there.

### 2.5 Authentication endpoints are REST

All authentication flows use REST under `/auth/*`: `login`, `logout`, `logout-all`, `register`, `verify-email`, `request-password-reset`, `reset-password`, `change-password` *(2026-12-25)*, and later `oidc/login` and `oidc/callback`. GraphQL exposes **read-only** identity data (`me`, `myTenants`) and no sign-in mutation.

Reasons: the endpoint that sets the cookie owns it; rate limiting and audit logging are simpler; and external identity-provider redirects are REST by nature.

### 2.6 CSRF (applies to `/auth/*` and `/graphql`)

Enforced by **Nexus's own middleware**, not by framework defaults:

1. State-changing requests must use `POST`. No state changes on `GET`.
2. `Content-Type: application/json` is required. Form encodings and `multipart/form-data` are rejected.
3. A custom header `X-Nexus-Client: web` is required. A cross-origin page cannot set it without a CORS preflight, which same-origin deployment never grants.
4. The `Origin` header, when present, must equal the application origin.
5. Login is covered by the same rules, which protects against **login CSRF**.
6. The future OIDC flow uses `state`, `nonce` and PKCE.

### 2.7 Designed for SSO and MFA, not implemented (Deferred)

The MVP data model and session model include the following hooks, so that SSO and MFA can be added without a migration of existing data:

| Hook | Purpose |
|---|---|
| `user_credentials.kind` allows `password`, `totp`, `webauthn`, `oidc`, `saml`. Only `password` is used in the MVP. | New methods are new rows, not new columns on `users` |
| `sessions.auth_methods` and `sessions.auth_tenant_id` | A tenant policy can later require MFA or SSO for access |
| A **tenant authentication policy check** during tenant resolution ([ADR-004](ADR-004-TENANT-RESOLUTION.md) §2.3, step 6) | The single place where "this tenant requires SSO/MFA" will be enforced. In the MVP every tenant accepts password sessions, so the check always passes. |

### 2.8 SSO identity linking rule (Agreed (review) — binding on the future SSO design)

1. An external identity is keyed by the **immutable provider identity**: `(identity_provider_id, subject)`. It is **never** keyed by email.
2. **No automatic linking by email address alone.** An email claim from an identity provider never, by itself, grants access to an existing Nexus user.
3. **Linking an external identity to an existing Nexus user (amended in revision 2.1).** Every one of the following conditions that applies must hold. None of them is sufficient on its own:
   1. **Verified email assertion.** The identity provider asserts the email address **as verified** (for example an OIDC `email_verified = true` claim, or the equivalent signed SAML attribute), in a correctly validated assertion from the provider configured for that tenant. An unverified or missing assertion never links.
   2. **Verified domain ownership, where applicable.** If linking relies on the email's domain (for example "every `@acme.com` account may link through Acme's identity provider"), the tenant must have proved ownership of that domain (for example through a DNS verification record). A tenant can never claim users in a domain it has not verified. Domains of public email providers can never be claimed.
   3. **An explicit, tenant-approved linking policy.** A tenant owner or admin must have enabled linking for that identity provider, with a defined scope (which domains, whether existing users must confirm). The default is **off**: with no policy, nothing links automatically.
   4. **User confirmation, where the policy requires it.** If the policy requires it, or if domain ownership does not apply, the existing user confirms the link while signed in to their existing account with their current credentials.

   The link is recorded as a `user_credentials` row keyed by `(identity_provider_id, subject)` and written to `audit_events` in the tenant concerned. Later sign-ins match only on `(identity_provider_id, subject)`. If the provider later changes the email claim, the link does not move. Unlinking is always possible for the user and for the tenant's admins. The exact procedure, the verification method and the UI are decided in the future SSO ADR.
4. A session created through tenant A's identity provider carries `auth_tenant_id = A` and can establish tenant context **only for tenant A**. **Linking never extends the identity provider's reach:** a linked user who also belongs to tenant B must still sign in to tenant B by tenant B's accepted method.
5. **Nothing in this section is implemented in the MVP.** SSO, SAML, SCIM and MFA remain **Deferred** (§5). This section only constrains their future design.

### 2.9 Email-link token transport — Proposed amendment (revision 2.5, addresses `OQ-31`)

*This is a **proposed** decision recorded for review. It changes nothing in §2.1–§2.8, and takes effect only when this ADR is accepted with it.*

**Question.** Verification, password-reset and invitation emails contain a link that carries a single-use token. Where in the URL should the token be?

| Concern | Query string `https://app/verify-email?token=…` | URL fragment `https://app/verify-email#token=…` |
|---|---|---|
| Server and proxy access logs | The token is in the request line and is logged by the reverse proxy and any CDN/edge, unless every layer redacts it | **Never sent to any server.** Browsers do not transmit the fragment. |
| `Referer` leakage | The full URL, including the query, is sent as `Referer` on **same-origin** requests the landing page makes (current `Referrer-Policy: strict-origin-when-cross-origin`), so it can reach API logs. Cross-origin requests receive only the origin. | Fragments are **never** included in `Referer` |
| Browser history and sync | Stored, unless the page replaces the URL | Stored, unless the page replaces the URL. Same in both cases, so mitigated the same way (below). |
| Email security scanners / link prefetch | They issue a `GET`. Harmless, because consumption is `POST`-only (§2.6). The token still reaches the server log. | They issue a `GET` **without** the token. Harmless. |
| Frontend handling | Read from `route.query` | Read from `location.hash`. The SPA already requires JavaScript, so there is no loss. |
| Analytics and third-party scripts | Any script on the page can read `location.href`, **and** automatic page-view tracking commonly sends the URL with its query | Any script on the page can read `location.href`. Page-view tracking usually omits the fragment, but **not reliably**. |
| Link-rewriting gateways and email clients | Preserved | Generally preserved, **but must be verified** with the target email clients and security gateways |
| Verification endpoint | Unchanged: `POST /auth/verify-email` with a JSON body | Unchanged |

**Recommendation (Proposed): URL fragment.** It removes the two server-side exposure channels, access logs and `Referer`, by construction rather than by redaction. The remaining client-side exposures are equal for both options and are handled by the rules below.

**Rules (Proposed), applying to the verification, reset and invitation landing routes:**

1. The landing page reads the token from the fragment, keeps it **only in component memory** (never in Pinia persisted state, `localStorage`, `sessionStorage`, cookies or logs), and **immediately** calls `history.replaceState` to remove the fragment, before any other script runs and before any network request.
2. The token is sent **only** as the JSON body of a `POST` to the consuming endpoint (`/auth/verify-email`, `/auth/reset-password`, or the invitation-acceptance operation), with the §2.6 rules applied (`X-Nexus-Client` header, `Origin` check). It never appears in a URL that reaches a server.
3. **No analytics or third-party scripts** load on these routes (CSP, [SECURITY](../SECURITY.md) §4.2–§4.3). The routes are excluded from any future page-view tracking.
4. These routes send `Referrer-Policy: no-referrer`, as defence in depth.
5. Endpoint responses use `Cache-Control: no-store` and never echo the token. Request bodies of `/auth/*` are never logged.
6. If the page is reloaded after the fragment was removed, the token is gone. The user clicks the email link again. The link still works, because the token was not consumed.
7. Password reset: the token is held in memory until the form is submitted. Leaving the page discards it.

**What remains undecided:**

- **Email-client and gateway compatibility.** Whether every target email client and link-rewriting security gateway preserves the fragment must be **verified in Phase 2**, using the development mail sink and real clients.
- **Fallback if a client drops the fragment:** a query string plus mandatory redaction at every proxy layer, plus `Referrer-Policy: no-referrer`. Adopting the fallback would require amending this section.

#### 2.9.1 Phase 2 verification criteria (revision 2.6)

§2.9 stays **Proposed**. It may be accepted **only** after the real delivery path has been tested against the criteria below and the results have been recorded in a verification report linked from this section. That means a real email provider account (from the `OQ-08` evaluation), real mailboxes and real gateways. The development mail sink alone is **not** sufficient.

*Landing pages (project owner, 2026-12-24, [DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1, C2 and C6):* in Phase 2 the landing routes below are minimal test-only HTML fixtures or a dedicated test harness, because the production authentication pages are built in Phase 4. The report states that fixtures were used. Fixture results do not prove the production pages, so Phase 4 repeats the landing-page checks on them. This changes no pass criterion and does not accept §2.9.

*Invitation links (project owner, 2026-12-24, [DEVELOPMENT_ROADMAP](../DEVELOPMENT_ROADMAP.md) §1.1, C7):* invitation tokens are **not exempt** from any criterion below, including exactly-once consumption. Only the phase in which consumption is verified is split. Phase 2 verifies that the fragment of an invitation link is preserved, and that an invitation token is consumed exactly once at the service level. Phase 3 verifies that an actual invitation link is consumed exactly once through the GraphQL invitation-acceptance mutation, which does not exist in Phase 2; its landing page may be a test-only fixture or a dedicated harness (C9). Phase 4 builds the production invitation-acceptance page and repeats the landing-page checks on it. Every other check below applies to invitation links in Phase 2. Until the Phase 3 check passes, the criteria are not fully met for invitation links and §2.9 stays **Proposed**.

Every test uses a **canary token**: a valid-format token that is unique per test run and is searched for afterwards.

| Area | Test matrix | Pass criteria |
|---|---|---|
| **Common email clients** | Web: Gmail, Outlook.com. Desktop: new Outlook for Windows, classic Outlook for Windows, Apple Mail (macOS), Thunderbird. Mobile: Gmail and Outlook apps (Android, iOS), Apple Mail (iOS). Each opened in its default browser and, where applicable, in the client's in-app browser. | In **every** combination, clicking the link lands on the landing route with the fragment intact, and the token is consumed successfully exactly once. Copy-and-paste of the link also works. |
| **Link-rewriting security gateways** | At minimum: Microsoft Defender for Office 365 Safe Links, Proofpoint URL Defense, Mimecast URL Protect, plus any gateway named by the first target customers. A gateway that cannot be tested is listed as **unverified**. | The fragment survives the rewrite and the gateway's redirect. Gateway pre-scanning (`GET` without the fragment) does **not** consume the token. Any unverified gateway is recorded as a known limitation before acceptance. |
| **Fragment preservation** | Each client × gateway path, including redirects through the provider's own domains if link tracking could not be fully disabled | The token reaches `location.hash` byte-for-byte. Any path that loses it fails the criterion. |
| **Removal from browser history** | Chrome, Edge, Firefox, Safari (desktop and mobile) | After landing: the address bar and `history.state` show no fragment; Back does not restore it; **the browser's stored history is inspected** (history database or history UI) for the canary. If a browser keeps the original URL in its history, that is recorded as a residual exposure (mitigated by single use and short lifetime) and **must be documented before acceptance**. |
| **No third-party script exposure** | Network capture on every landing route | Zero requests to non-Nexus origins. CSP violation reports: zero. The response headers include `Referrer-Policy: no-referrer` and `Cache-Control: no-store`. |
| **No leakage into analytics, logs or error reporting** | After all runs, search for the canary and the `nx1.` prefix in: reverse-proxy and API access logs, application logs, worker logs, error-reporting payloads (including breadcrumbs, captured URLs and request bodies), analytics (if any exist by then), and browser console output. The provider's stored message body is expected to contain the link and is assessed separately ([ADR-005](ADR-005-RLS-AND-DATABASE-SESSIONS.md) §2.8.7). | **Zero occurrences** outside the provider's message store. Any error-reporting SDK must be configured to scrub URL fragments and `/auth/*` request bodies, and a forced client-side error on the landing route proves it. |

**Outcomes:**

- **All criteria met:** §2.9 can be proposed for acceptance.
- **Any client or gateway loses the fragment:** evaluate the §2.9 fallback (query string with redaction at every proxy layer, plus `no-referrer`) by amendment.
- **Browser history retention:** documented; it does not by itself block acceptance.

### 2.10 Session and sign-in rules (project owner, 2026-12-25)

These rules amend §2.2, §2.3 and §2.5. They do not change the acceptance scope in §6.

| Topic | Rule |
|---|---|
| Timeouts | Idle 24 hours, absolute 14 days. The idle limit moves forward with activity but never past the absolute limit. Activity is saved at most once a minute |
| Concurrent sessions | No limit. "Log out everywhere" ends all of them |
| Password change | `POST /auth/change-password`. Requires the current password, ends all other sessions and renews the current one: a new session row and token replace the old row, which is revoked. All in one transaction |
| Failed sign-ins per account | Within 15 minutes: increasing delays after 5 failures; after 10, sign-in is refused for 15 minutes. There is no permanent lockout. Unknown addresses are counted and answered in the same way |
| Failed sign-ins per IP address | At most 50 within 15 minutes |
| Resend limits | Counted in Redis together with the sign-in limits. A loss of the Redis data resets the counts |
| Redis unavailable | Sign-in, registration and password reset are refused. Existing sessions keep working, because they are stored in PostgreSQL |
| Disabling users | No feature or mechanism in Phase 2. The stored status is enforced on every request |

### 2.11 Security review for `OQ-26` — **signed off by the project owner, 2026-12-25**

This is a design review. Nothing has been implemented or tested.

| Threat | Protection | Remaining risk |
|---|---|---|
| Stolen session cookie | `HttpOnly`, `Secure`, `__Host-`; only a hash is stored; server-side revocation | A thief can use the session until 24 hours without activity, or for up to 14 days if active. Nothing binds a session to a device |
| Unattended shared computer | Idle limit; "log out everywhere" | Up to 24 hours. The 8-hour alternative was not chosen |
| Cross-site request forgery | `Lax` sends no cookie on cross-site `POST`; changes need `POST`, a JSON content type and the `X-Nexus-Client` header, and `Origin` is checked (§2.6) | Depends on no `GET` request ever changing state |
| Session fixation | A new token on sign-in and on password change | None known |
| Password guessing | Limits per account and IP address; 12-character minimum; breached-password check | A distributed attacker still gets up to about 960 guesses a day per account. MFA is Deferred |
| Deliberate lockout of a user | Refusal is temporary; existing sessions continue | Anyone who knows an address can keep blocking new sign-ins for it, by repeating 10 failures every 15 minutes |
| Account discovery | The same responses and counting for unknown addresses | Timing must be tested |
| Shared office IP address | The limit counts failures only | Many failures in one office can block sign-in for everyone there |
| Redis outage | Fails closed | Nobody can sign in, register or reset a password until Redis returns |
| Many or forgotten sessions | "Log out everywhere"; the absolute limit | No cap on the number of sessions |

**Conclusion:** the rules in §2.10 are acceptable for the MVP with the remaining risks above.

**Sign-off (project owner, 2026-12-25).** The review is signed off for the MVP and `OQ-26` is closed. The project owner accepts these remaining risks explicitly:

- a stolen session may stay usable for up to 24 hours without activity, or up to 14 days if actively used;
- **denial of sign-in for a chosen account:** repeated targeted failures can trigger the temporary refusal again and again. The sign-off accepts this risk; it does **not** eliminate it;
- distributed attempts can continue across many IP addresses;
- operations that depend on authentication fail closed while Redis is unavailable.

MFA remains a later improvement. The sign-off does not authorize Phase 2 and does not mean that anything is implemented or tested.

## 3. Alternatives Considered

| Alternative | Why not proposed now |
|---|---|
| External identity provider for everyone (hosted or self-run, e.g. Keycloak) | Adds a service or vendor before it is needed. The design above leaves room to add one later. |
| JWT access tokens in the browser | Cannot be revoked before expiry without server-side state. In `localStorage` they are exposed to XSS. |
| Sessions in Redis only | Eviction risk and no per-user listing (see §1) |
| Login as a GraphQL mutation | Cookie handling and identity-provider redirects fit REST better |
| API on its own subdomain or domain with CORS | More configuration, cookies exposed to third-party-cookie restrictions, and a larger CSRF surface |

## 4. Consequences

**Advantages.** Immediate revocation; a device list and "log out everywhere"; no eviction risk; no CORS; a clear and safe SSO path.

**Disadvantages.** One indexed PostgreSQL read per authenticated request (and a throttled write). An email provider must still be approved (the password hashing library was approved on 2026-12-19, `OQ-23`). Password setting depends on an external service (HIBP) and fails closed when it is unavailable. The production edge must support path-based routing.

## 5. Unresolved Risks and Open Items

| Item | Status |
|---|---|
| Password hashing library (`OQ-23`) | **Answered** (project owner, 2026-12-19): `argon2-cffi`. Argon2id parameter values remain to be tuned against the production hardware (`OQ-09`). |
| Breached-password checking method (`OQ-23`) | **Answered** (project owner, 2026-12-19): HIBP Pwned Passwords API, k-anonymity, fail closed (§2.1). |
| Session idle and absolute timeout values (`OQ-26`) | **Decided** (project owner, 2026-12-25): 24 hours and 14 days (§2.10). Security review signed off, 2026-12-25 (§2.11). |
| `SameSite=Lax` vs. `Strict` (`OQ-26`) | **Decided** (project owner, 2026-12-25): `Lax`. Security review signed off, 2026-12-25 (§2.11). |
| Email provider (`OQ-08`) | **Open**. Blocks production sign-up, not Phase 2 development. |
| Email-link token transport (`OQ-31`) | **Proposed: URL fragment** (§2.9). Not accepted before real delivery-path testing against §2.9.1. |
| SSO (OIDC/SAML), SCIM, MFA | **Deferred**. Gate: first customer requirement, or before the public beta (whichever comes first). Needs its own ADR. |
| Session lookup cost at scale | Measured in Phase 7. A Redis cache is **Deferred** until there is evidence. |

## 6. Acceptance Scope

*Approved by the project owner on 2026-12-17 for exactly the scope below. Within that scope, this approval supersedes the "Proposed" labels in §2 and §2.4. It does not pass gate G2.*

1. **Accepted:** the decisions in §2.1–§2.8, except the items in point 3. These are the "established decisions" that gate G2 requires.
2. **Excluded:** §2.9, including §2.9.1. It stays **Proposed** and needs its own acceptance.
3. **Open exceptions:** every item marked **Open** in §2.1–§2.8 or §5. Acceptance selects no option for any of them. In particular:
   - `OQ-23`: the password hashing library and the breached-password checking method. Both must be resolved before overall G2 acceptance, and settled before the Phase 2 implementation that depends on them. Accepting this ADR does not resolve `OQ-23`. The check itself is required. *`OQ-23` was answered separately by the project owner on 2026-12-19 (§2.1, §5).*
   - `OQ-26`: the session timeout values and the `SameSite` level, with a security review, before Phase 2 session implementation. *Closed separately by the project owner on 2026-12-25 (§2.10, §2.11).*
4. **Deferred:** SSO, SAML, SCIM and MFA. Accepting §2.7 and §2.8 accepts only the data-model hooks and the constraints on the future design.
