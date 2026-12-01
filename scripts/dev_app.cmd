@echo off
rem Local app: real BigQuery through the app's service account (impersonated, audited; the human
rem account cannot read data since gate 0; ADC is set up with --impersonate-service-account, see
rem docs/HANDOVER.md), local Enable Banking key, no IAP (DEV_USER_EMAIL stands in).
set GCP_PROJECT=your-project-id
set GCP_REGION=europe-west3
set LANDING_BUCKET=your-project-id-landing
set BQ_LOCATION=EU
set EB_APPLICATION_ID=<your-enable-banking-app-id>
set EB_PRIVATE_KEY_FILE=%USERPROFILE%\.secrets\enable-banking\private.pem
set DEV_USER_EMAIL=you@example.com
set STATIC_DIR=%~dp0..\web\build
set CONSENT_REDIRECT_URL=https://localhost:8000/callback
set PYTHONIOENCODING=utf-8
cd /d %~dp0..
uv run uvicorn finance_tracker.app.main:app --host 127.0.0.1 --port 8000
