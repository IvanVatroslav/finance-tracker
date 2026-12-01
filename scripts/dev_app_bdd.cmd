@echo off
rem The app for the BDD journeys: your-dev-project-id (invented data, scripts\dev_env.py seed),
rem signed in as the fixture user, on :8001 so it never shares a port with the real-data app.
rem No bank or broker calls happen in the journeys; the Enable Banking values only satisfy startup.
set GCP_PROJECT=your-dev-project-id
set GCP_REGION=europe-west3
set LANDING_BUCKET=your-dev-project-id-landing
set BQ_LOCATION=EU
set EB_APPLICATION_ID=<your-enable-banking-app-id>
set EB_PRIVATE_KEY_FILE=%USERPROFILE%\.secrets\enable-banking\private.pem
set DEV_USER_EMAIL=bdd@financier.test
set STATIC_DIR=%~dp0..\web\build
set CONSENT_REDIRECT_URL=https://localhost:8001/callback
set PYTHONIOENCODING=utf-8
cd /d %~dp0..
uv run uvicorn finance_tracker.app.main:app --host 127.0.0.1 --port 8001
