"""Connecting a broker from the app (owner, 2026-09-22: "that belongs in the UI, not a CLI").

The user pastes their Trading 212 API key in Postavke; the app writes it into a Secret Manager
secret of its own (`t212-<user_id>`) and grants the broker job read access to that one secret.
The app can create secrets and add versions but never read one back (the custom role has no
`versions.access`, the same shape as the human's admin role in gate 0), so a key that is in can
only be replaced or destroyed, never displayed again.
"""

from __future__ import annotations

import json
import logging

from google.api_core import exceptions as gcp_exceptions
from google.cloud import bigquery, secretmanager

log = logging.getLogger("brokers")

PROVIDER = "trading212"


def secret_name(user_id: str, provider: str = PROVIDER) -> str:
    return f"{'t212' if provider == PROVIDER else provider}-{user_id}"


def _client() -> secretmanager.SecretManagerServiceClient:
    return secretmanager.SecretManagerServiceClient()


def store_key(
    project: str,
    region: str,
    user_id: str,
    api_key: str,
    api_secret: str | None,
) -> str:
    """Create (once) the user's secret, add the credentials as a new version, let the job read it.
    Trading 212 hands out a key and a secret (the secret is shown once, at generation)."""
    client = _client()
    name = secret_name(user_id)
    parent = f"projects/{project}"
    path = f"{parent}/secrets/{name}"
    try:
        client.get_secret(request={"name": path})
    except gcp_exceptions.NotFound:
        client.create_secret(
            request={
                "parent": parent,
                "secret_id": name,
                "secret": {"replication": {"user_managed": {"replicas": [{"location": region}]}}},
            }
        )
        # no IAM call here on purpose: the broker job already holds a conditional accessor on
        # every `t212-*` secret (infra/terraform/broker.tf), so the app never needs setIamPolicy
        # and therefore cannot grant itself read access to a secret it wrote.
    payload = json.dumps({"key": api_key, "secret": api_secret or ""})
    client.add_secret_version(request={"parent": path, "payload": {"data": payload.encode()}})
    log.info("broker key stored for one user")
    return name


def read_key(project: str, user_id: str) -> tuple[str, str | None]:
    """The job's side: (key, secret) of one user (the app SA cannot do this). Versions written
    before the secret was collected hold the bare key, so a non-JSON payload is that key."""
    path = f"projects/{project}/secrets/{secret_name(user_id)}/versions/latest"
    raw = _client().access_secret_version(request={"name": path}).payload.data.decode("utf-8")
    try:
        data = json.loads(raw)
    except ValueError:
        return raw, None
    return data["key"], data.get("secret") or None


def forget_key(project: str, user_id: str) -> None:
    """Disconnect: every version of that user's secret is destroyed."""
    client = _client()
    path = f"projects/{project}/secrets/{secret_name(user_id)}"
    for version in client.list_secret_versions(request={"parent": path}):
        if version.state != secretmanager.SecretVersion.State.DESTROYED:
            client.destroy_secret_version(request={"name": version.name})
    log.info("broker key destroyed for one user")


def connect(bq: bigquery.Client, project: str, user_id: str) -> None:
    _upsert(bq, project, user_id, is_connected=True)


def disconnect(bq: bigquery.Client, project: str, user_id: str) -> None:
    _upsert(bq, project, user_id, is_connected=False)


def _upsert(bq: bigquery.Client, project: str, user_id: str, is_connected: bool) -> None:
    params = [
        bigquery.ScalarQueryParameter("user_id", "STRING", user_id),
        bigquery.ScalarQueryParameter("provider", "STRING", PROVIDER),
    ]
    bq.query(
        f"""delete from `{project}.core.broker_connections`
            where user_id = @user_id and provider = @provider""",
        job_config=bigquery.QueryJobConfig(query_parameters=params),
    ).result()
    if is_connected:
        bq.query(
            f"""insert into `{project}.core.broker_connections`
                (user_id, provider, secret_name, connected_at)
                values (@user_id, @provider, @secret, current_timestamp())""",
            job_config=bigquery.QueryJobConfig(
                query_parameters=[
                    *params,
                    bigquery.ScalarQueryParameter("secret", "STRING", secret_name(user_id)),
                ]
            ),
        ).result()


def connected_users(bq: bigquery.Client, project: str) -> list[str]:
    rows = bq.query(
        f"""select user_id from `{project}.core.broker_connections` where provider = @provider""",
        job_config=bigquery.QueryJobConfig(
            query_parameters=[bigquery.ScalarQueryParameter("provider", "STRING", PROVIDER)]
        ),
    ).result()
    return [row["user_id"] for row in rows]
