# Security hardening

Before deployment, back up SQLite consistently (stop the container or use SQLite backup API), verify the Docker proxy peer and configure TRUSTED_PROXIES explicitly. For Cortex the observed gateway is 172.18.0.1; verify it and ensure DSM appends or replaces X-Forwarded-For with the actual client IP. Uvicorn proxy parsing is disabled so only the application parses the header. Check rate limiting from separate clients. Use a dedicated non-admin PUID/PGID and verify data ownership before restart. Keep HSTS in DSM. Enrollment closes automatically after two accounts. ALLOW_REGISTRATION=0 closes it early. New JWTs last seven days; existing tokens retain their original expiry. CSP is report-only until browser/PWA/bank flows are tested. Set CSP_ENFORCE=1 only after validation.

Before upgrading Cortex, back up SQLite and check that the service account can read and write the mounted data directory, database, journal, WAL and SHM files. The entrypoint runs the server with the configured numeric IDs (default 1000:1000) and reports permission failures. It leaves host ownership management to the NAS administrator. Verify the running server IDs with `docker compose exec cowallet sh -c 'grep -E "^(Uid|Gid):" /proc/1/status'`.

Security checks compare Bookworm and Trixie on the PR using a single Trivy vulnerability database download. The image-security-reports artifact contains each scanned manifest digest, a JSON report, and a CycloneDX SBOM. The publish workflow promotes the scanned Bookworm digest after all required jobs succeed. HIGH and CRITICAL findings on the release image block publication.

Remaining work includes refresh token rotation, per-device revocation, migration away from localStorage, and cross-group authorization tests.
