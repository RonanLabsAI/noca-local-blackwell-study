#!/usr/bin/env bash
set -euo pipefail

export HOME=/home/nocauser
export USER=nocauser
export DISPLAY=:1
export SCREEN_RES="${SCREEN_RES:-1280x800x24}"
export XAUTHORITY=/home/nocauser/.Xauthority

CRED_DIR="${NOCA_CRED_DIR:-/opt/noca-creds}"
mkdir -p "$CRED_DIR" /opt/noca-controllers/logs "$HOME/.noca-browsers/profile/default"

# Generate self-signed TLS cert and bearer token if not mounted
if [ ! -f "$CRED_DIR/tls.crt" ] || [ ! -f "$CRED_DIR/tls.key" ]; then
    openssl req -x509 -newkey rsa:2048 -nodes \
        -keyout "$CRED_DIR/tls.key" \
        -out "$CRED_DIR/tls.crt" \
        -days 30 \
        -subj "/CN=localhost" \
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" 2>/dev/null
    chmod 600 "$CRED_DIR/tls.key"
fi
if [ ! -f "$CRED_DIR/token" ]; then
    if [ -n "${NOCA_BEARER_TOKEN:-}" ]; then
        printf '%s' "$NOCA_BEARER_TOKEN" > "$CRED_DIR/token"
    else
        openssl rand -hex 24 > "$CRED_DIR/token"
    fi
    chmod 600 "$CRED_DIR/token"
fi

# Start virtual X11 display
touch "$XAUTHORITY"
Xvfb :1 -screen 0 "$SCREEN_RES" -ac +extension GLX +render -noreset >/opt/noca-controllers/logs/xvfb.log 2>&1 &
for _ in $(seq 1 30); do
    if xdpyinfo -display :1 >/dev/null 2>&1; then break; fi
    sleep 0.2
done

# Start isolated D-Bus session + AT-SPI + Xfce window manager
eval "$(dbus-launch --sh-syntax)"
export DBUS_SESSION_BUS_ADDRESS
export NO_AT_BRIDGE=0
export GTK_MODULES=gail:atk-bridge
export QT_ACCESSIBILITY=1

/usr/libexec/at-spi-bus-launcher --launch-immediately >/opt/noca-controllers/logs/atspi.log 2>&1 &
xfwm4 --compositor=off >/opt/noca-controllers/logs/xfwm4.log 2>&1 &
xfce4-panel >/opt/noca-controllers/logs/panel.log 2>&1 &
sleep 1

# Start persistent Google Chrome with CDP enabled (sandbox disabled for Docker)
export CDP_PORT="${CDP_PORT:-35427}"
export BROWSER_EXECUTABLE_PATH=/usr/bin/google-chrome-stable
export BROWSER_CDP_URL="http://127.0.0.1:${CDP_PORT}"
export BROWSER_USER_DATA_DIR="$HOME/.noca-browsers/profile/default"

/usr/bin/google-chrome-stable \
    --no-sandbox \
    --disable-dev-shm-usage \
    --disable-gpu \
    --no-first-run \
    --no-default-browser-check \
    --disable-background-networking \
    --disable-sync \
    --window-size=1280,800 \
    --remote-debugging-port="$CDP_PORT" \
    --user-data-dir="$BROWSER_USER_DATA_DIR" \
    about:blank >/opt/noca-controllers/logs/chrome.log 2>&1 &

for _ in $(seq 1 40); do
    if curl -fsS "http://127.0.0.1:${CDP_PORT}/json/version" >/dev/null 2>&1; then break; fi
    sleep 0.25
done

# Launch official NVIDIA NOCA v0.0.1 controllers (standalone TLS + bearer token)
export NOCA_SERVICE_TLS_CERT_FILE="$CRED_DIR/tls.crt"
export NOCA_SERVICE_TLS_KEY_FILE="$CRED_DIR/tls.key"
export NOCA_SERVICE_AUTH_TOKEN_FILE="$CRED_DIR/token"
export COMPUTER_INTERACTION_PORT=8000
export VISUAL_STATE_TTL_MS="${VISUAL_STATE_TTL_MS:-30000}"
export SEMANTIC_STATE_TTL_MS="${SEMANTIC_STATE_TTL_MS:-30000}"

/opt/noca-controllers/computer_controller >/opt/noca-controllers/logs/computer.log 2>&1 &
/opt/noca-controllers/browser_controller  >/opt/noca-controllers/logs/browser.log 2>&1 &
/opt/noca-controllers/terminal_controller >/opt/noca-controllers/logs/terminal.log 2>&1 &

# Wait for all three controllers to listen
for port in 8000 8001 8002; do
    for _ in $(seq 1 60); do
        if curl -kfsS "https://127.0.0.1:${port}/docs" >/dev/null 2>&1 || curl -k -s "https://127.0.0.1:${port}/health" >/dev/null 2>&1; then
            echo "READY port=${port}"
            break
        fi
        sleep 0.5
    done
done

echo "NOCA_TARGET_READY"
wait
