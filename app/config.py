"""One process, one workload identity, one environment and one browser origin."""

import logging
import re
import ssl
from ipaddress import IPv4Address, ip_network
from typing import Literal, Self
from urllib.parse import urlsplit

import httpx2 as httpx
from pydantic import Field, FilePath, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ADMIN_",
        env_file=".env",
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
        populate_by_name=True,
        extra="forbid",
    )
    environment: Literal["dev", "staging", "prod"]
    origin: str
    user_ip: IPv4Address
    user_port: int = Field(8443, ge=1, le=65535)
    client_cert: FilePath
    client_key: FilePath
    user_ca: FilePath
    source_key: SecretStr
    connect_ms: int = Field(300, ge=10, le=300)
    read_ms: int = Field(1500, ge=10, le=1500)
    budget_ms: int = Field(2000, ge=50, le=2000)
    connections: int = Field(16, ge=4, le=128)
    request_bytes: int = Field(32768, ge=512, le=32768)
    response_bytes: int = Field(524288, ge=1024, le=1048576)
    rate_per_minute: int = Field(120, ge=5, le=600)
    swagger: bool = False
    log_level: Literal["INFO", "WARNING", "ERROR"] = Field("INFO", validation_alias="LOG_LEVEL")
    log_format: Literal["json"] = Field("json", validation_alias="LOG_FORMAT")
    enable_request_logging: bool = Field(True, validation_alias="ENABLE_REQUEST_LOGGING")
    slow_request_threshold_ms: int = Field(
        500, ge=1, le=60000, validation_alias="SLOW_REQUEST_THRESHOLD_MS"
    )

    # Uvicorn listener hints are consumed by the launcher; they never select an owner.
    listener_host: str = Field("127.0.0.1", validation_alias="UVICORN_HOST")
    listener_port: int = Field(8010, ge=1, le=65535, validation_alias="UVICORN_PORT")

    @model_validator(mode="after")
    def trust(self) -> Self:
        origin = urlsplit(self.origin)
        if (
            not origin.hostname
            or not re.fullmatch(
                r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+",
                origin.hostname,
            )
            or (self.origin != "https://" + origin.hostname
                and not (self.environment == "dev" and self.origin == "https://admin.example.test:8010"))
            or not origin.hostname.isascii()
            or "*" in self.origin
        ):
            raise ValueError("A canonical HTTPS origin is required")
        dev_peer = self.environment == "dev" and str(self.user_ip) == "127.0.0.1"
        if not dev_peer and not any(
            self.user_ip in ip_network(block)
            for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        ):
            raise ValueError("Pin a private User address")
        if (
            len(self.source_key.get_secret_value().encode()) < 32
            or self.client_cert == self.client_key
        ):
            raise ValueError("Incomplete workload identity")
        if self.environment != "dev" and self.swagger:
            raise ValueError("Swagger is for local development only")
        if max(self.connect_ms, self.read_ms) > self.budget_ms:
            raise ValueError("Timeout exceeds budget")
        return self

    def transport(self) -> httpx.AsyncBaseTransport:
        context = ssl.create_default_context(cafile=str(self.user_ca))
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(self.client_cert, self.client_key, password=b"")
        return httpx.AsyncHTTPTransport(
            verify=context,
            trust_env=False,
            retries=0,
            limits=httpx.Limits(
                max_connections=self.connections, max_keepalive_connections=self.connections
            ),
        )

    def configure_logging(self) -> None:
        logging.getLogger("admin.events").setLevel(self.log_level)
        for name in ("httpx", "httpcore", "httpx2", "httpcore2", "uvicorn.access"):
            logging.getLogger(name).disabled = True
