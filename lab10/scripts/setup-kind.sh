#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

for dependency in kind kubectl docker; do
  command -v "$dependency" >/dev/null || { printf 'Нужен %s\n' "$dependency" >&2; exit 1; }
done

umask 077
mkdir -p runtime/kind
if ! kind get clusters | grep -Fx 'lab10' >/dev/null; then
  kind create cluster --name lab10 --config runners/kind.yml \
    --kubeconfig runtime/kind/host.kubeconfig --wait 180s
fi
kind get kubeconfig --name lab10 > runtime/kind/host.kubeconfig
kind get kubeconfig --name lab10 --internal > runtime/kind/internal.kubeconfig

edge_network=chainwise-lab10-kind-edge
if ! docker network inspect "$edge_network" >/dev/null 2>&1; then
  docker network create --internal --subnet 172.29.111.0/24 "$edge_network"
fi
if [[ $(docker inspect --format '{{with index .NetworkSettings.Networks "chainwise-lab10-kind-edge"}}{{.IPAddress}}{{end}}' lab10-control-plane) == "" ]]; then
  docker network connect --ip 172.29.111.3 "$edge_network" lab10-control-plane
fi

compose=(docker compose -f docker-compose.yml -f docker-compose.kind.yml)
"${compose[@]}" up -d nginx
nginx_id=$("${compose[@]}" ps -q nginx)
nginx_ip=$(docker inspect --format '{{(index .NetworkSettings.Networks "chainwise-lab10-kind-edge").IPAddress}}' "$nginx_id")
test -n "$nginx_ip"

kube=(kubectl --kubeconfig runtime/kind/host.kubeconfig)
"${kube[@]}" apply -f runners/kind-gitlab.yml
"${kube[@]}" apply -f - <<YAML
apiVersion: discovery.k8s.io/v1
kind: EndpointSlice
metadata:
  name: gitlab-edge
  namespace: lab10-ci
  labels:
    kubernetes.io/service-name: gitlab-edge
    endpointslice.kubernetes.io/managed-by: chainwise-lab10
addressType: IPv4
ports:
  - name: https
    port: 443
    protocol: TCP
endpoints:
  - addresses: ["$nginx_ip"]
    conditions:
      ready: true
YAML

"${kube[@]}" get nodes
