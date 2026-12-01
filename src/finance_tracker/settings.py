"""Runtime configuration for jobs and the consent service.

Everything comes from environment variables so the same code runs locally (ADC + .env) and
as a Cloud Run job (service account + Secret Manager). Secrets are read lazily.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    project: str
    region: str
    landing_bucket: str
    bq_location: str = "EU"

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            project=_required("GCP_PROJECT"),
            region=os.environ.get("GCP_REGION", "europe-west3"),
            landing_bucket=_required("LANDING_BUCKET"),
            bq_location=os.environ.get("BQ_LOCATION", "EU"),
        )

    @cached_property
    def consent_redirect_url(self) -> str:
        """Where the bank sends the user back: one of the redirect URLs registered for the
        application at Enable Banking, to the letter (anything else is REDIRECT_URI_NOT_ALLOWED).
        Never built from the request: behind Cloud Run that gives http and whichever host was used."""
        return _required("CONSENT_REDIRECT_URL")

    @cached_property
    def eb_application_id(self) -> str:
        if application_id := os.environ.get("EB_APPLICATION_ID"):
            return application_id.strip()
        return _secret(self.project, "enable-banking-application-id").strip()

    @cached_property
    def eb_private_key(self) -> str:
        if key_file := os.environ.get("EB_PRIVATE_KEY_FILE"):
            return Path(key_file).read_text(encoding="utf-8")
        return _secret(self.project, "enable-banking-private-key")


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"environment variable {name} is required")
    return value


def _secret(project: str, name: str, version: str = "latest") -> str:
    from google.cloud import secretmanager

    client = secretmanager.SecretManagerServiceClient()
    path = f"projects/{project}/secrets/{name}/versions/{version}"
    return client.access_secret_version(request={"name": path}).payload.data.decode("utf-8")
