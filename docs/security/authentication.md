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

For production, configure at least:

```env
AUTH_SESSION_TTL_SECONDS=604800
AUTH_SECRET_KEY=<long-random-secret>
AUTH_COOKIE_SECURE=true
CORS_ALLOWED_ORIGINS=["https://app.example.com"]
```

`AUTH_SECRET_KEY` is not used to sign or verify current opaque sessions. It remains required by the current settings and deployment solely for an emergency rollback to a pre-ADR-0013 JWT build; rotating it does not revoke an opaque session. Do not commit production secrets.
