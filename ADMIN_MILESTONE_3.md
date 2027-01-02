# logsbee-admin — Milestone 3 implementation and verification

**Decision requested: hold unconditional acceptance.** The FastAPI backend is ready for code and contract review. The PostgreSQL list and reliability gates failed. The independent 25-identity run had nine gateway timeouts in 50 measured reads. The authenticated policy checks, 300 ms connection/pool limit, 1.5 s upstream read limit and 2 s total budget remain enforced. All performance conclusions below refer to synthetic local workloads.

|Reviewer question|Result|Evidence|
|---|---|---|
|Can the authenticated API be reviewed locally?|PASS|42 consolidated checks plus reload, viewer and isolated real User readiness on 8010. The existing private file still needs valid TLS references.|
|Do the 10,000-record customer list measurements meet the 500 ms goal?|PASS|360 successful requests across 12 first-page cases. Slowest observed p95 was 373.27 ms.|
|Can this build sustain team reads at the approved client load?|FAIL|Four of five 25-client rows used a shared login. The independent MFA clients also had HTTP 504 responses. See [all runs](#performance-evidence).|
|Is release approval warranted?|BLOCKED|Performance, key custody, external integrity, production delivery and deployment evidence are outstanding.|

## Scope and handover

The authorized branch is `feature/admin-backend`. Admin HEAD, local main and the local origin/main reference resolved to `e3d4a7eaa985d93bfc98c4bd31c1b02c3c556918` before resuming. The checkout had a modified README and 35 untracked implementation, tooling, configuration and test files. The existing local environment and ignored assets were present. The sibling User checkout was on `feature/admin-integration` at `18323ac611579bb1163e8c53ca0e061b1f68250b` with 38 changed or untracked paths. Admin uses the working owner contracts. It has no database configuration, data migrations, persistence, SQLAlchemy runtime, product administration UI or deployment control.

I reconciled the implementation with the v1.1 master, implementation prompt, Milestone 3 authorization and resumes, the installed User router and the User handover reports. The following numbers are historical records. The owner suite and owner migration matrix are outside this rerun.

- Milestone 1 still records PostgreSQL p95 340 ms and authenticated HTTP p95 398 ms against 200 ms. **DEFERRED** by scope. No User optimization or schema change was made here.
- Milestone 2 records 231 passed and one SQLite skip of the PostgreSQL benchmark, with PostgreSQL exercised separately. Its report covers revision 0007, SQLite, PostgreSQL and MySQL integrity and populated downgrade refusal, critical branches 98.02%, business lines 98.96% and owner lines 97.38%. Team projection p95 at size 20 was 9.29 ms. The maximum reported management p95 was audit size 100 at 17.19 ms. The measured pages used two projection SELECTs. Those timings exclude the live browser path. The owner router's 77 operations over 68 paths were independently checked at the Admin boundary.
- The public registration regression uses the actual User registration and verification services, challenge delivery capture, ordinary product login, employee invitation and employee acceptance in the original organization. It asserts account and email activation on a separate synthetic database. No administrator approval or administrator-created invitation is required. This establishes the tested product contract. A deployed DocsBee browser journey and actual delivery are outside this evidence.

## Phase 1 task decisions

|Task and dependencies|Result|Implementation and verification|
|---|---|---|
|A01 · G03, G05|PASS|Stateless factory, inert ASGI import, validated lifespan, per-process async transport, closed response envelopes and sanitized error mapping. Config, failure and reload tests.|
|A02 · A01, U03, U06|PASS|Same-origin authentication, mandatory factors, live policy, rotation and revocation, environment checks, sender-bound workload integration. User-backed sessions and negative tests, no cached authority.|
|A03 · A02, U04–U08|PASS|Fixed User operations for team, accounts, organizations, roles and permissions, invitations, sessions and audit. Typed browser and upstream boundaries with selective integration journeys.|
|A04 · A02, U07, D02, E01|PASS|Registry, candidate decisions, capabilities, User readiness, permission-filtered concurrent dashboard, bounded partial degradation. Live non-User receivers are separate dependencies.|
|A04 · D02 and E01 live health|DEFERRED|No authorized DocsBee or Email receiver in this milestone. Disabled, absent and unintegrated services provide no positive health claim.|
|A05 · A03, A04|PASS|Validated opaque cursors, bounded pages, contract export, route-level and upstream timings, scope isolation, privacy, correlation and benchmark harnesses. Measured latency has its own failing gate below.|
|A09 · U11, A02|PASS|User-bound approval list, details, independent decision, confirmation, reconciliation and invalidated reviewer regression. Future service domains depend on their approved owner contracts.|

The IDs refer to implementation tasks. The data owners retain the policy, token, audit and transaction boundaries. Deployment and the UI await their respective approvals.

## Browser and service contracts

The complete method, suffix, owner policy, request DTO, response DTO, status, application code, decision and idempotency matrix is part of this report in [docs/API.md](docs/API.md). The browser prefix is `/api/admin/v1`. The 74 explicit User operations use the same suffix and method under `/internal/admin/v1`. The three BFF responsibilities are dashboard, liveness and dependency readiness. The catalog intentionally excludes internal bootstrap, grant issuance and consumption, audit ingestion and arbitrary path selection. Swagger tooling is separate from the 77 business and probe operations.

|Surface|Operations|Boundary and execution evidence|
|---|---:|---|
|Authentication, identity and environments|17|14 auth operations, current actor and two environment operations. User issues, rotates and revokes. Browser flow, factor recovery and cross-scope checks exercised.|
|Team and accounts|27|15 team and 12 account operations. Invitations, session inventory, safe status changes, profile allowlists and account redaction. No password setting, email takeover, grant retrieval or impersonation.|
|Organizations, role catalog and permissions|8|Two read-only organization operations, five role operations and one permission catalog. User validates effective grants, revisions, protected holders and last eligible administrator.|
|Approvals and operation status|6|Five review operations plus operation lookup. User binds intent, target, reason, actor, environment and fresh step-up to the operation.|
|Registry, readiness and capabilities|14|12 service operations, protected readiness and capabilities. Discovery decisions affect the registry only. A registered endpoint reference cannot select the network peer.|
|Central audit|2|Scoped event list and single event. Owner cursors, time bounds, correlation, field projection and actor permissions.|
|Dashboard and probes|3|One live identity call and up to six independent bounded projections for the dashboard. Process liveness is local. Readiness discards any cookies from an anonymous User CSRF initialization over mTLS.|

The response type is selected by operation and result. The catalog and contract tests compare owner permissions, method/path, input shapes, result models, idempotency, application codes and messages. Approval variants use the operation-specific envelope. Live synthetic tests exercise representative requests in each family. Mapping parity does not establish successful execution of every possible state transition. A pending or approved intent, including HTTP 202, is distinct from owner execution. Reconciliation uses the operation identifier and original idempotency key. Lost writes receive no blind retries.

## Trust, validation and privacy evidence

- **PASS — browser isolation.** Secure, host-only, Strict cookies, HttpOnly credentials, explicit CSRF challenge/echo, constrained credential translation, exact origin and Host, fixed environment and service, refresh rotation and replay rejection. User owns the 10-minute access, 30-minute idle and eight-hour absolute limits. Tests exercise recovery, re-enrollment, OTP, authenticator, expired credentials, scope switch, logout, replay and live revocation. A failed logout dependency cannot confirm server-side revocation. Browser credentials are cleared after a validated logout request.
- **PASS — authorization and approvals.** For scoped reads, the current identity and effective permissions are checked before the intended owner call. User independently checks the live session and actor at the resource. Tests cover customer isolation, negative scopes, read-only projections, privacy, revocation and a two-person role change from pending through review to execution. Invalidating the reviewer's authority prevents execution. Super Admin retains the document privacy boundary. Recovery and enrollment responses contain only their designated one-time artifacts.
- **PASS — workload trust.** Single fixed HTTPS authority, leaf pin at User, environment-specific CA and client key, no ambient proxies, redirects or automatic replay. The TLS harness obtains the actual verified peer from the socket. The workload-only health grant uses the installed issuer and one-use verifier. The adapter checks expiry and intent, with a maximum 30-second grant plus five seconds of tolerance. Tests cover replay and scope failures. Health grants stay private. External receivers and production key custody require independent verification.
- **PASS — safety controls.** Unknown fields, unsupported sort/filter combinations, invalid UUIDs, cursor changes, environment mismatches, duplicate/forwarded headers, invented credentials and oversized content fail validation. Pydantic validates projected owner data and fixed messages before returning it. The tests exercise invalid TLS, malformed and overlarge responses, unavailable dependencies, cross-origin requests, exhausted limits, partial dashboards, hostile registry data and uncertain write results. The fixed request deadline bounds calls. There is no retry or circuit state that serves stale authorization.
- **PASS — dashboard and privacy.** A maximum of one scoped page per component, five recent authorized events, nullable totals for incomplete pages, explicit partial status and a closed service catalog. Dependency faults are isolated while authorization failures propagate. Customer credentials, document routes and metadata, case and template data, raw recipient payloads and generic tunneling are absent from the browser catalog. User remains responsible for external integrity. Unavailable checks deny dependent changes.
- **PASS — observability.** Structured UTC JSON includes a canonical correlation ID, environment, endpoint template, operation duration, status and dependency attribution. Exception events keep a type and sanitized frame names and line numbers. Browser and upstream logs exclude query values, bodies, cookies and raw exception text. Captured-log regression tests cover credential and response redaction. Operational logs are separate from owner audit. Process-local throttling requires aggregate limits at trusted ingress.

## Verification and local operation

**PASS — development profile, factory isolation and startup.** [README](README.md) includes the complete 22-variable inventory with defaults, bounds and trust implications. The ignored local dotenv and the example both exist. A names-only configuration check found all sample names in the existing file. Its client certificate, client key and User CA references did not resolve. Its pool override differs from the tested default. The file was preserved. The missing files would block that particular unattended startup until a valid profile or private trust paths are supplied.

Use an isolated Python 3.12 environment and follow the README's dev commands. Generate seven-day, synthetic-only mTLS identities with `python tools/setup_dev.py`. The utility refuses an existing `build/local-mtls` folder. The User test listener needs the matching server IP SAN, client trust chain, verified ASGI peer and client pin. Keep the generated `profile.env` private and use process overrides if a dotenv already exists. Use `python tools/swagger_assets.py` for the integrity-pinned local UI, then `uvicorn app.main:app --reload --port 8010`. Production requires managed identity files, production ingress and an approved configuration. Stdout, watchdog and ingress access logs need a separate sensitive-data review.

The Windows integration test launched that exact reload command in a private scratch working directory with an automatically loaded temporary dotenv and the checkout import path. The User router used temporary SQLite, an isolated identity and a real mutually authenticated HTTPS listener with a verified client leaf. **Six tests passed in 21.49 s** including the five development cases. Reload, liveness and readiness at `/api/admin/v1/health/live` and `/api/admin/v1/health/ready`, `/docs`, initialization script, pinned JavaScript, CSS, `/openapi.json` and `/api/admin/v1/openapi.json` returned HTTP 200. Readiness returned no cookies. Cleartext CSRF, current actor, team and dashboard requests, hostile Host and hostile Origin returned 403. The tests cover unavailable owner, unsupported profiles, closed staging/production docs, query injection, missing assets, disconnect after headers and a non-loopback client. The reload job exited and the port was released. No user-owned instance or actual outbound delivery was used.

### Consolidated checks

Commands ran from the Admin root. Verification used the existing read-only local Python and approved tool library plus compatible User test imports. The harness strips service settings, disables dotenv and bytecode, uses independent random test inputs, internal delivery and loopback-only Python connections. PKI and DB setup use synthetic profiles. Native PostgreSQL 17 control commands required reviewed Windows process execution. Each benchmark directory, cluster, random high port, SCRAM password, server PID, empty schema and data-directory marker belong to that run. Only the verified cluster can be stopped by the harness. Admin itself has no SQL client path.

|Criterion|Decision|Evidence|
|---|---|---|
|Consolidated Admin, privacy, reliability, security, public registration and live User tests|PASS|`python -B tools/verify.py` ran 42 tests with zero failures and zero skips in 211.20 s. The explicit network and performance entry points below have separate outcomes.|
|Critical branch destinations ≥95%|PASS|318/318 across the complete application except the generated documentation builder, which itself covered 72/72. This includes configuration, local listener, security, request/error handling, DTOs, access policy, delegation, owner transport and dashboard. All-source branches 390/390.|
|Business logic statements ≥90%|PASS|274/274 in the User adapter, dashboard and internal delegation service. Including browser security and dispatch also gives full coverage.|
|Overall application statements ≥80%|PASS|1,355/1,355 across all 12 app files with coverage.py source app and branch collection enabled. No excluded statements, no branch overrides. Coverage describes executed code paths. Some error injection uses controlled transports.|
|API and OpenAPI|PASS|OpenAPI 3.1.0 validated by the FastAPI OpenAPI model. 68 paths, 77 unique operations, 98 component schemas, 1,314 local references resolved, 2,388 response examples enumerated. `tests/test_contract.py` validates public business routes against the local owner router and parses typed success examples. Diagnostic artifact under ignored `build/admin.openapi.json`.|
|Code quality|PASS|`ruff check app tests tools`, `ruff format --check app tests tools` (30 files) and `mypy app --strict` (12 sources) returned zero.|
|Static security|PASS|`bandit -qr app -f json` reported zero findings, zero skipped checks and zero suppression comments over 3,070 code lines. The User TOTP primitive finding belongs to its inherited release review.|
|Runtime dependency scan|PASS|`pip-audit --disable-pip --no-deps -r requirements.txt` checked 19 explicit runtime and transitive pins with zero skipped and zero known vulnerabilities. Pin hashing remains a packaging improvement. This result covers the Python runtime pins only. The development viewer has independent archive-integrity verification.|
|Targeted source secret inspection|PASS|Checked the entire proposed file inventory for embedded keys, credentials in connection strings, cloud IDs, access tokens and long literal secret assignments, without emitting matched content. The Git ignore checks cover the existing dotenv, generated profile and viewer.|
|Dedicated secret scanner|BLOCKED|No gitleaks, detect-secrets or trufflehog executable available locally. The targeted search has narrower scope.|
|Installed User mTLS readiness and secure browser ingress|PASS|Real temporary TLS endpoints with a verified test peer. Test transports also exercise TLS refusal, bad data and private boundary errors. The live production listener remains unverified.|
|Unattended startup using existing machine file|BLOCKED|Three TLS files are unavailable. The isolated working profile and the existing override have different trust inputs.|
|External User migration matrix|DEFERRED|The handover includes migration integrity. Admin has no schema. The workload creates synthetic owner tables only and provides no new migration evidence.|

For repeatable verification, start in Admin with a separate test environment and the compatible sibling User test packages. The Windows reload check requires the local virtual environment's Uvicorn executable. The harness excludes other repositories from source coverage. It never installs a production trust exception.

```text
python -B tools/verify.py
python -B tools/verify.py tests/test_development.py tests/dev_startup.py -s
python -B tools/verify.py tests/workload.py -s
python -B tools/verify.py tests/loopback.py -s
python -B tools/verify.py --postgres-loopback
python -B tools/verify.py --postgres-actors
```

The default suite covers catalog parity, policy, validation and integration. The last two commands deliberately retain a zero-error assertion. A timeout makes the command fail after metrics are written. During verification, a missing fixture registration, expiring setup access and issuance throttling interrupted actor setup. The harness now registers the management fixture and advances its synthetic clock between batches, signing both independent operators in again through the normal login ceremony. All benchmarked sessions authenticate anew before warm-up. The owner enforced its real policy throughout the test. Earlier timeout or setup failures carry no passing weight.

## Performance evidence

**FAIL — PostgreSQL team list and zero errors.** Treat each workload separately. The comparison includes failures, including the slowest run. The approved gates continue to apply without a latency waiver.

|Gate|Result|Measured scope|
|---|---|---|
|Simple authenticated read ≤200 ms|PASS|Local PostgreSQL HTTPS identity p95 ranged from 27.85 to 41.03 ms. This narrow path and local machine do not retire the inherited owner latency gate.|
|Healthy dashboard ≤1,000 ms|PASS|165.56–335.68 ms in the four PostgreSQL repetitions, all HTTP 200. Seven upstream requests in this scope. A missing complete total is still marked unavailable.|
|10,000 synthetic customer records, list p95 ≤500 ms|PASS|All 360 measured first-page reads succeeded. Twelve p95s ranged from 99.88 to 373.27 ms across page sizes 10, 20 and 100. This is a single active organization with 10,000 product users and no customer content. It does not establish 10,000 organizations, cursor-tail performance or a 100,000-event product usage store.|
|Team list ≤500 ms, one worker|PASS|Four successful series at 50.30–65.02 ms p95.|
|Team list ≤500 ms, four clients|FAIL|210.93, 540.68, 207.27 and 203.14 ms p95. All 160 responses succeeded. One repeat missed the gate.|
|Team list ≤500 ms, 25 clients|FAIL|Shared-session p95 2,153.71, 1,644.63, 1,670.97 and 1,625.53 ms. Respectively 12, one, six and eight HTTP 504s out of 50 each. Independent user p95 1,605.54 ms with nine 504s.|
|Zero request failures|FAIL|Every ordinary PostgreSQL stress run failed the original assertion. An instrumented pool sample without errors was insufficient for acceptance.|
|At most four owner list queries excluding shared authorization|PASS|Every successful traced first team page recorded five identity SELECTs and three team SELECTs. Completed ordinary first-page reads used eight combined, stable across page sizes. The five-statement preflight is shared only within its single request. No BFF database exists. Statement instrumentation counts SELECTs. It does not treat transaction commands, reads that never started or dashboard fan-out as list projection queries.|
|100,000 usage rows|DEFERRED|No usage adapter or usage storage is authorized for this milestone. The customer page benchmark measures User records.|
|Host resource observation|PASS|Windows process CPU, resident memory and pool checkout evidence below. The probe includes test harness, BFF and User in one interpreter.|
|Representative production throughput and memory sizing|BLOCKED|No approved deployment host, ingress, traffic distribution or separate live workload peers.|

### Identical authenticated workload

For the opt-in profiling variant, launch the PostgreSQL command with `M3_PROFILE_TEAM=1`, `M3_TEAM_POOL` set to 12, 16 or 32 and `M3_RUN_LABEL=sample` in a clean process. The tests-only timer wraps the local User app in memory and records aggregate timings under the ignored build tree. The original task-and-stream implementation is preserved as a measurement in this report. The current source exercises the ASGI boundary. Remove profiling overrides before repeating ordinary runs. The ordinary single-session report is replaced by each new run. The rows below retain the individual repeats.

Windows, Python 3.12, PostgreSQL 17 on a marker-verified temporary loopback cluster, synthetic management enabled, Uvicorn listener per side with one event loop each and a synchronous threaded HTTPS load generator in the same interpreter. The verified transport is client to BFF over TLS and BFF to User over mutual TLS. The DB driver uses SCRAM and loopback TCP in the disposable cluster. Browser paths are under the public prefix. There is no remote network latency, service mesh, proxy, gateway or multi-process production topology here. The test sets the local request quota to 600/minute to isolate the service workload. Rate enforcement is tested separately.

Runs A, B and C are complete comparable sweeps at the default pool of 16. Run D uses 25 enrolled workforce identities with 25 different authenticated clients and the same page shape instead of sharing a session. The two operators use synthetic bootstrap. The other 23 pass actual independent invitation approval, acceptance, email verification and authenticator enrollment before browser sign-in. Run E repeats the standard sweep with process sampling. Four sequential warm-up requests per case for A/B/C/E. D warms each of 25 identities once. One synthetic session is shared by all clients in the ordinary sweep. Successful setup precedes timing. All four-client samples use 40 requests and all 25-client samples use 50. Reads use the same first-page filters, no intervening revocation, keep-alive and the same budgets. Sample p99 for small sets is often the maximum. Arithmetic means of p95s would hide variation.

Nearest-rank p50 / p95 / p99 are milliseconds. E2E starts at the client before the BFF request and ends after the response body. Upstream measures the union of completed async User transport intervals through response headers. Residual is computed per request and includes client, browser-side TLS, scheduling, validation, response streaming and serialization. It cannot be attributed exclusively to BFF CPU. A timeout may have no completed upstream intervals. E2E includes errors and client scheduling, so the recorded p95 can exceed the server deadline. SELECTs are measured means. DB peak is the cumulative pool checkout high-water mark within a sweep. Component percentiles need not sum.

|Run|Path|Clients|n|E2E|Upstream|Residual|Completed calls|SELECTs|DB peak|req/s|Errors|504|
|---|---|---:|---:|---|---|---|---|---:|---:|---:|---:|---:|
|A|/me|1|40|19.43 / 27.85 / 29.89|14.77 / 22.03 / 25.16|4.19 / 6.26 / 7.24|1|5|1|49.23|0.0%|0|
|A|/team?page_size=20|1|40|36.98 / 50.30 / 54.91|31.28 / 41.92 / 46.69|5.95 / 8.21 / 9.31|2|8|1|25.55|0.0%|0|
|A|/dashboard|1|30|141.75 / 165.56 / 226.57|130.86 / 155.53 / 218.62|10.60 / 17.42 / 19.74|7|24|6|6.92|0.0%|0|
|A|/team?page_size=20|4|40|158.16 / 210.93 / 222.05|136.30 / 181.50 / 190.74|20.12 / 43.62 / 48.74|2|8|6|24.27|0.0%|0|
|A|/accounts?page_size=10|1|30|71.18 / 373.27 / 382.57|63.23 / 342.18 / 346.91|7.95 / 40.39 / 51.22|2|8|6|8.98|0.0%|0|
|A|/accounts?page_size=20|1|30|100.91 / 119.41 / 121.93|88.93 / 106.96 / 110.01|10.98 / 15.16 / 17.97|2|8|6|9.72|0.0%|0|
|A|/accounts?page_size=100|1|30|132.79 / 274.94 / 326.45|116.08 / 243.27 / 289.74|17.00 / 36.71 / 38.19|2|8|6|6.18|0.0%|0|
|A|/team?page_size=20|25|50|1254.40 / 2153.71 / 2957.71|842.60 / 1672.64 / 1755.52|375.66 / 1613.18 / 1858.74|0,1,2|6.18|10|14.87|24.0%|12|
|B|/me|1|40|26.08 / 41.03 / 69.16|19.87 / 35.31 / 63.73|5.57 / 8.33 / 13.34|1|5|1|34.75|0.0%|0|
|B|/team?page_size=20|1|40|51.54 / 65.02 / 69.82|43.98 / 56.92 / 62.51|7.85 / 9.17 / 10.52|2|8|1|18.87|0.0%|0|
|B|/dashboard|1|30|174.10 / 335.68 / 513.93|162.56 / 311.34 / 451.22|13.81 / 30.51 / 62.71|7|24|6|4.82|0.0%|0|
|B|/team?page_size=20|4|40|355.52 / 540.68 / 597.75|276.23 / 487.37 / 526.63|64.94 / 116.94 / 122.82|2|8|6|10.34|0.0%|0|
|B|/accounts?page_size=10|1|30|81.65 / 115.31 / 116.16|73.13 / 102.69 / 102.86|8.60 / 13.47 / 13.66|2|8|6|11.68|0.0%|0|
|B|/accounts?page_size=20|1|30|91.77 / 119.74 / 164.30|82.46 / 105.26 / 148.88|8.67 / 15.42 / 30.81|2|8|6|10.95|0.0%|0|
|B|/accounts?page_size=100|1|30|89.77 / 113.11 / 153.70|77.25 / 102.21 / 137.51|10.85 / 17.04 / 18.22|2|8|6|10.85|0.0%|0|
|B|/team?page_size=20|25|50|987.70 / 1644.63 / 1665.55|776.43 / 1257.39 / 1317.80|157.39 / 580.50 / 691.07|1,2|7.94|12|21.32|2.0%|1|
|C|/me|1|40|29.06 / 34.04 / 37.57|22.68 / 26.94 / 30.15|6.06 / 7.57 / 8.31|1|5|1|33.58|0.0%|0|
|C|/team?page_size=20|1|40|47.07 / 51.35 / 57.41|39.68 / 44.21 / 50.62|7.03 / 8.58 / 8.87|2|8|1|21.02|0.0%|0|
|C|/dashboard|1|30|153.19 / 187.69 / 281.64|141.71 / 176.55 / 268.93|11.77 / 16.03 / 17.39|7|24|6|6.23|0.0%|0|
|C|/team?page_size=20|4|40|164.17 / 207.27 / 219.57|136.72 / 175.93 / 177.46|26.41 / 42.94 / 61.72|2|8|6|23.43|0.0%|0|
|C|/accounts?page_size=10|1|30|81.99 / 105.96 / 109.13|73.15 / 96.72 / 101.60|7.45 / 12.24 / 15.53|2|8|6|11.95|0.0%|0|
|C|/accounts?page_size=20|1|30|89.06 / 118.52 / 120.23|79.65 / 107.94 / 110.93|8.75 / 13.24 / 18.95|2|8|6|11.03|0.0%|0|
|C|/accounts?page_size=100|1|30|100.08 / 138.58 / 138.82|87.94 / 123.34 / 124.10|12.75 / 19.86 / 26.53|2|8|6|9.92|0.0%|0|
|C|/team?page_size=20|25|50|1042.28 / 1670.97 / 1766.26|873.71 / 1263.50 / 1418.63|178.93 / 743.42 / 925.31|0,1,2|7.34|11|19.95|12.0%|6|
|D|/team?page_size=20|25|50|1078.61 / 1605.54 / 1640.97|561.17 / 1403.84 / 1489.50|308.81 / 753.42 / 915.72|0,1,2|6.66|12|20.92|18.0%|9|
|E|/me|1|40|27.34 / 33.39 / 36.36|20.64 / 27.14 / 28.31|5.65 / 7.62 / 8.37|1|5|1|36.4|0.0%|0|
|E|/team?page_size=20|1|40|46.95 / 58.17 / 65.34|39.24 / 50.48 / 58.68|7.47 / 9.15 / 11.87|2|8|1|20.32|0.0%|0|
|E|/dashboard|1|30|168.04 / 241.80 / 310.80|154.99 / 221.00 / 298.30|12.09 / 20.81 / 22.88|7|24|6|5.76|0.0%|0|
|E|/team?page_size=20|4|40|163.41 / 203.14 / 255.85|135.28 / 177.21 / 224.28|25.89 / 50.01 / 60.39|2|8|6|23.54|0.0%|0|
|E|/accounts?page_size=10|1|30|74.86 / 117.03 / 118.51|67.38 / 109.56 / 111.44|7.35 / 11.85 / 12.04|2|8|6|12.59|0.0%|0|
|E|/accounts?page_size=20|1|30|75.02 / 99.88 / 105.45|67.08 / 92.11 / 97.28|7.77 / 12.53 / 14.80|2|8|6|12.48|0.0%|0|
|E|/accounts?page_size=100|1|30|84.86 / 107.01 / 119.14|71.36 / 94.35 / 102.91|9.78 / 20.78 / 26.49|2|8|6|11.74|0.0%|0|
|E|/team?page_size=20|25|50|1039.15 / 1625.53 / 1762.73|866.54 / 1236.71 / 1502.64|235.23 / 808.35 / 920.90|0,1,2|7.02|12|19.74|16.0%|8|

SQLite, separate regression on smaller fixtures. Both opt-in correctness assertions passed with zero errors, 150 timed requests each, four warm-ups per case. ASGI uses an in-process test transport. HTTPS uses actual loopback sockets with service mTLS. These runs isolate transport differences on SQLite and are unsuitable as PostgreSQL substitutes.

|Transport|Path|Clients|n|p50|p95|p99|Upstream p95|Residual p95|Calls|SELECTs|Errors|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|asgi|/me|1|40|21.49|40.9|161.47|21.89|21.68|1|5|0|
|asgi|/team?page_size=20|1|40|45.7|73.69|114.11|63.65|11.81|2|8|0|
|asgi|/dashboard|1|30|209.01|265.14|275.51|251.53|15.58|7|24|0|
|asgi|/team?page_size=20|4|40|166.13|249.41|283.18|226.7|35.15|2|8|0|
|https|/me|1|40|20.11|32.01|39.54|25.36|9.27|1|5|0|
|https|/team?page_size=20|1|40|46.98|71.8|106.35|64.92|9.79|2|8|0|
|https|/dashboard|1|30|236.63|360.31|398.43|345.41|18|7|24|0|
|https|/team?page_size=20|4|40|189.39|273.64|295.33|254.2|35.45|2|8|0|

### Pool experiment and attribution

The timed team trace is a separate diagnostic with a fresh PostgreSQL fixture, the small team projection, concurrent warm-up equal to worker count, 30/48/75 measured reads respectively and one live session. The profile harness checks live owner authentication on each leg. It records detailed timing for successful reads only, with failures counted separately. It observes SQLAlchemy driver execution, owner request handling, the live authentication function and connection acquisition through the outbound HTTP header event. The wire/queue column includes the pool and TLS setup, loopback transit, response buffering and scheduling outside the owner timer. Authentication and SQL costs overlap. Subtracting percentiles cannot isolate a pure network or owner transaction duration.

|Boundary and pool|Clients|n|Errors|E2E|Identity|Team|User handler|SQL|Session|Pool/connect|Wire + queue|Residual|Peak DB|New successful sockets|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Original 32|1|30|0|65.34|28.46|28.56|50.18|19.58|20.18|0.98|8.21|11.58|1|0|
|Original 32|4|48|0|290.36|162.39|122.96|224.67|111.02|66.26|9.74|58.33|57.45|4|0|
|Original 32|25|75|20|2043.74|783.17|561.1|625.18|331.36|312.77|32.63|838.92|907.28|10|1|
|ASGI 32|1|30|0|63.33|27.7|27.32|47.53|18.69|20.22|0.78|8.13|9.72|1|0|
|ASGI 32|4|48|0|260.48|146.62|109.41|200.61|129.13|46.65|7.57|49.84|55.52|4|0|
|ASGI 32|25|75|13|1824.7|697.99|547.96|510.52|320.97|241.13|12.08|815.07|631.31|11|1|
|ASGI 12|1|30|0|58.33|26.63|26.16|44.66|17.07|18.33|0.93|7.3|9.25|1|0|
|ASGI 12|4|48|0|289.87|142.15|109.66|189.03|87.84|59.95|9.93|64.95|59.55|4|0|
|ASGI 12|25|75|5|1449.14|659.35|634.63|475.45|283.35|162.61|646.93|947.48|332.69|11|0|
|ASGI 16|1|30|0|63.8|28.44|27.19|47.65|17.66|20.21|0.52|7.59|9.29|1|0|
|ASGI 16|4|48|0|259.47|126.27|99.02|211.8|99.88|65.77|7.34|56.83|45.6|4|0|
|ASGI 16|25|75|0|1588.42|737.06|642.65|449.62|242.57|86.2|498.27|984.48|475.15|11|0|

Every duration in this diagnostic table is a p95 in ms. Earlier SQLite-only numbers and prior resume snapshots were excluded from pool selection. The single-task ASGI request boundary removed an extra task group, response stream and message copying without removing the browser deadline, response-start protections or credential cleanup. At 32 connections the four-client trace went from 290.36 to 260.48 ms and the 25-client trace went from 20 to 13 errors out of 75. At 12 connections pool acquisition p95 reached 646.93 ms with five failures. The 16-connection trace used 16 different upstream peers and recorded no new connections in successful timed calls at 25. Its 498.27 ms p95 before request headers still includes waits on both sequential legs and scheduling. Pool reuse works. The narrower pool moves contention into acquisition. Sixteen is a bounded default for review, with no claim of universal optimality.

At 16 connections, four clients had 211.8 ms User handler p95, 99.88 ms SQL, 65.77 ms session validation, 56.83 ms outside User during the upstream calls and 45.6 ms residual. At 25 those rose to 449.62, 242.57, 86.2, 984.48 and 475.15 ms respectively. The same request still makes a live identity check and an independent authorized team request. Dashboard fans out after a live check. Under pressure, the observed checkout high-water mark reaches 12 of 12. SQL, identity and owner handling consume real time. Queueing and both application schedulers contribute a larger share of the high-load tail. Session sharing alone cannot explain the distinct-user result. No inference here depends on an unverified database lock, a pure network bottleneck or an authorization cache.

Run E took half-second Python process samples during the workload. CPU shows 100 × change in process CPU seconds divided by change in elapsed seconds within the sampled window, expressed as a percentage of one logical core. RSS is sampled Windows working set in MiB. Setup, warm-up and thread teardown can overlap a sample. The observations describe shared local CPU contention and thread scheduling. Database processes are external.

|Path and workers|Samples|Window s|CPU s|% of one core|Minimum MiB|Maximum MiB|
|---|---:|---:|---:|---:|---:|---:|
|/me:1|2|0.505|0.453|89.7|145.73|145.84|
|/team?page_size=20:1|5|2.042|1.594|78.1|145.88|146.18|
|/dashboard:1|11|5.230|4.235|81.0|148.9|149.68|
|/team?page_size=20:4|4|1.519|1.532|100.9|149.62|151.14|
|/accounts?page_size=10:1|5|2.032|1.125|55.4|150.88|150.98|
|/accounts?page_size=20:1|6|2.547|1.266|49.7|150.92|151.49|
|/accounts?page_size=100:1|6|2.567|1.407|54.8|151.43|151.64|
|/team?page_size=20:25|5|2.068|1.891|91.4|162.64|169.61|

The single upstream pool, listener threads, SQL connection cap and CPU use all affect throughput. The 25-client result places the two protected upstream calls, BFF work and client waits inside the same overloaded process. A next authorized comparison should separate the load generator, Admin and User into different measured processes, capture event-loop lag, checkout wait and transaction or session-lock wait against the same fixtures, and repeat all 25-identity checks. A consolidated owner projection would need separate User review, a live authorization contract and revocation tests. User-side changes, permission caching, grant reuse, bypassing mTLS and larger deadlines are outside the changes made here. Further blind pool sweeps stopped after the controlled comparisons.

## Implementation inventory and review boundaries

The working directory contains the server in `app/`, the owner mapping in `docs/`, 14 test and workload files under `tests/`, and four operator and verification scripts under `tools/`. The root carries environment names, runtime and quality pins, test policy, startup guide and this review record. [README](README.md) is the deployment and browser protocol reference. Its variable table applies to dev, staging and production unless the row limits the scope. Explicit configuration names checked against the example:

`ADMIN_ENVIRONMENT`, `ADMIN_ORIGIN`, `ADMIN_USER_IP`, `ADMIN_USER_PORT`, `ADMIN_CLIENT_CERT`, `ADMIN_CLIENT_KEY`, `ADMIN_USER_CA`, `ADMIN_SOURCE_KEY`, `ADMIN_CONNECT_MS`, `ADMIN_READ_MS`, `ADMIN_BUDGET_MS`, `ADMIN_CONNECTIONS`, `ADMIN_REQUEST_BYTES`, `ADMIN_RESPONSE_BYTES`, `ADMIN_RATE_PER_MINUTE`, `ADMIN_SWAGGER`, `LOG_LEVEL`, `LOG_FORMAT`, `ENABLE_REQUEST_LOGGING`, `SLOW_REQUEST_THRESHOLD_MS`, `UVICORN_HOST`, `UVICORN_PORT`.

The generated setup is intentionally private. Start with an empty ignored `build/local-mtls` in a user-only directory. See [local commands](README.md#starting-locally) for the ephemeral trust profile, CA, peer fingerprint, assets and terminal overrides. A Windows reload verification uses the standard command. The listener host hints alone do not bind the server. Process values take precedence over the local dotenv.

The deployment defines the single browser origin and User peer. Sender trust comes from the verified TLS configuration, fixed client identity and owner-managed pin. Browser request headers and editable registry fields cannot choose a peer, key, workload audience or environment URL. Developer port hints are read at startup. Serving the protected browser API still requires TLS on its configured origin. Rotating the pin, reviewing trusted ingress, configuring source limits across processes, preserving request IDs and disabling raw HTTP access logging are part of environment cutover.

### Changed files

The resumed state already contained the implementation. This inventory includes carried work, formatting, development setup, timing probes, the multi-actor workload and the report. All listed files are in Admin. Only the README was previously tracked.

- `.env.example`
- `ADMIN_MILESTONE_3.md`
- `README.md`
- `app/__init__.py`
- `app/catalog.py`
- `app/common.py`
- `app/config.py`
- `app/dashboard.py`
- `app/delegation.py`
- `app/development.py`
- `app/documentation.py`
- `app/dto.py`
- `app/main.py`
- `app/security.py`
- `app/user.py`
- `docs/API.md`
- `pyproject.toml`
- `requirements-dev.txt`
- `requirements.txt`
- `tests/conftest.py`
- `tests/dev_startup.py`
- `tests/loopback.py`
- `tests/team_latency.py`
- `tests/test_contract.py`
- `tests/test_development.py`
- `tests/test_factors.py`
- `tests/test_owner.py`
- `tests/test_policy.py`
- `tests/test_registration.py`
- `tests/test_resilience.py`
- `tests/test_security.py`
- `tests/test_workload.py`
- `tests/workload.py`
- `tools/loopback_pg.py`
- `tools/setup_dev.py`
- `tools/swagger_assets.py`
- `tools/verify.py`

### Repository and cleanup evidence

|Checkout|Decision|Local observation|
|---|---|---|
|Admin|PASS|Authorized feature branch at `e3d4a7eaa985d93bfc98c4bd31c1b02c3c556918`. HEAD, main and the origin/main tracking reference agree with preflight. One unstaged README edit, 36 untracked files, no staged changes.|
|User|PASS|Same HEAD `18323ac611579bb1163e8c53ca0e061b1f68250b`, status and SHA-256 snapshots of all 38 previously dirty or untracked files at both ends. Read-only fixtures and approved offline tools only.|
|Other checkouts|PASS|The final read-only checks match the earlier inventory. logsbee-admin-ui on `main`, LogsBee-DocsBee on `validation-fix`, logsbee-email-service on `fix/email-recipient-allowlist`. All three show zero working changes.|
|Whitespace and secret hygiene|PASS|Git tracked whitespace check and a separate untracked-file check. The ignored local settings, runtime, tools, synthetic credentials and metrics do not appear in the proposed diff.|
|Resource lifecycle|PASS|Owner, browser and reload workers shut down. The PG fixture reported removal after verified shutdown, including assertion and setup failures. Removed the 33 identified earlier pytest scratch roots under the ignored Admin build folder after checking containment, fixture names, reparse points and DB markers. Retained the pinned viewer, audit and type caches and aggregate evidence. Pre-existing PostgreSQL processes were left in place.|

There is no staged patch, commit, push, rebase, merge, additional branch, PR, container, frontend or Milestone 4 work. This local review has no deployment side effects.

## Human acceptance checklist and release boundaries

|Review item|Result|Disposition|
|---|---|---|
|Stateless BFF, pinned dependency chain, settings, lifecycle, response mapping|PASS|A01 and the live startup checks. The application loads private inputs only at startup.|
|Public signup and product independence|PASS|Independent public product regression and unchanged sibling snapshot. The administrative external invitation is optional.|
|End-to-end User login, MFA, revocation, environment and service policy|PASS|A02, factor tests, replay, TLS integration, live role denial and authorization on both legs.|
|Administrator, account, organization, role, session and invitation adapters|PASS|A03 and linked route catalog. Contract tests are exhaustive over mounted operations. Stateful tests sample journeys and negative cases.|
|Approval integrity and operation receipts|PASS|A09 tests cover independent decision, proof withdrawal, unauthorized action and write uncertainty. A step-up has a five-minute validity limit. An approval expires after 24 hours.|
|Registry, discovery, central audit, pagination, User dashboard and health|PASS|User-backed reads and decisions, hostile registry test, bounded fan-out, partial-component treatment and closed cursors.|
|Validation, privacy, safe logging, documented operations and test gates|PASS|Closed DTOs, exact codes, credential redaction, 77-operation OpenAPI export and verification evidence above.|
|Source quality, 95/90/80 targets and pinned runtime audit|PASS|Full application coverage, strict static checks and zero known pinned runtime advisories in this scan.|
|Management list latency and overload reliability|FAIL|Four-client variability and repeated 25-client failures. Maintain independent authorization and require a repeatable passing result before unconditional acceptance.|
|Synthetic account scale and projection budget|PASS|10,000 customer identities. Three projection reads on successful team pages, five common preflight reads, stable eight SELECTs across measured account page sizes.|
|Production delivery and cross-service integrity|BLOCKED|The live issuer retains control of invitation delivery. External delivery and cross-owner attestation are unavailable. The BFF preserves unavailable or pending states. No administrator-controlled email or password recovery for customers.|
|Production workload identity and operational recovery|BLOCKED|Production CA trust, issuer and receiver pins, signing-key custody, key rotation, ingress termination, actual OTP transport and supervised MFA recovery need operational proof.|
|Live product health, delivery monitoring, domain templates, usage, infrastructure and UI|DEFERRED|D02, E01 and later owners under separate authorization. The unsupported service surfaces remain closed.|
|Inherited performance and compatibility findings|DEFERRED|The User read debt, historic low response-label findings and inherited TOTP compatibility review remain visible in the handover. No change to those controls here.|
|Milestone sign-off|BLOCKED|Submit for human review with the failing stress gate, unresolved local certificate references and stated verification limitations. Production approval is separate.|

The next review decision is whether to authorize separate process-level profiling with the owner team. Retain the original deadlines and authorization behavior through that comparison. Work stops at this review point.
