# ADR-009: Rich-Text Format and Rendering

| | |
|---|---|
| **Status** | **Deferred.** The direction (structured rich text) is Agreed (review); the format, schema and editor library are not decided. |
| **Date** | 2026-12-12 |
| **Related** | FR-PM-03, FR-PM-08, [DATABASE_DESIGN](../DATABASE_DESIGN.md) §5.4, §5.6 and §9, [SECURITY](../SECURITY.md) §4.2, [ADR-002](ADR-002-FRONTEND-QUALITY-TOOLING.md) §2.1 |

## 1. Why this is deferred

Rich text is used for task descriptions (FR-PM-03) and comments (FR-PM-08). Both are Phase 5 features, and the feature scope (`OQ-01`) is not agreed. The editor library is a new dependency, and choosing it now would be premature.

## 2. Decision gate

This ADR must be completed and accepted **before Phase 5 starts** (before `tasks.description` or `comments.body` exist in any migration). It requires:

1. The agreed MVP scope (`OQ-01`): which formatting features are needed (headings, lists, links, code, mentions, embedded images).
2. An editor library choice (new dependency).
3. The document schema: allowed node and mark types, and maximum size and nesting depth.
4. A plain-text derivation for full-text search (FR-PM-13), notifications and email.
5. Link handling: allowed URL schemes (`https`, `mailto` only is Proposed) and `rel="noopener noreferrer"` on rendered links.

## 3. Already agreed direction (Agreed, review 2026-12-12)

**Rich text is stored as a structured document (JSON), not as HTML.**

- The server **validates** each document against the allowed schema on write and rejects anything that does not match. It does not attempt to "clean" HTML.
- The frontend **renders the document through Vue components**, node by node. There is **no `v-html` path** for user content (enforced by lint, [ADR-002](ADR-002-FRONTEND-QUALITY-TOOLING.md) §2.1).
- A plain-text copy is derived on the server for search, notifications and email.

## 4. Why structured content instead of sanitized HTML

| | Sanitized HTML | Structured JSON |
|---|---|---|
| XSS defense | Depends on the sanitizer being correct and up to date for every browser parsing quirk | Nothing is ever parsed as HTML; unknown node types are rejected |
| Server validation | Allow-list sanitization (a library is required) | Schema validation (Pydantic can do this; no new library needed on the server) |
| Rendering | `v-html` after sanitization | Components |
| Portability | High | Tied to the editor's schema; a migration is needed if the editor changes |

If the Phase 5 analysis shows that structured content is not feasible, the fallback is server-side allow-list sanitization with a sanitizer library (needs approval) **and** a reviewed sanitizing component on the client. That would require this ADR to record the reason.

## 5. Risks recorded now

| Risk | Note |
|---|---|
| Editor lock-in | The stored schema should be documented independently of the editor, so it can be migrated |
| Large or deeply nested documents used for denial of service | Size and depth limits in the schema (gate item 3) |
| Malicious links (`javascript:` URLs) | Scheme allow-list (gate item 5) |
