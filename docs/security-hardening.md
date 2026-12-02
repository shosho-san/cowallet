# Security hardening

Before deployment, back up SQLite consistently (stop the container or use SQLite backup API), verify the Docker proxy peer and configure TRUSTED_PROXIES explicitly. For Cortex the observed gateway is 172.18.0.1; verify it and ensure DSM appends or replaces X-Forwarded-For with the actual client IP. Uvicorn proxy parsing is disabled so only the application parses the header. Check rate limiting from separate clients. Use a dedicated non-admin PUID/PGID and verify data ownership before restart. Keep HSTS in DSM. Set ALLOW_REGISTRATION=0 after accounts are created. New JWTs last seven days; existing tokens retain their original expiry. CSP is report-only until browser/PWA/bank flows are tested. Set CSP_ENFORCE=1 only after validation.

Remaining: per-account throttling, refresh token rotation and per-device revocation, migration away from localStorage, MFA audit events, cross-group authorization tests, image scanning and secret scanning. No Fail2ban.
