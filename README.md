# logsbee-admin

This FastAPI service handles same-origin administrator requests under `/api/admin/v1`. It has no tables, local authentication store, general HTTP relay, file browser, job runner or deployment controls. A single process serves one environment. The browser cannot select a different upstream.

## Starting locally

Use a private Python 3.12 environment for Admin. Install the pins in `requirements.txt` for the server or `requirements-dev.txt` for verification and the certificate utility. Start from the Admin directory. Settings read the local UTF-8 `.env` at lifespan startup. Process variables take precedence. Restart after changing settings, trust files or the client pin. Keep the checkout and ignored build directory private to the service identity. Never print, share or commit the profile, keys or codes.

For a fresh local setup run `python tools/setup_dev.py` once. The utility creates a new ignored `build/local-mtls` directory and refuses an existing one. It issues a local CA, seven-day client and server identities, a leaf fingerprint and an independent rate-limit source key. Use `--port 8443` or match the high port of the synthetic User listener. For an isolated User instance configure its dev origin as `https://admin.example.test`, trust `ca.pem`, present `server.pem` with `server.key`, require verified client TLS and pin the BFF leaf from `peer.sha256`. Pass the verified peer chain through the ASGI TLS extension. The Admin process needs only the profile's client identity and CA. Keep the server key on the synthetic User side. Expired profiles require fresh identities and pin rotation.

For a new checkout without an existing `.env`, copy `build/local-mtls/profile.env` to `.env` once. With an existing file, use a fresh PowerShell process and apply only the generated profile to that process. This keeps existing credentials on disk intact. Install the pinned development viewer once using the second command below. It retrieves the fixed Swagger UI archive, verifies its integrity and saves only the assets and license under ignored `build/swagger`. The running API loads assets locally.

```powershell
Get-Content -LiteralPath 'build/local-mtls/profile.env' | ForEach-Object {
    $name, $value = $_.Split('=', 2)
    [Environment]::SetEnvironmentVariable($name, $value, 'Process')
}
python tools/swagger_assets.py
uvicorn app.main:app --reload --port 8010
```

Open `http://127.0.0.1:8010/docs` for the read-only viewer. The dev-only schema is available at `/openapi.json` and `/api/admin/v1/openapi.json`. Local HTTP permits only direct loopback GET requests for enabled documentation and the two health probes. Check `/api/admin/v1/health/live` for process availability and `/api/admin/v1/health/ready` for a live mTLS User exchange. A 503 on readiness indicates the isolated User listener, contract or trust relationship needs attention. The generated profile does not launch User. To exercise startup with a self-contained test User, run `python -B tools/verify.py tests/dev_startup.py -s` on Windows with this repository's virtual environment, the compatible User test dependencies, viewer assets and a free port 8010.

## Service operation

Use `uvicorn app.main:create_app --factory --no-proxy-headers --no-access-log` behind reviewed ingress with correctly verified TLS or supply Uvicorn's server key and certificate. Protected requests always require the configured HTTPS origin. Keep access logging disabled for authenticated traffic. Never trust client-supplied forwarding or peer-certificate headers. There is no configurable proxy allowlist in the BFF. Bind privately and preserve the canonical Host and secure scheme from a trusted transport. Keep staging and production on separate workloads. Uvicorn reads listener options from its CLI or process environment. Hints in the application dotenv file validate the development Host policy and alone do not configure Uvicorn.

Load startup values through the service manager or terminal. The sample is a reference and contains no credentials. Missing trust inputs, production schema exposure, invalid origin, public or link-local workload IPs, and inconsistent deadlines stop startup. The workload transport uses an isolated CA bundle and client chain, TLS 1.2 or newer, no redirects, no ambient proxies and no retries. The target requires an RFC 1918 address with a matching IP SAN. Dev also allows the exact address 127.0.0.1 with a matching SAN and mutual TLS. Registry endpoint keys are logical values. They never select an HTTP destination. Rotate the client key by replacing its private reference and restarting with the approved owner pin. An in-process TLS handshake verifies the client at User before the cert chain enters its ASGI scope.

