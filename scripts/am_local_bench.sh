#!/usr/bin/env bash
# Local throw-away bench for audit_management (this repo has no CI; "green" = this run).
# Takes the image tag, so one script serves r3 (production) and r4 (upgrade target).
# Every resource is named am-*; nothing is published on a host port.
#
#   scripts/am_local_bench.sh up IMAGE_TAG   # create containers, site am.localhost, install erpnext + audit_management
#   scripts/am_local_bench.sh sync           # copy the current working tree in, migrate
#   scripts/am_local_bench.sh test [ARGS...] # bench run-tests --app audit_management
#   scripts/am_local_bench.sh noerpnext      # assert required_apps behaviour (with and without erpnext in the bench); fails loudly
#   scripts/am_local_bench.sh down           # remove every am-* resource
set -euo pipefail
P=am
NET=$P-net DB=$P-mariadb RC=$P-redis-cache RQ=$P-redis-queue BENCH=$P-bench SITE=am.localhost
PW=${AM_DB_PASSWORD:-am-root-pw}
APP=$(cd "$(dirname "$0")/.." && pwd)
in_bench() { docker exec -i -u bench -w /home/bench/frappe-bench "$BENCH" "$@"; }

commit_under_test() {  # host HEAD, flagged when the working tree (which is what gets copied) differs from it
  echo "$(git -C "$APP" rev-parse HEAD)$(git -C "$APP" status --short | grep -q . && echo ' (+ uncommitted working-tree changes)')"
}

stamp_commit() {  # record inside the bench what was copied in, so `test` reports what it really runs
  commit_under_test | docker exec -i -u bench "$BENCH" sh -c 'cat > /home/bench/commit-under-test'
}

copy_app() {  # copies the working tree (without .git) and makes it a fresh one-commit git repo for bench get-app
  docker exec -u root "$BENCH" rm -rf /home/bench/src-audit_management
  docker cp "$APP/." "$BENCH:/home/bench/src-audit_management"
  docker exec -u root "$BENCH" sh -c 'cd /home/bench/src-audit_management && rm -rf .git && chown -R bench:bench .'
  in_bench sh -e -c 'cd /home/bench/src-audit_management && git init -q && git add -A &&
    git -c user.name=am -c user.email=am@localhost commit -q -m am-bench'
}

case "${1:-}" in
up)
  avail_kb=$(df --output=avail -k /var/lib/docker | tail -n 1)
  if [ "$avail_kb" -lt $((8 * 1024 * 1024)) ]; then
    echo "refusing to start: /var/lib/docker has $((avail_kb / 1024 / 1024)) GB free, need at least 8 GB" >&2
    df -h /var/lib/docker >&2
    exit 1
  fi
  IMAGE=new-corp-erpnext-ci:${2:?image tag, e.g. v16.54.0-r3}
  docker network create "$NET" >/dev/null
  docker run -d --name "$DB" --network "$NET" --network-alias mariadb -e MARIADB_ROOT_PASSWORD="$PW" \
    --health-cmd="healthcheck.sh --connect --innodb_initialized" --health-interval=5s --health-retries=60 \
    mariadb:11.8 --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci \
    --innodb-snapshot-isolation=OFF >/dev/null
  docker run -d --name "$RC" --network "$NET" --network-alias redis-cache redis:7.2 >/dev/null
  docker run -d --name "$RQ" --network "$NET" --network-alias redis-queue redis:7.2 >/dev/null
  docker run -d --name "$BENCH" --network "$NET" --entrypoint sleep "$IMAGE" infinity >/dev/null
  until [ "$(docker inspect -f '{{.State.Health.Status}}' "$DB")" = healthy ]; do sleep 3; done
  echo "image: $IMAGE $(docker inspect -f '{{.Id}}' "$IMAGE")"
  echo "commit under test: $(commit_under_test)"
  stamp_commit
  copy_app
  in_bench sh -e <<EOS
bench set-config -g redis_cache redis://redis-cache:6379
bench set-config -g redis_queue redis://redis-queue:6379
bench set-config -g redis_socketio redis://redis-queue:6379
bench get-app --skip-assets audit_management /home/bench/src-audit_management
bench new-site $SITE --db-host mariadb --db-root-password $PW --admin-password admin
for app in erpnext audit_management; do
  bench --site $SITE install-app "\$app"
done
bench --site $SITE migrate
bench --site $SITE set-config allow_tests true
bench version
EOS
  ;;
sync)
  docker exec -u root "$BENCH" sh -c 'rm -rf /home/bench/frappe-bench/apps/audit_management/audit_management'
  docker cp "$APP/audit_management" "$BENCH:/home/bench/frappe-bench/apps/audit_management/audit_management"
  docker exec -u root "$BENCH" chown -R bench:bench /home/bench/frappe-bench/apps/audit_management
  stamp_commit
  in_bench bench --site $SITE migrate
  ;;
test)
  shift
  echo "commit under test (as last copied into the bench): $(in_bench cat /home/bench/commit-under-test)"
  in_bench bench --site $SITE run-tests --app audit_management "$@"
  ;;
noerpnext)
  # Asserts today's behaviour of required_apps = ["erpnext"]; exits non-zero if either part does not hold.
  # (a) bench WITH erpnext: installing on a Frappe-only site pulls erpnext in; both end up installed.
  in_bench bench new-site am-noerp.localhost --db-host mariadb --db-root-password "$PW" --admin-password admin
  in_bench bench --site am-noerp.localhost install-app audit_management
  apps=$(in_bench bench --site am-noerp.localhost list-apps)
  echo "$apps"
  echo "$apps" | grep -q '^erpnext ' || { echo "FAIL (a): erpnext not installed"; exit 1; }
  echo "$apps" | grep -q '^audit_management ' || { echo "FAIL (a): audit_management not installed"; exit 1; }
  echo "PASS (a): erpnext pulled in, both installed"
  # (b) bench WITHOUT erpnext in apps.txt: install must fail, name erpnext, leave the app uninstalled.
  # apps.txt is restored even if a step fails.
  in_bench cp sites/apps.txt sites/apps.txt.am-bak
  trap 'in_bench mv sites/apps.txt.am-bak sites/apps.txt' EXIT
  in_bench sh -e -c 'grep -vx erpnext sites/apps.txt.am-bak > sites/apps.txt'
  in_bench bench new-site am-noapp.localhost --db-host mariadb --db-root-password "$PW" --admin-password admin
  rc=0
  out=$(in_bench bench --site am-noapp.localhost install-app audit_management 2>&1) || rc=$?
  echo "$out" | tail -n 5
  echo "install-app exit status: $rc"
  [ "$rc" -ne 0 ] || { echo "FAIL (b): install exited 0 without erpnext in apps.txt"; exit 1; }
  echo "$out" | grep -q erpnext || { echo "FAIL (b): error does not name erpnext"; exit 1; }
  apps=$(in_bench bench --site am-noapp.localhost list-apps)
  echo "$apps"
  if echo "$apps" | grep -q '^audit_management '; then echo "FAIL (b): audit_management got installed"; exit 1; fi
  echo "PASS (b): install failed, names erpnext, audit_management not installed"
  ;;
down)
  docker rm -f -v "$BENCH" "$RQ" "$RC" "$DB" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  ;;
*) sed -n 2,10p "$0"; exit 2 ;;
esac
