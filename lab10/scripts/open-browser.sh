#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

profile=$PWD/runtime/screenshot-browser
mkdir -p "$profile/Default"
if [[ ! -e "$profile/Default/Preferences" ]]; then
  printf '%s\n' '{"credentials_enable_service":false,"profile":{"password_manager_enabled":false}}' \
    > "$profile/Default/Preferences"
fi

fingerprint=$(
  openssl x509 -in runtime/tls/lab10.crt -pubkey -noout |
    openssl pkey -pubin -outform DER |
    openssl dgst -sha256 -binary |
    base64 -w0
)

exec google-chrome --user-data-dir="$profile" --no-first-run \
  --no-default-browser-check --no-proxy-server --test-type \
  '--host-resolver-rules=MAP gitlab.lab10 127.0.0.1, MAP keycloak.lab10 127.0.0.1, MAP grafana.lab10 127.0.0.1, MAP registry.lab10 127.0.0.1' \
  --ignore-certificate-errors-spki-list="$fingerprint" \
  --new-window http://127.0.0.1:8008/links
