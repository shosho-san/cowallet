# Security hardening

Before deployment, back up SQLite consistently (stop the container or use SQLite backup API), verify the Docker proxy peer and configure TRUSTED_PROXIES explicitly. For Cortex the observed gateway is 172.18.0.1; verify it and ensure DSM appends or replaces X-Forwarded-For with the actual client IP. Uvicorn proxy parsing is disabled so only the application parses the header. Check rate limiting from separate clients. Use a dedicated non-admin PUID/PGID and verify data ownership before restart. Keep HSTS in DSM. Enrollment closes automatically after two accounts. ALLOW_REGISTRATION=0 closes it early. New JWTs last seven days; existing tokens retain their original expiry. CSP is report-only until browser/PWA/bank flows are tested. Set CSP_ENFORCE=1 only after validation.

Before upgrading Cortex, back up SQLite and check that the service account can read and write the mounted data directory, database, journal, WAL and SHM files. The entrypoint runs the server with the configured numeric IDs (default 1000:1000) and reports permission failures. It leaves host ownership management to the NAS administrator. Verify the running server IDs with `docker compose exec cowallet sh -c 'grep -E "^(Uid|Gid):" /proc/1/status'`.

Security checks compare Bookworm and Trixie on the PR using a single Trivy vulnerability database download. Each trivy artifact shows its distribution and HIGH/CRITICAL counts in its name, and contains the manifest digest, a JSON report, and a CycloneDX SBOM. The publish workflow promotes the scanned Trixie digest after all required jobs succeed. Any CRITICAL vulnerability or secret finding, or a HIGH vulnerability with a nonempty Trivy FixedVersion, fails the release check. Other HIGH findings remain visible in the report. The weekly read-only rescan resolves the published latest image to its digest and applies the same policy with updated vulnerability data. Its report is available in the Rescan published Docker image workflow.

Remaining work includes refresh token rotation, per-device revocation, migration away from localStorage, and cross-group authorization tests.

## Trixie image findings on 2 December 2026

The [scan on PR #2](https://github.com/shosho-san/cowallet/actions/runs/46966255245) recorded 53 HIGH package findings, 13 distinct CVEs and no CRITICAL finding. Every HIGH entry came from Debian and had an empty fixed version. Ten CVEs had status `affected` and three had status `fix_deferred`. Multiple binary packages built from one source account for the repeated IDs.

| Debian source | HIGH entries | CVEs | Evidence and treatment |
| --- | ---: | --- | --- |
| util-linux | 36 | CVE-2026-76642, CVE-2026-78408, CVE-2026-78409, CVE-2026-78410 | Nine binary packages per CVE. The recorded image included mount and nsenter. Exclude both commands from the runtime. Trivy still scans the installed shared libraries. |
| openssl | 6 | CVE-2026-107494, CVE-2026-124709 | Both advisories concern QUIC. The deployed DSM proxy forwards HTTP to Uvicorn. Outbound TLS still uses cryptographic libraries. Track Debian updates. |
| ncurses | 4 | CVE-2025-69720 | The reported fault is in infocmp. Exclude that executable. Keep the terminfo and ncurses libraries required by other programs. |
| sqlite3 | 3 | CVE-2026-119373, CVE-2026-119374, CVE-2026-119379 | The first two affect FTS5, the third the session changeset API. No use of these features was found in the backend source. SQLite itself is in active use. Prioritize a patched supported runtime. |
| systemd | 2 | CVE-2026-16742 | libsystemd0 and libudev1 were present. The package file inventory contained no systemd-homed executable. |
| acl | 1 | CVE-2026-54369 | libacl1 is installed. Assess indirect uses of the affected file ACL operations until a patched package is available. |
| perl | 1 | CVE-2026-9538 | perl-base was present. The affected Archive::Tar module was absent from the Debian file inventory. |

The [10 December release scan](https://github.com/shosho-san/cowallet/actions/runs/48596049871) recorded 47 HIGH findings across 11 CVEs and zero CRITICAL findings. The three OpenSSL packages included the Debian update 3.5.10-1~deb13u1. The runtime smoke test checks the three excluded executables and the absence of systemd-homed and Archive/Tar.pm under /usr and /opt.

For libacl1, the entrypoint drops privileges with gosu before testing access to /data and starting Uvicorn. Its privileged steps read numeric IDs and validate configuration. The script calls no ACL management utilities. This source review covers the default startup path; indirect library use and NAS-specific overrides remain unverified.
