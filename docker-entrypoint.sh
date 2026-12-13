#!/usr/bin/env bash
set -e

# ==============================================================================
# Sentinel Panel - Docker Privilege Dropping & Permission Normalization
# ==============================================================================

# 1. Normalize permissions on host-mounted volumes
# Automatically adjusts ownership and permissions so appuser (UID 1000) has full read/write access
for dir in "/app/config" "/app/bin" "/app/backups" "/app/frontend/decoy" "/app/frontend/themes"; do
    if [ -d "$dir" ]; then
        chown -R appuser:appuser "$dir" 2>/dev/null || true
        chmod -R 775 "$dir" 2>/dev/null || true
    fi
done

# Ensure binary directory has executable and readable permissions for appuser
if [ -d "/app/bin" ]; then
    chown -R appuser:appuser /app/bin 2>/dev/null || true
    chmod -R 755 /app/bin 2>/dev/null || true
fi

# Ensure socket directory allows restricted IPC communication with host agent
if [ -d "/var/run/sentinel" ]; then
    chown -R root:appuser /var/run/sentinel 2>/dev/null || chown -R appuser:appuser /var/run/sentinel 2>/dev/null || true
    chmod 750 /var/run/sentinel 2>/dev/null || true
    if [ -e "/var/run/sentinel/.agent_token" ]; then
        chmod 640 /var/run/sentinel/.agent_token 2>/dev/null || true
    fi
    if [ -e "/var/run/sentinel/agent.sock" ]; then
        chmod 660 /var/run/sentinel/agent.sock 2>/dev/null || true
    fi
fi

if [ -f "/app/config/.env" ]; then
    chown appuser:appuser "/app/config/.env" 2>/dev/null || true
    chmod 660 "/app/config/.env" 2>/dev/null || true
fi

# Ensure app directory permissions
chown -R appuser:appuser /app/updater 2>/dev/null || true

# 2. Grant capabilities to Python interpreter for network binding (<1024 ports like 80/443) and raw sockets
sysctl -w net.ipv4.ip_unprivileged_port_start=0 2>/dev/null || true
echo 0 > /proc/sys/net/ipv4/ip_unprivileged_port_start 2>/dev/null || true

PY_CAP_OK=0
PRIMARY_PY="$(command -v python 2>/dev/null || command -v python3 2>/dev/null || echo "/app/.venv/bin/python")"
PRIMARY_PY_REAL="$(readlink -f "$PRIMARY_PY" 2>/dev/null || echo "$PRIMARY_PY")"
for py_path in "/app/.venv/bin/python" "$(command -v python3 2>/dev/null)" "$(command -v python 2>/dev/null)"; do
    if [ -n "$py_path" ] && [ -e "$py_path" ]; then
        REAL_PY="$(readlink -f "$py_path" 2>/dev/null || echo "$py_path")"
        # Security: only apply file capabilities to regular, non-symlink binaries owned by root (UID 0).
        if [ -f "$REAL_PY" ] && [ ! -L "$REAL_PY" ] && [ "$(stat -c '%u' "$REAL_PY" 2>/dev/null || echo 1)" = "0" ] && command -v setcap >/dev/null 2>&1; then
            if setcap 'cap_net_bind_service,cap_net_admin=+ep' "$REAL_PY" 2>/dev/null; then
                if [ "$REAL_PY" = "$PRIMARY_PY_REAL" ]; then
                    PY_CAP_OK=1
                fi
            fi
        fi
    fi
done

# Also grant capabilities to allowlisted proxy core binaries strictly inside /app/bin if present
if [ -d "/app/bin" ] && command -v setcap >/dev/null 2>&1; then
    CANON_BIN_DIR="$(readlink -f "/app/bin" 2>/dev/null || echo "/app/bin")"
    for bin_file in "$CANON_BIN_DIR"/sing-box "$CANON_BIN_DIR"/sing-box-* "$CANON_BIN_DIR"/singbox "$CANON_BIN_DIR"/singbox-* \
                    "$CANON_BIN_DIR"/xray "$CANON_BIN_DIR"/xray-* \
                    "$CANON_BIN_DIR"/hysteria "$CANON_BIN_DIR"/hysteria-* "$CANON_BIN_DIR"/hysteria2 "$CANON_BIN_DIR"/hysteria2-* \
                    "$CANON_BIN_DIR"/sentinel-core "$CANON_BIN_DIR"/sentinel-core-*; do
        [ -e "$bin_file" ] || continue
        case "${bin_file##*/}" in
            *.json|*.log|*.txt|*.md|*.tmp|*.dat|*.srs|*.crt|*.key|*.gz|*.zip|*.tar|*.db|*.sqlite|*.so|*.so.*|*.h|*.dll|*.exe|*.cmd|*.ps1|*.vbs|*.sni)
                continue
                ;;
        esac
        REAL_BIN="$(readlink -f "$bin_file" 2>/dev/null || echo "")"
        case "$REAL_BIN" in
            "$CANON_BIN_DIR"/*)
                if [ -f "$REAL_BIN" ] && [ ! -L "$REAL_BIN" ]; then
                    setcap 'cap_net_bind_service,cap_net_admin=+ep' "$REAL_BIN" 2>/dev/null || true
                fi
                ;;
        esac
    done
fi

# Grant CAP_NET_RAW to system ping utility so unprivileged appuser can send ICMP probes
if command -v ping >/dev/null 2>&1 && command -v setcap >/dev/null 2>&1; then
    PING_BIN="$(readlink -f "$(command -v ping)")"
    if [ -f "$PING_BIN" ] && [ ! -L "$PING_BIN" ] && [ "$(stat -c '%u' "$PING_BIN" 2>/dev/null || echo 1)" = "0" ]; then
        setcap 'cap_net_raw=+ep' "$PING_BIN" 2>/dev/null || true
    fi
fi

# 3. Ensure spoofable forwarded proxy env overrides are cleared and drop root privileges
unset FORWARDED_ALLOW_IPS 2>/dev/null || true
if [ "$(id -u)" = "0" ]; then
    if [ "$PY_CAP_OK" -eq 1 ]; then
        exec gosu appuser "$@"
    fi
    # Fallback when file capabilities (setcap) are blocked by the host/LXC filesystem:
    # pass bounding-set capabilities via setpriv ambient caps (backend/main.py clears CapAmb on startup).
    if command -v setpriv >/dev/null 2>&1; then
        APP_UID="$(id -u appuser 2>/dev/null || echo 1000)"
        APP_GID="$(id -g appuser 2>/dev/null || echo 1000)"
        for cap_list in "+net_bind_service,+net_admin" "+net_bind_service"; do
            if setpriv --reuid="$APP_UID" --regid="$APP_GID" --init-groups --inh-caps="$cap_list" --ambient-caps="$cap_list" /bin/true 2>/dev/null; then
                exec setpriv --reuid="$APP_UID" --regid="$APP_GID" --init-groups --inh-caps="$cap_list" --ambient-caps="$cap_list" "$@"
            fi
        done
    fi
    echo "[docker-entrypoint] Warning: unable to preserve CAP_NET_BIND_SERVICE via setcap or setpriv; ports <1024 may fail to bind." >&2
    exec gosu appuser "$@"
fi

exec "$@"
