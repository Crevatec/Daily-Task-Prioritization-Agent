# Deployment and release checklist

## Before deploying
- [ ] Run `python -m unittest discover -s tests -v`.
- [ ] Run `python -m py_compile agent.py app.py wsgi.py`.
- [ ] Review `pip-audit -r requirements.txt` findings.
- [ ] Set `APP_ENV=production`, a unique `SECRET_KEY`, `COOKIE_SECURE=1`, and persistent `DATABASE_PATH`.
- [ ] Configure HTTPS, firewall, request limits, persistent storage and automated backups.
- [ ] Verify registration, login lockout, logout, CSRF, per-user task access, recurring tasks, reports and exports.
- [ ] Verify `/health` from the deployment monitor.
- [ ] Test a database restore from a backup.

## Release
- [ ] Capture real screenshots and a short demo from the deployed build.
- [ ] Update the changelog and README with the actual release date and public URL.
- [ ] Tag a version (for example `v1.0.0`) after CI passes.
- [ ] Publish GitHub release notes and attach the source archive if desired.
- [ ] Do not claim deployment until the live URL has been checked.
