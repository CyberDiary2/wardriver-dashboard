#!/bin/bash
# wardriver dashboard — pull new sessions from pi, update db, open dashboard

set -e
cd "$(dirname "$0")"

GREEN="\e[32m"; YELLOW="\e[33m"; RESET="\e[0m"
log()  { echo -e "${GREEN}==>${RESET} $1"; }
warn() { echo -e "${YELLOW}-->${RESET} $1"; }

# kill any existing dashboard instance
if pgrep -f "python3 app.py" > /dev/null 2>&1; then
    warn "stopping existing dashboard..."
    pkill -f "python3 app.py" || true
    sleep 1
fi

# pull new sessions from pi and import into db
log "checking for new wardrive sessions on pi..."
if python3 import.py; then
    log "database updated"
else
    warn "pi unreachable or no new sessions — using existing data"
fi

# start dashboard
log "starting dashboard at http://localhost:5050"
python3 app.py &
APP_PID=$!

# wait for it to come up
for i in $(seq 1 10); do
    if curl -s http://localhost:5050/ > /dev/null 2>&1; then
        break
    fi
    sleep 0.5
done

log "opening browser..."
xdg-open http://localhost:5050 2>/dev/null || true

echo ""
echo "  dashboard: http://localhost:5050"
echo "  press ctrl+c to stop"
echo ""

# keep running until ctrl+c
trap "echo ''; log 'stopping...'; kill $APP_PID 2>/dev/null; exit 0" INT TERM
wait $APP_PID
