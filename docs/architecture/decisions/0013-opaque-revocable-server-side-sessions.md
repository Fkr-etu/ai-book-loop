# ADR-0013: Opaque Revocable Server-Side Sessions

- Status: Proposed
- Date: 2027-01-01

## Context

Authentication currently uses an HS256 JWT containing only `sub` and `exp`. The same value is accepted in the `session_token` HttpOnly cookie and as a Bearer token. `AuthenticateUser` loads the current user after decoding the token, so plan changes are already read from PostgreSQL rather than from JWT claims.

The logout route only deletes the browser cookie. It does not revoke the presented token, and a copied cookie or Bearer token remains usable until expiration. There is no password-change flow, `iss`/`aud` validation, key identifier or key-rotation procedure. Rotating the single signing key would invalidate every session but would not provide selective revocation.

T1 requires logout, password change and privilege changes to have explicit session semantics, and requires a copied session to fail after revocation without changing the existing cookie/Bearer product boundary.

## Design spike

| Option | Revocation | Operational cost | Fit |
|---|---|---|---|
| Current stateless JWT | Only expiration or global signing-key rotation | Low request latency; no session persistence | Rejected: logout and password change cannot revoke a copied token |
| Revocable JWT with `jti` | PostgreSQL revocation/allowlist checked on every request | JWT validation plus `iss`/`aud`/`exp`, `kid` rotation and persisted revocation state | Viable, but retains key management while still requiring a database lookup |
| Opaque server-side session | PostgreSQL session state checked on every request | Random-token generation, hashed-token persistence and cleanup | Preferred: smallest revocation model for the existing single API and PostgreSQL architecture |

A revocable JWT becomes preferable only if multiple services must verify portable tokens offline or external API clients require JWT standard claims. Either need would justify a new ADR rather than silently adding claims to the current token.

## Proposed decision

Use opaque, revocable server-side sessions for both browser cookies and Bearer clients.

1. Generate a new cryptographically random 256-bit token at every registration and login. Never accept a client-selected session identifier.
2. Return the raw token only to the client. Persist only its SHA-256 hash; high token entropy makes an unkeyed hash sufficient and avoids reintroducing a pepper-key rotation problem.
3. On every authentication, hash the presented token and require a matching session with `revoked_at IS NULL` and `expires_at > now()`. Unknown, malformed, expired and revoked tokens receive the same generic 401 response.
4. Load the current user through the existing `AuthRepository` on every request. Do not copy email, plan, roles or permissions into the token or session record.
5. Extend the existing token port and authentication use cases rather than creating a second frontend or authentication stack. The infrastructure adapter uses the shared bounded PostgreSQL pool from ADR-0011.
6. Preserve the `session_token` cookie attributes, existing CSRF middleware and Bearer support. The database expiration and cookie `Max-Age` derive from one configurable session TTL, initially seven days to preserve current behavior.

### Minimal persistence

Add an `auth_sessions` table through a new additive Alembic revision:

- `id`: stable internal session identifier, primary key;
- `token_hash`: unique SHA-256 digest, never the raw token;
- `user_id`: foreign key to `users(id)` with `ON DELETE CASCADE`;
- `created_at` and `expires_at`: UTC timestamps;
- `revoked_at`: nullable UTC timestamp.

Index `token_hash` uniquely for authentication and `user_id` for revoke-all operations. Add an expiration index for bounded cleanup. Authentication does not update `last_seen_at` on every request; cleanup and retention are operational tasks, not per-request writes.

### Revocation and replay contract

| Event | Required behavior |
|---|---|
| Logout | Revoke the presented session before deleting the cookie. Logout is idempotent. Other devices keep their independent sessions. |
| Password change | Update the password hash and revoke every session for that user in one transaction. All devices must authenticate again. |
| Privilege change | Read current authorization data from the user record on every request. If a future privilege cannot be recomputed from that record, revoke all affected sessions in the same transaction. |
| Token expiration | Reject the token even if the browser still presents its cookie. |
| Stolen-token replay | A copy presented after logout or password-change revocation commits must fail for both cookie and Bearer authentication. |

While a token is active, its legitimate holder and a thief present the same bearer credential and cannot be distinguished reliably. Secure cookies, limited TTL, secret redaction and explicit revocation reduce this residual risk; the first implementation does not claim replay detection. A request already authorized when revocation commits may finish, but every subsequent authentication must fail.

### Claims, expiration and key rotation

- `iss` and `aud` are not applicable to an opaque credential verified only by this API. Introducing portable or cross-service tokens requires a new ADR with explicit issuer and audience validation.
- `exp` is represented by the persisted `expires_at` timestamp and enforced by PostgreSQL-backed authentication.
- No session-signing key exists, so JWT `kid` rotation is not applicable. `AUTH_SECRET_KEY` ceases to be the session trust root after migration; rotating it must not be documented as an opaque-session revocation mechanism.
- Revoking one session, all sessions for one user, or deleting a user takes effect through PostgreSQL without a global key rotation.

## Migration and rollback

1. Add the table and indexes with Alembic before deploying the application change.
2. Cut over to opaque-only issuance and authentication. Existing JWTs cannot be converted into opaque sessions, so users authenticate once again. Do not dual-accept legacy JWTs during the transition: that would preserve the copied-token replay gap.
3. Verify cookie and Bearer journeys, revocation tests and expired-session cleanup before removing the JWT adapter and its session-specific configuration.
4. Prefer roll-forward for incidents. An emergency return to the stateless JWT build must rotate `AUTH_SECRET_KEY`, invalidate all legacy tokens and force reauthentication; it temporarily restores the old revocation limitation and must be time-bounded. Drop `auth_sessions` only after no opaque-session build is running.

## Consequences

### Positive

- Logout and password change revoke copied credentials instead of only clearing browser state.
- Current user and plan data remain backend-authoritative on every request.
- A database read does not disclose reusable raw session tokens.
- Cookie and Bearer clients share one revocable session contract.

### Negative / trade-offs

- Every authentication requires an indexed PostgreSQL lookup, adding latency and database load.
- Expired/revoked rows require retention and cleanup operations.
- The cutover forces one reauthentication and needs a carefully controlled rollback.
- Active-token theft is not detectable merely because the same opaque token is replayed.

## Acceptance criteria for moving to Accepted

- Review approves the opaque-session choice, one-time reauthentication and rollback constraints.
- The implementation plan retains the existing application ports, user lookup, cookie/Bearer boundary and ADR-0011 pool ownership.
- Focused tests are planned for random token issuance, hash-only persistence, expiration, malformed tokens, logout replay with a copied token, password-change revoke-all, privilege refresh and idempotent revocation.
- Migration tests cover upgrade/downgrade and the explicit legacy-JWT cutover.

No session implementation may start while this ADR is Proposed.

References: [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), [ADR-0011](./0011-postgresql-connection-ownership.md), [T1 Technical Roadmap](../../development/technical-roadmap.md).
