# Authentication and authorization

The session design and its migration constraints are recorded in [ADR-0013](../architecture/decisions/0013-opaque-revocable-server-side-sessions.md), now Accepted.

- Browser and API sessions use cryptographically random 256-bit opaque tokens. Only their SHA-256 hashes are persisted in `auth_sessions`; raw tokens are never logged or persisted server-side.
- Browser sessions use an HttpOnly cookie. `auth_cookie_secure` must be enabled behind HTTPS in production.
- `AUTH_SESSION_TTL_SECONDS` controls both database expiration and cookie `Max-Age`; its default is 604800 seconds (seven days). Expired, unknown and revoked tokens receive a generic 401 response.
- Logout revokes the presented server-side session before deleting the cookie. A copied cookie or Bearer token fails after revocation; other independent sessions remain valid.
- `POST /api/auth/change-password` verifies the current password, then updates the hash and revokes every session for the user in one transaction. The current cookie is deleted and all copied sessions fail; subsequent login requires the new password. A revocation failure rolls back the password update.
- Bearer tokens remain accepted for API clients, while browser clients should use the HttpOnly session cookie. Legacy JWTs are no longer accepted.
- Every authentication loads the current user and plan from PostgreSQL. Authorization data is not copied into session tokens.
- CORS origins are explicit and credentialed requests are supported only from configured origins. The existing origin check protects cookie-authenticated mutations when secure cookies are enabled.
- Every `/api/books/...` request requires an authenticated user.
- A book is owned by the `owner_id` stored in `BookState`; users receive `404` for books they do not own to avoid resource enumeration.

## Password policy and storage

- Following [NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b.html) for this single-factor authentication, new and changed passwords contain 15 to 128 Unicode code points after NFC normalization. The entire secret is verified without truncation. Spaces and Unicode are accepted; mandatory character mixtures and periodic rotation are not imposed.
- Registration and password change apply the same centralized policy. `book_loop/infrastructure/compromised_passwords.py` provides deterministic NFC + `casefold` screening against a reviewed baseline of common/compromised values and rejects single-character repetition. It makes no external call and is not an exhaustive breach corpus; expanding the baseline requires a reviewed update. Existing passwords are not rejected at login solely because they later appear on the baseline.
- Passwords are hashed with Argon2id using explicit parameters: time cost `t=3`, memory `m=65536` KiB (64 MiB), parallelism `p=4`, 32-byte hash and 16-byte unique salt. These exceed the [OWASP minimum](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) of 19 MiB, `t=2`, `p=1`.
- Existing encoded Argon2 hashes remain verifiable. After a successful login, the hash is rewritten only when its algorithm/parameters differ or when a legacy raw non-NFC Unicode hash is detected. Verification tries the submitted bytes and canonical NFC/NFD forms so either Unicode representation can migrate a legacy hash; new hashes always use NFC. Current hashes are not rewritten, failed logins change nothing, and no global password reset is required.

For production, configure at least:

```env
AUTH_SESSION_TTL_SECONDS=604800
AUTH_SECRET_KEY=<long-random-secret>
AUTH_COOKIE_SECURE=true
CORS_ALLOWED_ORIGINS=["https://app.example.com"]
```

`AUTH_SECRET_KEY` is not used to sign or verify current opaque sessions. It remains required by the current settings and deployment solely for an emergency rollback to a pre-ADR-0013 JWT build; rotating it does not revoke an opaque session. Do not commit production secrets.
