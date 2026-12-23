# Security policy

## Supported configuration
- Set `APP_ENV=production` and a unique, high-entropy `SECRET_KEY`.
- Serve the app over HTTPS and set `COOKIE_SECURE=1`.
- Keep Python and pinned/deployed dependencies patched; review CI's `pip-audit` results.
- Store SQLite on a persistent private volume; restrict filesystem permissions and backups.
- Never commit `.env`, production databases, credentials, or user exports.

## Reporting a vulnerability
Do not publish exploit details in a public issue. Contact the project maintainer privately and include reproduction steps, impact, and affected version. Do not include real user data.

## Scope and limitations
This is a portfolio application, not a formally audited security product. Login throttling is per email address and uses the application database; deploy behind a reverse proxy with request-size limits and monitoring. For a multi-instance/high-traffic deployment, replace SQLite with PostgreSQL and use a shared rate-limit service. Have an independent security review before handling sensitive production data.
