#!/usr/bin/env bash
# Nightly roundup, run by cron at 02:00 on weekdays.
#
#   run_roundup.sh             the real thing
#   run_roundup.sh --dry-run   everything except running Claude and pushing
#   run_roundup.sh --force     ignore the weekday / holiday check
#
# The division of labour is deliberate. This script does every step that
# touches a remote: it pulls the mirrors before the run and commits and pushes
# to daily-notes after it. The unattended Claude session is not allowed to
# commit or push at all, so nothing it reads overnight (a paper, a web page)
# can talk it into writing to a repository.
set -uo pipefail

HOME_DIR="/home/gillenlu/coscientist"
NOTES="/home/gillenlu/linked-repos/daily-notes"
PY="$HOME_DIR/.venv/bin/python"
export PATH="/home/gillenlu/.local/bin:/usr/local/bin:/usr/bin:/bin"
export GIT_TERMINAL_PROMPT=0
cd "$HOME_DIR" || exit 1

DRY=0; FORCE=0
for a in "$@"; do [ "$a" = "--dry-run" ] && DRY=1; [ "$a" = "--force" ] && FORCE=1; done
DAY="${ROUNDUP_DAY:-$(date +%F)}"   # ROUNDUP_DAY is for testing only
mkdir -p logs
LOG="$HOME_DIR/logs/roundup-$DAY.log"
say() { echo "[$(date '+%F %T')] $*" | tee -a "$LOG"; }

if [ "$FORCE" = 0 ] && ! "$PY" tools/workday.py "$DAY" >> "$LOG" 2>&1; then
  say "not a working day; nothing to do"; exit 0
fi
exec 9> logs/.roundup.lock
flock -n 9 || { say "another roundup is still running; exiting"; exit 0; }
say "roundup for $DAY starting (dry-run=$DRY)"

# 1. Refresh the read-only mirrors. A failed pull is logged and the run goes on.
"$PY" - <<'PYEOF' | while read -r path; do
import os, yaml
for r in yaml.safe_load(open("repos.yaml"))["repos"]:
    if r.get("mirror") and r.get("path"):
        print(os.path.expanduser(r["path"]))
PYEOF
  if out=$(git -C "$path" pull --ff-only 2>&1); then say "pulled $(basename "$path"): $(echo "$out" | tail -1)"
  else say "PULL FAILED $(basename "$path"): $(echo "$out" | tail -1 | sed 's/github_pat_[A-Za-z0-9_]*/[token]/g')"; fi
done

# 2. The roundup itself, unattended.
MODEL="$("$PY" -c 'import yaml;print((yaml.safe_load(open("watch.yaml")).get("schedule") or {}).get("model") or "")')"
PROMPT="/coscientist roundup $DAY

This is the unattended nightly run started by tools/run_roundup.sh. Nobody is present to answer questions.
- The mirrors have already been pulled by the wrapper; do not pull, fetch, commit or push anything. Skip the publish step entirely: the wrapper publishes after you finish.
- Do not ask the user anything. Where the instructions say to ask, take the cautious option: if a roundup for today already exists, stop without replacing it.
- If something blocks you, write what it was to roundups/$DAY/BLOCKED.md and stop. Do not work around a denied permission.
- When you finish, the roundup must be at roundups/$DAY.md."
STATUS=0
if [ "$DRY" = 1 ]; then
  say "dry run: skipping Claude"
else
  timeout 3h claude -p "$PROMPT" \
    ${MODEL:+--model "$MODEL"} \
    --permission-mode dontAsk \
    --output-format json \
    --allowedTools Read Write Edit Agent Skill ToolSearch WebFetch WebSearch \
      mcp__literature mcp__evidence mcp__repos \
      "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(wc:*)" "Bash(grep:*)" "Bash(find:*)" \
      "Bash(mkdir:*)" "Bash(cp:*)" "Bash(date:*)" "Bash(sort:*)" "Bash(cut:*)" "Bash(sed:*)" "Bash(echo:*)" "Bash(touch:*)" \
      "Bash(cd:*)" "Bash(printf:*)" "Bash(tr:*)" "Bash(awk:*)" "Bash(basename:*)" "Bash(dirname:*)" "Bash(stat:*)" "Bash(diff:*)" "Bash(test:*)" "Bash(uniq:*)" \
      "Bash(git log:*)" "Bash(git show:*)" "Bash(git diff:*)" "Bash(git status:*)" "Bash(git branch:*)" \
      "Bash(git -C:*)" "Bash(python3:*)" "Bash($PY:*)" \
    --disallowedTools "Bash(git push:*)" "Bash(git -C * push:*)" "Bash(git -C * push *)" \
      "Bash(git commit:*)" "Bash(git -C * commit:*)" "Bash(git -C * commit *)" "Bash(git pull:*)" \
      "Bash(git -C * pull:*)" "Bash(git -C * pull *)" "Bash(git fetch:*)" "Bash(git -C * fetch:*)" \
      "Bash(git -C * fetch *)" "Bash(git reset:*)" "Bash(git -C * reset:*)" "Bash(git -C * reset *)" \
      "Bash(git checkout:*)" "Bash(git -C * checkout:*)" "Bash(git -C * checkout *)" \
      "Bash(git switch:*)" "Bash(git -C * switch:*)" "Bash(git -C * switch *)" "Bash(git rebase:*)" \
      "Bash(git -C * rebase:*)" "Bash(git -C * rebase *)" "Bash(git merge:*)" \
      "Bash(git -C * merge:*)" "Bash(git -C * merge *)" "Bash(git remote:*)" \
      "Bash(git -C * remote:*)" "Bash(git -C * remote *)" "Bash(git config:*)" \
      "Bash(git -C * config:*)" "Bash(git -C * config *)" "Bash(git clean:*)" \
      "Bash(git -C * clean:*)" "Bash(git -C * clean *)" "Bash(git add:*)" "Bash(git -C * add:*)" \
      "Bash(git -C * add *)" "Bash(rm:*)" "Bash(curl:*)" "Bash(wget:*)" \
    < /dev/null > "$HOME_DIR/logs/roundup-$DAY.json" 2>> "$LOG"
  STATUS=$?
  say "claude exited with status $STATUS"
  "$PY" - "$DAY" >> "$LOG" 2>&1 <<'PYEOF'
