#!/usr/bin/env bash
# Установка бота на сервер Ubuntu (Oracle Cloud и любой другой VPS).
# Запуск:  bash deploy.sh                 (business_bot.py — по умолчанию)
#          bash deploy.sh bot.py          (вариант userbot)
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
SCRIPT="${1:-business_bot.py}"
SERVICE="tg-anti-delete"

cd "$APP_DIR"

if [ ! -f .env ]; then
    cp .env.example .env
    echo "Создан файл .env. Впишите в него BOT_TOKEN:"
    echo "    nano $APP_DIR/.env"
    echo "Потом запустите этот скрипт ещё раз."
    exit 1
fi
if [ "$SCRIPT" = "business_bot.py" ] && grep -q '^BOT_TOKEN=123456789:AA' .env; then
    echo "В .env всё ещё пример токена. Впишите настоящий токен от @BotFather."
    exit 1
fi

echo "==> Устанавливаю Python…"
sudo apt-get update -y -qq
sudo apt-get install -y -qq python3 python3-venv

echo "==> Устанавливаю зависимости…"
rm -rf .venv
python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

echo "==> Настраиваю автозапуск…"
sudo tee "/etc/systemd/system/$SERVICE.service" >/dev/null <<EOF
[Unit]
Description=Telegram anti-delete bot
After=network-online.target
Wants=network-online.target

[Service]
User=$(whoami)
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/python $SCRIPT
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# Автообновление с GitHub (только если папка — клон git-репозитория)
UPDATE_EVERY="${UPDATE_EVERY:-1d}"   # запасная проверка (основное — мгновенно через GitHub Actions)
if [ -d .git ]; then
    echo "==> Настраиваю автообновление с GitHub (каждые $UPDATE_EVERY)…"
    chmod +x update.sh
    sudo tee "/etc/systemd/system/$SERVICE-update.service" >/dev/null <<EOF
[Unit]
Description=Update Telegram anti-delete bot from GitHub
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=$(whoami)
WorkingDirectory=$APP_DIR
ExecStart=/bin/bash $APP_DIR/update.sh
EOF
    sudo tee "/etc/systemd/system/$SERVICE-update.timer" >/dev/null <<EOF
[Unit]
Description=Check GitHub for bot updates every $UPDATE_EVERY

[Timer]
OnBootSec=5min
OnUnitActiveSec=$UPDATE_EVERY
Persistent=true

[Install]
WantedBy=timers.target
EOF
fi

sudo systemctl daemon-reload
sudo systemctl enable "$SERVICE" >/dev/null 2>&1
if [ -d .git ]; then
    sudo systemctl enable --now "$SERVICE-update.timer" >/dev/null 2>&1
fi
sudo systemctl restart "$SERVICE"
sleep 5

if systemctl is-active --quiet "$SERVICE"; then
    echo "✅ Бот запущен и будет сам стартовать после перезагрузки сервера."
    echo "   Логи:        journalctl -u $SERVICE -f"
    echo "   Перезапуск:  sudo systemctl restart $SERVICE"
    if [ -d .git ]; then
        echo "   Автообновление: каждые $UPDATE_EVERY. Проверить сейчас: bash update.sh"
        echo "   Журнал обновлений: journalctl -u $SERVICE-update -n 30"
    fi
else
    echo "❌ Бот не запустился. Последние строки лога:"
    sudo journalctl -u "$SERVICE" -n 30 --no-pager
    exit 1
fi
