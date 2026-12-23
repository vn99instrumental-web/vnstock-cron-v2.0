#!/usr/bin/env bash
# Run the SSI trade-tape collector and publish immutable intraday snapshots
# (ADR-016). The collector streams in the background; at each slot (ICT) the
# current session aggregates are frozen as snapshots/<HHMM>.jsonl and pushed to
# the branch from a separate git worktree, so the n8n intraday SSI run that
# starts three minutes later checks out a same-session tape observation.
# A failed publish is logged and never stops the collector.
#
# Env: STOP_AT_ICT (HH:MM), MAX_MINUTES, STORE_TICKS (true|false),
#      PUBLISH_SNAPSHOTS (true|false), SNAPSHOT_SLOTS ("09:22 10:22 ..."),
#      BRANCH (branch to publish to), INTERIM (true|false: end with a
#      resumable checkpoint for a later leg instead of the session final).
set -uo pipefail

: "${STOP_AT_ICT:?}" "${MAX_MINUTES:?}" "${BRANCH:?}"
SNAPSHOT_SLOTS="${SNAPSHOT_SLOTS:-09:22 10:22 11:22 13:22 14:22}"
PUBLISH_SNAPSHOTS="${PUBLISH_SNAPSHOTS:-true}"
today="$(TZ=Asia/Ho_Chi_Minh date +%F)"
tape_dir="output/ssi/raw/trade-tape"
pub="${RUNNER_TEMP:-/tmp}/ssi-trade-tape-publish"

extra=()
if [ "${STORE_TICKS:-true}" != "true" ]; then extra+=(--no-ticks); fi
if [ "${INTERIM:-false}" = "true" ]; then extra+=(--interim); fi
python -m scripts.ssi_trade_tape collect --stop-at "$STOP_AT_ICT" --max-minutes "$MAX_MINUTES" "${extra[@]}" &
collector=$!
trap 'kill -TERM "$collector" 2>/dev/null' TERM INT

log() { printf '{"event":"%s","label":"%s"}\n' "$1" "$2"; }

publish() {
  local label="$1" attempt
  for attempt in 1 2 3 4 5; do
    # No --depth: a shallow refetch would graft a second root and break the
    # final persist rebase in the main worktree.
    if ! git fetch -q origin "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"; then
      sleep $((attempt * 3)); continue
    fi
    if [ -d "$pub" ]; then
      git -C "$pub" checkout -q --detach -f "origin/$BRANCH" || return 1
      git -C "$pub" clean -qfdx -- "$tape_dir/$today/snapshots" 2>/dev/null || true
    else
      git worktree add -q --detach "$pub" "origin/$BRANCH" || return 1
    fi
    if [ -f "$pub/$tape_dir/$today/snapshots/$label.json" ]; then
      log snapshot_already_published "$label"; return 0
    fi
    python -m scripts.ssi_trade_tape snapshot --label "$label" --date "$today" --dest "$pub/$tape_dir" || return 1
    git -C "$pub" add -- "$tape_dir/$today/snapshots"
    git -C "$pub" commit -q -m "data: SSI trade tape snapshot $today $label run ${GITHUB_RUN_ID:-local}" || return 1
    if git -C "$pub" push -q origin "HEAD:$BRANCH"; then
      log snapshot_published "$label"; return 0
    fi
    sleep $((attempt * 3))
  done
  return 1
}

if [ "$PUBLISH_SNAPSHOTS" = "true" ]; then
  stop_epoch="$(TZ=Asia/Ho_Chi_Minh date -d "$today $STOP_AT_ICT" +%s)"
  for slot in $SNAPSHOT_SLOTS; do
    [[ "$slot" =~ ^([01][0-9]|2[0-3]):[0-5][0-9]$ ]] || { log snapshot_slot_invalid "$slot"; continue; }
    label="${slot/:/}"
    target="$(TZ=Asia/Ho_Chi_Minh date -d "$today $slot" +%s)"
    if [ "$target" -le "$(date +%s)" ]; then log snapshot_slot_passed "$label"; continue; fi
    if [ "$target" -ge "$stop_epoch" ]; then break; fi
    while kill -0 "$collector" 2>/dev/null && [ "$(date +%s)" -lt "$target" ]; do sleep 5; done
    kill -0 "$collector" 2>/dev/null || break
    publish "$label" || log snapshot_publish_failed "$label"
  done
fi

wait "$collector"
status=$?
if [ -d "$pub" ]; then git worktree remove --force "$pub" 2>/dev/null || true; fi
exit "$status"