import json, sys, os
day = sys.argv[1]
try:
    d = json.load(open(f"logs/roundup-{day}.json"))
except Exception as e:
    print("could not read the run record:", e); sys.exit(0)
u = d.get("usage") or {}
tot = sum(u.get(k, 0) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
den = [x.get("tool_name") for x in d.get("permission_denials", [])]
line = (f"| {day} | {'error' if d.get('is_error') else 'ok'} | {d.get('num_turns')} | {u.get('input_tokens',0):,} | "
        f"{u.get('output_tokens',0):,} | {u.get('cache_read_input_tokens',0):,} | {tot:,} | "
        f"{', '.join(sorted((d.get('modelUsage') or {}).keys()))} | {len(den)} |\n")
p = "roundups/run_log.md"
if not os.path.exists(p):
    open(p, "w").write("# Nightly run log\n\nWhat the whole unattended session used, as Claude Code reported it. Unlike COST.md this includes the orchestrating session.\n\n"
                       "| Date | Result | Turns | Input | Output | Cache read | All tokens | Models | Permissions denied |\n|---|---|---|---|---|---|---|---|---|\n")
open(p, "a").write(line)
print("run:", line.strip()); print("denied:", den)
PYEOF
fi

# 3. Publish the roundup if one was written. (Day pages were retired by the user on 2026-12-11.)
publish() {
  cd "$NOTES" || return 1
  [ "$(git branch --show-current)" = "main" ] || { say "daily-notes is not on main; not publishing"; return 1; }
  [ -z "$(git status --porcelain)" ] || { say "daily-notes has uncommitted changes; not publishing"; return 1; }
  git pull --ff-only >> "$LOG" 2>&1 || { say "could not pull daily-notes; not publishing"; return 1; }
  mkdir -p roundups
  local made=0
  if [ -f "$HOME_DIR/roundups/$DAY.md" ] && [ ! -e "roundups/$DAY.md" ]; then
    cp "$HOME_DIR/roundups/$DAY.md" "roundups/$DAY.md"; git add "roundups/$DAY.md"; made=1
  fi
  [ "$made" = 1 ] || { say "nothing new to publish"; return 0; }
  if [ "$DRY" = 1 ]; then say "dry run: would commit $(git diff --cached --name-only | tr '\n' ' ')"; git reset -q; git clean -fdq roundups 2>/dev/null; return 0; fi
  git commit -q -m "Co-scientist roundup for $DAY" -m "Co-Authored-By: Claude <noreply@anthropic.com>" || return 1
  if ! git push >> "$LOG" 2>&1; then
    git pull --rebase >> "$LOG" 2>&1 && git push >> "$LOG" 2>&1 || { say "PUSH FAILED; the commit is left in the clone"; return 1; }
  fi
  say "published: $(git log -1 --format='%h %s')"
}
publish

# 4. Quick analyses the user approved in an earlier roundup (SKILL.md, "Quick analyses"), each in its own
#    unattended session that may run code only through tools/card_exec.sh. Off unless analyses.enabled is true.
run_cards() {
  cd "$HOME_DIR" || return 1
  local on max n=0 f d id
  on=$("$PY" -c 'import yaml;print(bool((yaml.safe_load(open("watch.yaml")).get("analyses") or {}).get("enabled")))')
  [ "$on" = True ] || return 0
  max=$("$PY" -c 'import yaml;print((yaml.safe_load(open("watch.yaml")).get("analyses") or {}).get("max_runs_per_night", 2))')
  for f in analyses/*/APPROVED; do
    [ -e "$f" ] || continue
    d=$(dirname "$f"); id=$(basename "$d")
    [ -e "$d/result.md" ] && continue
    [ "$n" -lt "$max" ] || { say "card $id left for another night (max_runs_per_night)"; continue; }
    n=$((n+1))
    if [ "$DRY" = 1 ]; then say "dry run: would run card $id"; continue; fi
    say "running card $id"
    timeout 4h claude -p "/coscientist run $id

This is an unattended run started by tools/run_roundup.sh after the nightly roundup. Nobody is present to answer questions.
- Run analysis code only through tools/card_exec.sh. Do not commit, push, pull or ask anything.
- If something blocks you, write what it was to analyses/$id/BLOCKED.md and stop. Do not work around a denied permission." \
      ${MODEL:+--model "$MODEL"} --permission-mode dontAsk --output-format json \
      --allowedTools Read Write Edit Agent Skill ToolSearch WebFetch WebSearch mcp__literature mcp__evidence \
        "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(wc:*)" "Bash(grep:*)" "Bash(find:*)" "Bash(mkdir:*)" \
        "Bash($HOME_DIR/tools/card_exec.sh:*)" "Bash(tools/card_exec.sh:*)" \
      > "logs/card-$id-$DAY.json" 2>> "$LOG" || say "card $id: claude exited with an error; see logs/card-$id-$DAY.json"
  done
}
run_cards
say "done"