## Configuration

|Variable|Required or default|Purpose and security effect|
|---|---|---|
|ADMIN_ENVIRONMENT|required, dev / staging / prod|Binds all scopes to one instance. Use distinct origins, keys and CAs in each environment.|
|ADMIN_ORIGIN|required, canonical https://hostname|Exact browser host, TLS origin and CORS allowlist. No trailing slash, path, wildcard or port.|
|ADMIN_USER_IP|required, private IPv4|One fixed User authority with the matching server certificate.|
|ADMIN_USER_PORT|8443, 1–65535|Fixed private mTLS port.|
|ADMIN_CLIENT_CERT|required, file|Environment-specific BFF client chain. User pins the verified leaf.|
|ADMIN_CLIENT_KEY|required, file|Separate protected PEM file readable only by the service identity.|
|ADMIN_USER_CA|required, file|Private trust anchors for User.|
|ADMIN_SOURCE_KEY|required, secret of at least 32 bytes|Use an independently generated high-entropy value. Binds the verified source to User's limiter without forwarding a raw address.|
|ADMIN_CONNECT_MS|300, 10–300|Connection and pool wait limit in milliseconds.|
|ADMIN_READ_MS|1500, 10–1500|Upstream read deadline in milliseconds.|
|ADMIN_BUDGET_MS|2000, 50–2000|Total request deadline, including authentication and aggregation. Must cover the other timeouts.|
|ADMIN_CONNECTIONS|16, 4–128|Maximum pooled async upstream connections per process.|
|ADMIN_REQUEST_BYTES|32768, 512–32768|Hard browser payload limit. JSON only for mutations.|
|ADMIN_RESPONSE_BYTES|524288, 1024–1048576|Hard upstream payload limit per component. No compressed or unbounded pass-through.|
|ADMIN_RATE_PER_MINUTE|120, 5–600|Worker-local source and login/API counters. Owner lockouts remain authoritative. Apply aggregate controls at trusted ingress for multiple workers.|
|ADMIN_SWAGGER|false, boolean|Dev only. Enables the local viewer and both schema paths. Startup rejects this in staging and prod.|
|LOG_LEVEL|INFO / WARNING / ERROR|Operational threshold. Configure the process logger to write JSON to stdout.|
|LOG_FORMAT|json|Structured events only.|
|ENABLE_REQUEST_LOGGING|true, boolean|Routine request records. Failures still log when disabled.|
|SLOW_REQUEST_THRESHOLD_MS|500, 1–60000|Elevates slow requests to warning.|
|UVICORN_HOST|127.0.0.1, listener address|Dev launch hint only. Set bind options explicitly through the Uvicorn CLI or service manager. Keep ingress private.|
|UVICORN_PORT|8010, integer 1–65535|Additional allowed loopback Host port for dev tools. Pass the port to Uvicorn explicitly.|

## Browser protocol

