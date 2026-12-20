#!/usr/bin/env bash
# Проверяет GitHub-репозиторий и, если есть новые изменения, обновляет бота.
# Запускается автоматически таймером (см. deploy.sh), можно и вручную: bash update.sh
# .env и папка data/ не трогаются (они в .gitignore).
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
SERVICE="tg-anti-delete"
cd "$APP_DIR"

log() { echo "[$(date '+%F %T')] $*"; }

# Не запускаем два обновления одновременно (GitHub Actions и суточный таймер)
exec 9>/tmp/tg-anti-delete-update.lock
if ! flock -n 9; then
    log "Обновление уже идёт — пропускаю."
    exit 0
fi

if [ ! -d .git ]; then
    log "Это не git-репозиторий — автообновление не настроено."
    exit 0
fi

BRANCH="$(git rev-parse --abbrev-ref HEAD)"
git fetch --quiet origin "$BRANCH"
OLD="$(git rev-parse HEAD)"
NEW="$(git rev-parse "origin/$BRANCH")"

if [ "$OLD" = "$NEW" ]; then
    log "Обновлений нет ($BRANCH @ ${OLD:0:7})."
    exit 0
fi

log "Найдено обновление: ${OLD:0:7} → ${NEW:0:7}"
OLD_REQ="$(sha1sum requirements.txt | cut -d' ' -f1)"
git reset --hard --quiet "$NEW"

rollback() {
    log "❌ $1 — откатываюсь на ${OLD:0:7}"
    mkdir -p data
    echo "❌ Обновление ${NEW:0:7} не установлено: $1. Бот работает на прежней версии ${OLD:0:7}." \
        > data/update_note.txt
    git reset --hard --quiet "$OLD"
    .venv/bin/pip install -q -r requirements.txt || true
    sudo systemctl restart "$SERVICE"
    exit 1
}

if [ "$(sha1sum requirements.txt | cut -d' ' -f1)" != "$OLD_REQ" ]; then
    log "Изменились зависимости — устанавливаю…"
    .venv/bin/pip install -q -r requirements.txt || rollback "Не удалось установить зависимости"
fi

.venv/bin/python -m py_compile business_bot.py || rollback "Ошибка в коде"

mkdir -p data
{ echo "✅ Установлена версия ${NEW:0:7}:"; git log --format='• %s' "$OLD..$NEW" | head -n 20; } \
    > data/update_note.txt

sudo systemctl restart "$SERVICE"
sleep 10
systemctl is-active --quiet "$SERVICE" || rollback "Бот не запустился после обновления"

log "✅ Обновлено до ${NEW:0:7}"
