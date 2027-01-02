"""Download just the pinned Swagger UI viewer and license into Admin's ignored build tree."""

import base64
import hashlib
import tarfile
from hmac import compare_digest
from io import BytesIO
from pathlib import Path
from urllib.request import HTTPRedirectHandler, HTTPSHandler, build_opener

DIST = "https://registry.npmjs.org/swagger-ui-dist/-/swagger-ui-dist-5.32.0.tgz"
DIGEST = "nKZB0OuDvacB0s/lC2gbge+RigYvGRGpLLMWMFxaTUwfM+CfndVk9Th2IaTinqXiz6Mn26GK2zriCpv6/+5m3Q=="


class LocalAssetsOnly(HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        raise RuntimeError("Unexpected redirect from the distribution registry")


def install() -> None:
    target = Path(__file__).resolve().parents[1] / "build" / "swagger"
    target.mkdir(parents=True, exist_ok=True)
    if target.resolve() != target or target.is_symlink():
        raise RuntimeError("Use a private unlinked build directory")
    opener = build_opener(HTTPSHandler(), LocalAssetsOnly())
    with opener.open(DIST, timeout=12) as response:
        archive = response.read(16 * 1024 * 1024 + 1)
    if not compare_digest(
        hashlib.sha512(archive).digest(), base64.b64decode(DIGEST, validate=True)
    ):
        raise ValueError("Swagger distribution checksum failed")
    with tarfile.open(fileobj=BytesIO(archive), mode="r:gz") as release:
        for asset in ("swagger-ui-bundle.js", "swagger-ui.css", "LICENSE", "NOTICE"):
            if asset == "NOTICE" and "package/" + asset not in release.getnames():
                continue
            ref = release.getmember("package/" + asset)
            if not ref.isfile() or ref.size > 8 * 1024 * 1024:
                raise ValueError("Unexpected distribution asset")
            source = release.extractfile(ref)
            if source is None:
                raise ValueError("Missing Swagger asset")
            with source:
                content = source.read()
            location = target / asset
            if location.exists():
                if location.is_symlink() or location.read_bytes() != content:
                    raise FileExistsError("Inspect the existing Swagger asset before replacing it")
            else:
                with location.open("xb") as output:
                    output.write(content)
    print("Pinned Swagger UI 5.32.0 installed for local use")


if __name__ == "__main__":
    install()
