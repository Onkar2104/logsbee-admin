# Fixed-port local HTTPS development

This opt-in workflow replaces the local HTTP listeners while testing. It does not run HTTP and TLS simultaneously on port 8000. Stop both existing listeners first. Use an isolated User database and test email delivery, never a customer database. Existing normal startup remains unchanged.

1. In Admin, run `python tools/setup_dev.py --fixed-ports` and `python tools/swagger_assets.py`. A new ignored build/fixed-ports-mtls directory is created; existing credentials are untouched.
2. Configure the isolated User instance with its complete existing Admin trust settings (see ADMIN_MILESTONE_1.md), including ADMIN_ENABLED=true, ADMIN_ENVIRONMENT=dev, ADMIN_ORIGIN=https://admin.example.test:8010 and ADMIN_CLIENT_PINS JSON containing bff mapped to the contents of peer.sha256. Apply the existing explicit migrations to the isolated database. Do not replace existing signing/encryption keys for a populated database.
3. From User run `python admin_dev_listener.py --credentials ../logsbee-admin/build/fixed-ports-mtls --isolated-dev-confirmed`.
4. Map admin.example.test to 127.0.0.1 in the local hosts file and trust only the generated development CA on the test machine/browser. Remove that trust after testing. Never distribute private keys.
5. From Admin run `python -m tools.run_fixed_ports`.
6. Open https://admin.example.test:8010/docs. Verify health/live and health/ready under /api/admin/v1. Swagger requires normal Admin credentials, MFA and CSRF. Set X-LogsBee-Environment to dev, call auth/csrf first and manually copy the returned CSRF token into write requests; update it when rotated. Browser cookies are managed by the browser. No bypass or automatic retry is provided.

Stop both processes with Ctrl+C. Restore normal HTTP startup when finished. The development certificates expire in seven days. Generate a fresh profile in a new empty directory after retiring the old trust and pin. Production/staging startup is unchanged.
