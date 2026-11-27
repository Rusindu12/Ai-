# Security — NOVA AI

## RS2011 Admin Bootstrap
`backend/app/api/auth_routes.py` implements `RS2011` as a **one-time server-side environment bootstrap credential**:
- Stored only in the server-side env secret `ADMIN_BOOTSTRAP_CODE="RS2011"` (gitignored `backend/.env`). **Never hardcoded in the APK or frontend.**
- Requires a strong admin password + mandatory TOTP MFA before the admin account is active.
- Credentials are securely hashed (Bcrypt + Fernet encryption for sensitive fields).
- Bootstrap auto-disables after initial setup; subsequent bootstrap attempts are rejected.
- Failed attempts are rate-limited.
- All admin actions are recorded in audit/security logs.
- Server-side RBAC guards all sensitive endpoints (users, finance, models, payments, system).

## Authentication
- JWT access tokens with bcrypt-hashed passwords.
- TOTP MFA (enforce on admin, optional/enforced per policy).
- Role-based access control (`user` vs `admin`) enforced in `deps.py` on every protected route.

## Payments (PCI guardrails)
- **Never store** complete card numbers, CVV, PINs, or raw card credentials.
- Raw-card logging is blocked by a PCI guardrail in `security.py`.
- Only permitted masked details (card brand, last 4, expiry where permitted, provider reference, transaction ID, status) are stored/viewable.
- Payment secrets and AI API credentials are backend-only — never in the APK or frontend.
- **Never trust frontend payment success.** All payments require verified server-side webhooks (`/api/webhooks/{provider}`); sandbox mode is default (`PAYMENT_SANDBOX_MODE=true`).

## Data
- File upload validation (15 MB cap, MIME checks).
- Input validation on all API endpoints.
- Rate-limiting on auth and bootstrap endpoints.
- Audit logs, security logs, and system settings in the admin area.
- Database backups recommended (see maintenance).

## Deployment
- Terminate TLS/HTTPS at the ingress/load balancer in production.
- Keep `backend/.env` and signing keystores out of Git (gitignored).
- Rotate `JWT_SECRET_KEY`, `ENCRYPTION_MASTER_KEY`, and `ADMIN_BOOTSTRAP_CODE` periodically.