1. Send the selected environment in `X-LogsBee-Environment`. Keep the session on the same HTTPS origin. Initialize `GET /auth/csrf` before logging in. Echo the CSRF value on every write in `X-CSRF-Token`, including refresh and logout. Preserve the rotated value from the response header in memory. Send `Origin` and JSON, including `{}` for empty actions. Credential-bearing browser cookies use Secure, HttpOnly, host-only, SameSite Strict cookies with path `/`. No ambient product cookies or bearer authorization cross the boundary.
2. Start with `/auth/login` for active staff, or use the invitation and enrollment contracts for owner-verified workforce members. Complete both email OTP and authenticator verification. Recovery starts after email verification, revokes existing authority and requires a new enrollment and login. The provisioning URI and recovery codes are single-display material. Keep credentials, enrollment material, codes, request payloads and permission decisions out of browser persistence, logs and shared caches.
3. User owns ten-minute access, 30-minute inactivity, eight-hour absolute lifetime, refresh rotation, replay revocation and factor locks. Serialize refresh across browser tabs. Use logout to revoke the family. A validated logout clears local credentials even if the owner times out. Revocation in that case is uncertain. A switch rotates same-scope credentials. For a different environment, clear the old scope and authenticate at its dedicated origin.
4. Each protected operation uses live owner authority. A permission-key route checks current administrator status, permitted environment, role service scope and effective permission keys via `/me` before its call. User independently checks the session, actor, object, constraints and live policy. Confirmation, reviewer eligibility, privilege limits, freshness and session revocation are owner decisions. Super Admin uses the same privacy boundary. The caller header `X-LogsBee-Service: user` is required for approvals and status.
5. For protected changes, submit `/auth/step-up` with the exact operation, target, revision and User intent digest. The digest is SHA-256 of the normalized DTO serialized as compact sorted ASCII JSON with absent optional properties omitted. Verify email and TOTP through `/auth/step-up/verify`. Send the identical write, meaningful reason, explicit confirmation and one stable `Idempotency-Key`. Approval proofs expire after five minutes, proposals after 24 hours. Each decision and confirmation requires its own proof. A 202 pending/approved response reserves work. Only an executed owner result establishes completion. Use `Location`, `X-Operation-ID` and the operation lookup for reconciliation. After a lost response, submit the same intent with the original key to reconcile. The adapter never replays a write automatically.
6. Paginate with the returned opaque cursor and identical filters. Default 20, maximum 100. No unbounded scans or offset conversion. Audit timestamps require offsets and the ordered interval is bounded to 90 days. Dashboard reads run in parallel after one authority call. One page per projection yields exact counts only for a complete page. Null means unavailable. Client-side lists and registry entries never define access or adapter routing.

## Ownership and operations

The production entry point only contacts User's fixed private routes. Team and customer data, sessions, MFA, permissions, approvals, registry, audit, invitations and policy enforcement remain there. The typed health grant is private to future approved workload adapters. Its owner enforces session, authority and registry revision, service audience, sender, expiry and one-use consumption. Live workload integrations require their own authenticated receivers. Admin does not issue or validate workload grants on behalf of receivers. Customer self-registration and employee invitations stay product-owned. Bulk secrets, direct password changes, document links, customer case information, raw messages, system settings writes and impersonation have no public routes.

Process health is available at `/health/live`. The `/health/ready` check uses an isolated User CSRF initialization without browser credentials, discards all returned cookies and fails closed on transport or contract errors. Use authenticated `/readiness` for the more restrictive User management guard. The dashboard reports only permitted components. Status is limited to approved health and registry projections. Structured logs use route templates and UUID correlation instead of raw URLs, bodies, credentials or exception text. For a future systemd deployment, isolate workload keys, protect logs and restrict listener/network access. Keep staging and production independent.

## Verification

Use a throwaway Python 3.12 environment in this checkout with the development pins and the compatible local User testing dependencies. User is a read-only sibling fixture. Use `python -B tools/verify.py` for the coverage run, `python -B tools/verify.py tests/workload.py -s` for the in-process synthetic load, or `python -B tools/verify.py tests/loopback.py -s` for local HTTPS with real TLS verification. Each run uses a fresh scratch directory under ignored build. The loopback suite owns its HTTPS sockets, synthetic transport identities and fixtures. On the verified Windows host, `python -B tools/verify.py --postgres-loopback` runs the standard workload on a disposable PostgreSQL 17 cluster. Use `--postgres-actors` for 25 independent MFA sessions. Both commands require local PostgreSQL binaries, native child-process access and an ignored build directory. Never point the process at a service database. Use `ruff check app tests tools`, `ruff format --check app tests tools`, `mypy app`, `bandit -r app` and `pip-audit --disable-pip --no-deps -r requirements.txt` for quality checks.

See the [browser and owner contract matrix](docs/API.md) for every route, timeout response and result model. The full acceptance evidence, mapping, known limitations and reviewer decisions are in [ADMIN_MILESTONE_3.md](ADMIN_MILESTONE_3.md).
