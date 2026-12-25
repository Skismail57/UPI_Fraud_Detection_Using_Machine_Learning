# Security Policy

## Supported versions

The latest commit on the `master` branch is the only supported version.

## Reporting a vulnerability

Please **do not** open a public issue for security problems. Report privately to the
maintainer (**S K Ismail**) with:

- a description of the issue and its impact,
- the steps (or a minimal script) to reproduce it,
- any relevant logs, screenshots or proof-of-concept.

You will get an acknowledgement as soon as possible, and a fix or mitigation once the
report is validated.

## Scope and data

This project runs on **synthetic data only**. It never collects, stores or logs a real
UPI PIN, OTP, card number or bank credential, and every identifier is fictional
(`user123@demo`) under a fictional bank and app name.

## Security model (implemented in the backend)

Security is enforced **server-side** — hiding a UI button is never treated as protection,
because the API can always be called directly.

- **Owner-gated configuration.** Every write to rules, the threat feed and team/RBAC
  requires the owner's `ADMIN_KEY` via the `X-Admin-Key` header (`require_admin` in
  `backend/app/security.py`). When no `ADMIN_KEY` is configured, such writes are refused.
- **Role-based access control.** `PermissionMiddleware` maps `/api/rules`,
  `/api/threats` and `/api/team` to permissions. With `AUTH_ENABLED=false` **and**
  `DEMO_READONLY=true`, all mapped writes return **HTTP 403** so an anonymous visitor can
  never reconfigure the platform, while scoring and investigation flows keep working.
- **Authentication.** PBKDF2 password hashing (120k iterations, per-user salt) and
  HMAC-signed bearer tokens with expiry.
- **Rate limiting.** A per-IP token bucket returns **HTTP 429** when limits are exceeded
  (health checks are exempt).
- **Identifier masking.** UPI ids / account identifiers are masked on display surfaces
  (`user123@upi` → `u***3@upi`).
- **Tamper-evident audit log.** Each audit row commits to the previous row's SHA-256
  digest, so editing or deleting any row breaks verification of every later row
  (`backend/app/services/audit.py`).

## Deployment hardening checklist

Before exposing any deployment publicly, set these environment variables on the host
(the settings are documented in the [README](README.md#configuration)):

- `ADMIN_KEY` — a long random secret; **never** commit it and **never** ship it in
  frontend code.
- `JWT_SECRET` — replace the insecure development default before enabling `AUTH_ENABLED`.
- `AUTH_ENABLED=true` with `DEMO_READONLY=true` for a read-only public demo.
- `RATE_LIMIT_PER_MIN` — tune to your expected traffic.
- Keep `.env` files out of version control (already covered by `.gitignore`).

## License

This project is released under the [MIT License](LICENSE).
