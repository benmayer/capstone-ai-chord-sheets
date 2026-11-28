#!/usr/bin/env bash
# Run the Modal CLI with the API token from .env (no ~/.modal.toml needed). Usage: service/modal.sh deploy service/modal_app.py
cd "$(dirname "$0")/.." || exit 1
export MODAL_TOKEN_ID="$(grep -E '^MODAL_TOKEN_ID=' .env | cut -d= -f2- | tr -d '[:space:]')"
export MODAL_TOKEN_SECRET="$(grep -E '^MODAL_TOKEN_SECRET=' .env | cut -d= -f2- | tr -d '[:space:]')"
exec .venv/bin/modal "$@"
