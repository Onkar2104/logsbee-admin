"""Synthetic Admin developer certificates. No trust installation, delivery, or database access."""

import argparse
import ipaddress
import secrets
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def identity(tmp: Path, duration: timedelta = timedelta(minutes=30)) -> str:
    """Issue a short-lived isolated CA and verify both sides of the connection."""

    def issue(name, ca=None):
        key = ec.generate_private_key(ec.SECP256R1())
        now = datetime.now(UTC)
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
        signer = ca[1] if ca else key
        builder = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(ca[0].subject if ca else subject)
        )
        builder = builder.public_key(key.public_key()).serial_number(x509.random_serial_number())
        builder = builder.not_valid_before(now - timedelta(seconds=30)).not_valid_after(
            now + duration
        )
        builder = builder.add_extension(
            x509.BasicConstraints(ca=not ca, path_length=None), critical=True
        )
        if ca:
            usage = (
                ExtendedKeyUsageOID.CLIENT_AUTH
                if name == "bff"
                else ExtendedKeyUsageOID.SERVER_AUTH
            )
            builder = builder.add_extension(x509.ExtendedKeyUsage([usage]), critical=True)
            builder = builder.add_extension(
                x509.SubjectAlternativeName([x509.DNSName("admin.example.test")] if name == "admin-browser" else [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
                critical=False,
            )
        cert = builder.sign(signer, hashes.SHA256())
        location = tmp / (name + ".pem")
        location.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        if ca:
            (tmp / (name + ".key")).write_bytes(
                key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
        return cert, key

    root = issue("ca")
    browser = issue("bff", root)
    issue("server", root)
    issue("admin-browser", root)
    return browser[0].fingerprint(hashes.SHA256()).hex()


@contextmanager
def temporary_config(root: Path, port: int = 8443) -> Iterator[Path]:
    build = root / "build"
    build.mkdir(exist_ok=True)
    if build.resolve().parent != root or build.is_symlink():
        raise RuntimeError("Use a private local build folder")
    with tempfile.TemporaryDirectory(dir=build, prefix="bootstrap-") as tmp:
        folder = Path(tmp)
        provision(folder, port)
        yield folder


def provision(folder: Path, port: int, browser_port: bool = False) -> None:
    if not 1024 <= port <= 65535:
        raise ValueError("Choose a high loopback port")
    pin = identity(folder, timedelta(days=7))
    (folder / "peer.sha256").write_text(pin, encoding="ascii")
    values = {
        "ADMIN_ENVIRONMENT": "dev",
        "ADMIN_ORIGIN": "https://admin.example.test:8010" if browser_port else "https://admin.example.test",
        "ADMIN_USER_IP": "127.0.0.1",
        "ADMIN_USER_PORT": str(port),
        "ADMIN_CLIENT_CERT": str(folder / "bff.pem"),
        "ADMIN_CLIENT_KEY": str(folder / "bff.key"),
        "ADMIN_USER_CA": str(folder / "ca.pem"),
        "ADMIN_SWAGGER": "true",
        "ADMIN_SOURCE_KEY": secrets.token_urlsafe(48),
    }
    with (folder / "profile.env").open("x", encoding="utf-8") as dest:
        for k, v in values.items():
            dest.write(k + "=" + v + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--fixed-ports", action="store_true")
    args = parser.parse_args()
    port = 8000 if args.fixed_ports else args.port
    root = Path(__file__).resolve().parents[1]
    if Path.cwd().resolve() != root:
        raise RuntimeError("Run in Admin")
    folder = root / "build" / ("fixed-ports-mtls" if args.fixed_ports else "local-mtls")
    folder.parent.mkdir(exist_ok=True)
    if folder.parent.resolve() != root / "build":
        raise RuntimeError("Use an unlinked build folder")
    folder.mkdir(exist_ok=False, mode=0o700)
    provision(folder, port, browser_port=args.fixed_ports)
    print(
        "Generated local-only, seven-day identities and an ignored profile. No existing .env was changed."
    )


if __name__ == "__main__":
    main()
