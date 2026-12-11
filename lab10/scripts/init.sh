#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

umask 077
mkdir -p runtime
if [[ ! -e .env ]]; then
  secrets=$(mktemp .env.XXXXXX)
  trap 'rm -f "$secrets"' EXIT
  for key in GITLAB_OIDC_SECRET GRAFANA_OIDC_SECRET KEYCLOAK_DEVELOPER_PASSWORD KEYCLOAK_ADMIN_PASSWORD; do
    printf '%s=%s\n' "$key" "$(openssl rand -hex 24)"
  done > "$secrets"
  mv "$secrets" .env
  trap - EXIT
elif ! grep -q '^KEYCLOAK_DEVELOPER_PASSWORD=' .env && grep -q '^KEYCLOAK_STUDENT_PASSWORD=' .env; then
  secrets=$(mktemp .env.XXXXXX)
  trap 'rm -f "$secrets"' EXIT
  sed 's/^KEYCLOAK_STUDENT_PASSWORD=/KEYCLOAK_DEVELOPER_PASSWORD=/' .env > "$secrets"
  mv "$secrets" .env
  trap - EXIT
fi

hosts=(gitlab.lab10 registry.lab10 keycloak.lab10 grafana.lab10)
san=$(printf ',DNS:%s' "${hosts[@]}")
cert_options=(
  -x509 -sha256 -days 365
  -subj '/CN=Chainwise Lab 10'
  -addext "subjectAltName=${san:1}"
  -addext 'basicConstraints=critical,CA:TRUE'
  -addext 'keyUsage=critical,digitalSignature,keyEncipherment,keyCertSign'
  -addext 'extendedKeyUsage=serverAuth'
)

if [[ ! -d runtime/tls ]]; then
  tls=$(mktemp -d runtime/tls.XXXXXX)
  trap 'rm -rf "$tls"' EXIT
  openssl req "${cert_options[@]}" -newkey rsa:3072 -nodes \
    -keyout "$tls/lab10.key" -out "$tls/lab10.crt" 2>/dev/null
  chmod 644 "$tls/lab10.crt"
  mv "$tls" runtime/tls
  trap - EXIT
else
  for host in "${hosts[@]}"; do
    if ! openssl verify -CAfile runtime/tls/lab10.crt -verify_hostname "$host" \
      runtime/tls/lab10.crt >/dev/null 2>&1; then
      cert=$(mktemp runtime/tls/lab10.crt.XXXXXX)
      trap 'rm -f "$cert"' EXIT
      openssl req "${cert_options[@]}" -key runtime/tls/lab10.key -out "$cert"
      chmod 644 "$cert"
      mv "$cert" runtime/tls/lab10.crt
      trap - EXIT
      break
    fi
  done
fi

openssl x509 -in runtime/tls/lab10.crt -noout -checkend 0
printf '%s\n' 'Локальные настройки и сертификат готовы'
