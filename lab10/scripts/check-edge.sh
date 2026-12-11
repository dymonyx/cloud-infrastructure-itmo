#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

base=https://gitlab.lab10
edge=(curl --noproxy '*' -sS -o /dev/null --max-time 8
  --cacert runtime/tls/lab10.crt
  --resolve gitlab.lab10:80:127.0.0.1
  --resolve gitlab.lab10:443:127.0.0.1)

check() {
  local expected=$1 address=$2 actual
  actual=$("${edge[@]}" -w '%{http_code}' "$address")
  printf '%s %s\n' "$actual" "$address"
  [[ "$actual" == "$expected" ]]
}

redirect=$("${edge[@]}" -w '%{http_code} %{redirect_url}' http://gitlab.lab10/users/sign_in)
printf '%s\n' "$redirect"
[[ "$redirect" == "301 $base/users/sign_in" ]]
check 200 "$base/users/sign_in"
check 403 "$base/admin"
check 403 "$base/admin/users"
check 403 "$base/admin.json"
check 404 "$base/stub_status"

printf '\n%s\n' 'Запрос из разрешённой сети без сессии GitLab'
compose=(docker compose -f docker-compose.yml)
if docker network inspect kind --format '{{range .Containers}}{{println .Name}}{{end}}' 2>/dev/null |
  grep -Fx 'lab10-control-plane' >/dev/null; then
  compose+=(-f docker-compose.kind.yml)
fi
admin_headers=$("${compose[@]}" run --rm --no-deps -T admin-check \
  --noproxy "*" --silent --show-error --dump-header - --output /dev/null \
  --connect-to gitlab.lab10:443:nginx:443 --cacert /etc/lab10.crt "$base/admin")
printf '%s\n' "$admin_headers" | tr -d '\r' | awk 'NR == 1 || tolower($1) == "x-gitlab-meta:" || tolower($1) == "x-request-id:"'
grep -qi '^x-gitlab-meta: ' <<< "$admin_headers"
[[ $(awk 'NR == 1 { print $2 }' <<< "$admin_headers") == 404 ]]

printf '\n%s\n' 'Серия запросов к форме входа'
statuses=$(
  for _ in {1..12}; do
    "${edge[@]}" -w '%{http_code}\n' "$base/users/sign_in" &
  done
  wait
)
printf '%s\n' "$statuses" | sort | uniq -c
[[ $(wc -l <<< "$statuses") -eq 12 ]]
grep -qx '429' <<< "$statuses"
! grep -qvxE '200|429' <<< "$statuses"
