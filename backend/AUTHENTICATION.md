# Authentication configuration

The API now requires a team bearer token for every `/api/*` endpoint except
`GET /api/health` and `POST /api/auth/login`.

Before starting the backend, configure these environment variables:

- `AUTH_SECRET`: a cryptographically random secret of at least 32 characters.
  Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- `BOOTSTRAP_ADMIN_EMAIL`: the initial owner's email address.
- `BOOTSTRAP_ADMIN_PASSWORD`: a unique password of at least 14 characters.
  The first admin is created once; changing these variables does not reset an
  existing admin password.
- `AUTH_DB_PATH` (optional): SQLite database path. Defaults to
  `backend/data/auth.sqlite3`.

Keep these values out of Git and never commit a populated `.env` file. Use HTTPS
in production. The current bearer token is held in browser sessionStorage and
expires after eight hours. Disabling a user immediately invalidates their
subsequent API requests.

Admins can create individual accounts with `POST /api/users` using
`{ "email": "...", "name": "...", "password": "14+ characters", "role": "marketer" }`.
Only admins can list or create accounts and activate/deactivate them.
