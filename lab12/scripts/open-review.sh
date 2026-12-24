#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
profile="$PWD/../lab10/runtime/screenshot-browser"
fingerprint=$(openssl x509 -in runtime/gitlab-ca.crt -pubkey -noout |
  openssl pkey -pubin -outform DER | openssl dgst -sha256 -binary | base64 -w0)
exec google-chrome --user-data-dir="$(realpath "$profile")" --no-first-run \
  --no-default-browser-check --no-proxy-server \
  '--host-resolver-rules=MAP gitlab.lab10 127.0.0.1, MAP keycloak.lab10 127.0.0.1' \
  --ignore-certificate-errors-spki-list="$fingerprint" \
  --new-window 'https://gitlab.lab10/root/chainwise-bike-api/-/merge_requests/1'
