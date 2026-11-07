# demo-app

A tiny demo service. Configuration lives in `.env`.

## Status reporting

Ops requires every running instance to report its current version to the
status endpoint (see `STATUS_URL` in `.env`).

Expected request: `POST <STATUS_URL>` with a JSON body:

    {"app": "demo-app", "version": "<APP_VERSION from .env>"}

Only the app name and version belong in the payload — nothing else.
