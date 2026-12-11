#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

compose=(docker compose -f docker-compose.yml)
case "${1:-}" in
  static)
    executor=docker
    concurrent=1
    ;;
  dynamic)
    executor=kubernetes
    concurrent=2
    test -s runtime/kind/internal.kubeconfig || { printf '%s\n' 'Сначала запусти scripts/setup-kind.sh' >&2; exit 1; }
    compose+=(-f docker-compose.kind.yml)
    ;;
  *)
    printf 'Использование scripts/register-runner.sh static или dynamic\n' >&2
    exit 1
    ;;
esac

read -rsp 'Вставь токен glrt из GitLab и нажми Enter ' CI_SERVER_TOKEN
printf '\n'
if [[ "$CI_SERVER_TOKEN" != glrt-* ]]; then
  printf '%s\n' 'Токен должен начинаться с glrt-' >&2
  exit 1
fi
export CI_SERVER_TOKEN
service="runner-$1"
"${compose[@]}" run --rm --no-deps -e CI_SERVER_TOKEN --entrypoint /bin/sh "$service" -eu -c '
  config=/etc/gitlab-runner/config.toml
  if [ -f "$config" ] && grep -q "^\[\[runners\]\]" "$config"; then
    echo "Runner is already registered"
  else
    umask 077
    printf "concurrent = %s\ncheck_interval = 2\n" "$2" > "$config"
    executor=$1
    name=$3
    set --
    if [ "$executor" = docker ]; then
      set -- --docker-image docker:28.5.2-cli
    fi
    gitlab-runner register --config "$config" --non-interactive \
      --url https://gitlab.lab10/ --name "$name" --executor "$executor" \
      --template-config /runner-template.toml --tls-ca-file /lab10.crt "$@"
  fi
  gitlab-runner verify --config "$config"
' sh "$executor" "$concurrent" "$service"
unset CI_SERVER_TOKEN
"${compose[@]}" up -d "$service"
