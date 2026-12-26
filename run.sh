#!/bin/sh
# Reel Maker server control script — start | stop | restart | status | logs
# Usage: ./run.sh start|stop|restart|status|logs [lines]
# POSIX sh (Android has no /usr/bin/env; /bin/sh works everywhere).
set -u

APP_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PID_FILE="$APP_DIR/.server.pid"
LOG_FILE="$APP_DIR/server.log"
PORT="${PORT:-8000}"
PYTHON="${PYTHON:-python3}"

cd "$APP_DIR" || exit 1

# Print PIDs of this project's "python app.py" processes (cwd == APP_DIR).
find_pids() {
  "$PYTHON" - "$APP_DIR" <<'PY'
import os, sys
app_dir = os.path.realpath(sys.argv[1])
me = os.getpid()
found = []
for pid in os.listdir('/proc'):
    if not pid.isdigit() or int(pid) == me:
        continue
    try:
        parts = [p.decode(errors='replace') for p in open(f'/proc/{pid}/cmdline', 'rb').read().split(b'\0') if p]
        cwd = os.path.realpath(f'/proc/{pid}/cwd')
    except Exception:
        continue
    if not parts or cwd != app_dir:
        continue
    base = os.path.basename(parts[0])
    if len(parts) > 1 and parts[1] == 'app.py' and (base.startswith('python') or base == 'python'):
        found.append(int(pid))
for pid in sorted(found):
    print(pid)
PY
}

health_check() {
  "$PYTHON" - "$PORT" <<'PY' 2>/dev/null
import json, sys, urllib.request
port = sys.argv[1] if len(sys.argv) > 1 else "8000"
try:
    data = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5).read())
    print("health:", json.dumps(data))
except Exception as e:
    print("health: FAILED -", e)
    sys.exit(1)
PY
}

do_start() {
  pids=$(find_pids || true)
  if [ -n "$pids" ]; then
    echo "Reel Maker already running (PID: $(echo "$pids" | tr '\n' ' '))."
    health_check || true
    return 0
  fi
  rm -f "$PID_FILE"
  setsid nohup "$PYTHON" app.py >> "$LOG_FILE" 2>&1 < /dev/null &
  pid=$!
  echo "$pid" > "$PID_FILE"
  sleep 2
  if kill -0 "$pid" 2>/dev/null; then
    echo "Reel Maker started (PID: $pid) → http://127.0.0.1:$PORT"
    health_check || true
    return 0
  fi
  echo "Start failed — server.log ke last lines:"
  tail -n 20 "$LOG_FILE" 2>/dev/null || true
  return 1
}

do_stop() {
  pids=$(find_pids || true)
  if [ -z "$pids" ]; then
    rm -f "$PID_FILE"
    echo "Reel Maker already stopped."
    return 0
  fi
  echo "Stopping Reel Maker (PID: $(echo "$pids" | tr '\n' ' '))..."
  for p in $pids; do
    kill "$p" 2>/dev/null || true
  done
  i=0
  while [ "$i" -lt 15 ]; do
    sleep 0.4
    pids=$(find_pids || true)
    [ -z "$pids" ] && break
    i=$((i + 1))
  done
  pids=$(find_pids || true)
  if [ -n "$pids" ]; then
    echo "Force killing leftover process(es): $(echo "$pids" | tr '\n' ' ')"
    for p in $pids; do
      kill -9 "$p" 2>/dev/null || true
    done
  fi
  rm -f "$PID_FILE"
  echo "Stopped."
}

do_status() {
  pids=$(find_pids || true)
  if [ -n "$pids" ]; then
    echo "Reel Maker is RUNNING (PID: $(echo "$pids" | tr '\n' ' ')) → http://127.0.0.1:$PORT"
  else
    echo "Reel Maker is NOT running. Start with: ./run.sh start"
  fi
  health_check || true
}

do_logs() {
  lines="${1:-60}"
  if [ -f "$LOG_FILE" ]; then
    tail -n "$lines" "$LOG_FILE"
  else
    echo "No log file yet ($LOG_FILE)."
  fi
}

case "${1:-start}" in
  start)   do_start ;;
  stop)    do_stop ;;
  restart) do_stop; do_start ;;
  status)  do_status ;;
  logs)    do_logs "${2:-60}" ;;
  *)
    echo "Usage: ./run.sh {start|stop|restart|status|logs [lines]}"
    exit 1
    ;;
esac
