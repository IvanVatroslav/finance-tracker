"""Start a Cloud Run job execution without waiting for it."""

from __future__ import annotations


def start_job(project: str, region: str, job: str, env: dict[str, str] | None = None) -> str:
    """Run `job` once with `env` added to its container; returns the execution name."""
    from google.cloud import run_v2

    request = run_v2.RunJobRequest(name=f"projects/{project}/locations/{region}/jobs/{job}")
    if env:
        request.overrides = run_v2.RunJobRequest.Overrides(
            container_overrides=[
                run_v2.RunJobRequest.Overrides.ContainerOverride(
                    env=[run_v2.EnvVar(name=k, value=v) for k, v in env.items()]
                )
            ]
        )
    operation = run_v2.JobsClient().run_job(request=request)
    return operation.metadata.name if operation.metadata else job
