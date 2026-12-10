# Runbook: authentication

Users are stored in SQLite at `AUTH_DB_PATH` (default `data/mbaretrade.db`, gitignored). Back it up by copying the file while the server is stopped.

```bash
cd backend
python -m app.auth.cli create-user --email you@example.com --name "Your Name"   # prompts for the password
python -m app.auth.cli reset-password --email you@example.com                   # also revokes all of that user's sessions
```

- **Sign-up:** set `AUTH_ALLOW_SIGNUP=0` to disable self-service sign-up. Accounts are then created only with the CLI.
- **Lockout:** 5 failed sign-ins within 15 minutes lock the account for 15 minutes. Wait for it to expire; a password reset does not unlock it early.
- **Audit log:** logger `mbaretrade.audit`, one JSON object per line with event, user_id or HMAC email id, client IP and request id. It never contains passwords, tokens or full emails.
- **Behind a reverse proxy:** client IP throttling uses the direct peer address. If a proxy is added, every client shares one per-IP limit, so trusted-proxy handling must be added first.
- **Settings:** every variable is listed in `.env.example`.
