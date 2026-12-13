#!/bin/bash

# Force system and python to output in UTF-8
export LANG=C.UTF-8
export LC_ALL=C.UTF-8
export PYTHONIOENCODING=utf-8

# Navigate to project root directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$SCRIPT_DIR" || exit 1

echo "[+] Проверка виртуального окружения Python..."
if [ ! -d ".venv" ]; then
    echo "[!] Создание виртуального окружения..."
    python3 -m venv .venv || python -m venv .venv
fi

echo "[+] Активация окружения и установка зависимостей..."
if [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
elif [ -f ".venv/Scripts/activate" ]; then
    source .venv/Scripts/activate
fi

pip install --upgrade pip 2>/dev/null || true
pip install -r requirements.txt

echo "[+] Загрузка актуального ядра Sentinel-Core (Go CLI + C-FFI)..."
if [ -f "$SCRIPT_DIR/installation/fetch_core.sh" ]; then
    FETCH_CORE_ARGS=("$SCRIPT_DIR/bin" --auto)
    if [ -f "$SCRIPT_DIR/VERSION" ] && grep -qiE '(beta|alpha|rc|dev|pre)' "$SCRIPT_DIR/VERSION" 2>/dev/null; then
        FETCH_CORE_ARGS+=(--beta)
    fi
    bash "$SCRIPT_DIR/installation/fetch_core.sh" "${FETCH_CORE_ARGS[@]}"
fi

echo "[+] Загрузка proxy-движков (Sing-box, Xray-core, Hysteria 2)..."
if [ -f "$SCRIPT_DIR/installation/fetch_proxy_core.sh" ]; then
    bash "$SCRIPT_DIR/installation/fetch_proxy_core.sh" "$SCRIPT_DIR/bin" --auto
fi

chmod +x "$SCRIPT_DIR/bin"/* 2>/dev/null || true

# Apply minimal network capabilities on Linux when running as root; warn clearly otherwise.
if [ "$(uname -s)" = "Linux" ]; then
    if [ "$EUID" -eq 0 ] && command -v setcap &>/dev/null; then
        CANON_BIN_DIR="$(readlink -f "$SCRIPT_DIR/bin" 2>/dev/null || echo "$SCRIPT_DIR/bin")"
        for bin_file in "$CANON_BIN_DIR"/sing-box "$CANON_BIN_DIR"/sing-box-* "$CANON_BIN_DIR"/xray "$CANON_BIN_DIR"/xray-* \
                        "$CANON_BIN_DIR"/hysteria "$CANON_BIN_DIR"/hysteria-* "$CANON_BIN_DIR"/sentinel-core "$CANON_BIN_DIR"/sentinel-core-*; do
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
        REAL_PY="$(readlink -f "$(command -v python 2>/dev/null || command -v python3 2>/dev/null)" 2>/dev/null || true)"
        if [ -n "$REAL_PY" ] && [ -f "$REAL_PY" ] && [ ! -L "$REAL_PY" ] && [ "$(stat -c '%u' "$REAL_PY" 2>/dev/null || echo 1)" = "0" ]; then
            setcap 'cap_net_bind_service,cap_net_admin=+ep' "$REAL_PY" 2>/dev/null || true
        fi
    elif [ "$EUID" -ne 0 ]; then
        UNPRIV_START="$(cat /proc/sys/net/ipv4/ip_unprivileged_port_start 2>/dev/null || echo 1024)"
        if [ "${UNPRIV_START:-1024}" -gt 443 ] && [ -f "$SCRIPT_DIR/bin/sing-box" ]; then
            if ! command -v getcap &>/dev/null || ! getcap "$SCRIPT_DIR/bin/sing-box" 2>/dev/null | grep -q "cap_net_bind_service"; then
                echo "[!] Примечание: запуск от обычного пользователя без root. Для портов < 1024 (например, 443/80) выполните:"
                echo "    sudo setcap 'cap_net_bind_service,cap_net_admin=+ep' '$SCRIPT_DIR/bin/sing-box' '$SCRIPT_DIR/bin/xray'"
            fi
        fi
    fi
fi

export PYTHONPATH="$SCRIPT_DIR:${PYTHONPATH:-}"

echo "[+] Настройка фоновой службы хост-агента Sentinel..."
if [ "$EUID" -eq 0 ]; then
    PANEL_PORT=$(grep -E "^PANEL_PORT=" "$SCRIPT_DIR/config/.env" 2>/dev/null | cut -d'=' -f2 | tr -d '\r\n ' || echo "2053")
    [ -z "$PANEL_PORT" ] && PANEL_PORT="2053"
    if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
        echo "[+] UFW active. Ensuring ports 80/tcp and ${PANEL_PORT}/tcp are allowed..."
        ufw allow 80/tcp comment "Let's Encrypt HTTP-01" 2>/dev/null || ufw allow 80/tcp 2>/dev/null || true
        ufw allow "${PANEL_PORT}/tcp" comment "Sentinel Panel" 2>/dev/null || ufw allow "${PANEL_PORT}/tcp" 2>/dev/null || true
        ufw reload 2>/dev/null || true
    elif command -v firewall-cmd >/dev/null 2>&1 && systemctl is-active --quiet firewalld 2>/dev/null; then
        echo "[+] firewalld active. Ensuring ports 80/tcp and ${PANEL_PORT}/tcp are allowed..."
        firewall-cmd --permanent --add-port=80/tcp 2>/dev/null || true
        firewall-cmd --permanent --add-port="${PANEL_PORT}/tcp" 2>/dev/null || true
        firewall-cmd --reload 2>/dev/null || true
    fi
fi

if [ "$EUID" -eq 0 ] && [ -f "$SCRIPT_DIR/host/sentinel-agent.service" ] && command -v systemctl &>/dev/null && [ -d "/etc/systemd/system" ]; then
    sed "s|/opt/sentinel-panel|$SCRIPT_DIR|g" "$SCRIPT_DIR/host/sentinel-agent.service" > /etc/systemd/system/sentinel-agent.service
    systemctl daemon-reload
    systemctl enable sentinel-agent
    systemctl restart sentinel-agent 2>/dev/null || true
elif [ -f "$SCRIPT_DIR/host/host_agent.py" ] && [ "$(uname -s)" = "Linux" ]; then
    mkdir -p /var/run/sentinel 2>/dev/null || true
    python "$SCRIPT_DIR/host/host_agent.py" >/dev/null 2>&1 &
fi

echo "[+] Запуск Sentinel Panel в фоновом режиме..."
python -m backend.main &
PANEL_PID=$!

echo "[+] Sentinel Panel запущена (PID: $PANEL_PID)."
echo "[+] Управление Telegram-ботом и ядрами осуществляется автоматически через Sentinel-Core."
echo "[+] Для остановки процесса используйте: kill $PANEL_PID"
