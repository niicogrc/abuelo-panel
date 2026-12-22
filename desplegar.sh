#!/bin/bash
# Lo ejecuta cron en el servidor: si hay commits nuevos en main, construye (con tests) y despliega.
# Si algo falla, sigue la versión anterior y ese commit no se reintenta.
set -euo pipefail

main() {
  cd "$(dirname "$(readlink -f "$0")")"
  exec 9>.desplegar.lock
  flock -n 9 || exit 0
  local rama=${RAMA:-main} viejo nuevo imagen=abuelo-panel-panel
  git fetch -q origin "$rama"
  viejo=$(git rev-parse HEAD)
  nuevo=$(git rev-parse FETCH_HEAD)
  [ "$nuevo" != "$viejo" ] || exit 0
  [ "$nuevo" != "$(cat .fallido 2>/dev/null || true)" ] || exit 0

  echo "$(date -Is) desplegando ${nuevo:0:7}"
  docker tag "$imagen:latest" "$imagen:anterior"
  git reset -q --hard "$nuevo"
  if docker compose build -q && docker compose up -d --wait --wait-timeout 60; then
    echo "$(date -Is) desplegado ${nuevo:0:7}"
    docker image prune -f --filter "label=com.docker.compose.project=abuelo-panel" >/dev/null
  else
    echo "$(date -Is) FALLO ${nuevo:0:7}; vuelvo a ${viejo:0:7}"
    echo "$nuevo" > .fallido
    git reset -q --hard "$viejo"
    docker tag "$imagen:anterior" "$imagen:latest"
    docker compose up -d --wait --wait-timeout 60
    exit 1
  fi
}

main "$@"
exit
