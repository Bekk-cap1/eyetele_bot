# Автообновление бота из GitHub

Как это работает:

1. В репозиторий загружается новая версия кода (push в ветку `main`).
2. GitHub Actions сразу подключается к серверу и запускает `update.sh`.
3. Сервер скачивает изменения, проверяет код и перезапускает бота.
4. Вам в Telegram приходит «🔄 Обновление бота» со списком изменений.
   Если новая версия сломана — сервер вернёт прежнюю и напишет об этом.

На всякий случай сервер ещё раз в сутки сам проверяет репозиторий (если в
момент обновления он был выключен). `.env` и база не затрагиваются.

Нужно настроить **два ключа**:

- **Ключ А** — сервер читает код из GitHub (репозиторий приватный).
- **Ключ Б** — GitHub заходит на сервер, но может **только** запустить
  обновление, больше ничего.

Репозиторий: https://github.com/Bekk-cap1/eyetele_bot

---

## Шаг 1. Ключ А: сервер → GitHub

На сервере (подключитесь по SSH):

```bash
sudo apt-get install -y git
ssh-keygen -t ed25519 -f ~/.ssh/github_deploy -N "" -C "eyetele-server"
printf 'Host github.com\n  IdentityFile ~/.ssh/github_deploy\n  IdentitiesOnly yes\n' >> ~/.ssh/config
chmod 600 ~/.ssh/config
ssh-keyscan github.com >> ~/.ssh/known_hosts 2>/dev/null
cat ~/.ssh/github_deploy.pub
```

Скопируйте последнюю строку (начинается с `ssh-ed25519`).

На GitHub: репозиторий **Bekk-cap1/eyetele_bot** → **Settings** → **Deploy keys** →
**Add deploy key**:

- Title: `server`
- Key: вставьте строку
- **Allow write access** — НЕ ставить
- **Add key**

Проверка на сервере:

```bash
ssh -T git@github.com
```

Должно быть: `Hi Bekk-cap1/eyetele_bot! You've successfully authenticated…`

---

## Шаг 2. Превратите папку бота в копию репозитория

На сервере:

```bash
cd ~/tg-anti-delete
git init -b main --object-format=sha256   # репозиторий в формате SHA-256
git remote add origin git@github.com:Bekk-cap1/eyetele_bot.git
git fetch origin main
git reset --hard origin/main
git branch --set-upstream-to=origin/main main
bash deploy.sh
```

`.env` и папка `data` останутся на месте. В конце `deploy.sh` должна быть
строка «Автообновление: каждые 1d».

---

## Шаг 3. Ключ Б: GitHub → сервер

На сервере:

```bash
ssh-keygen -t ed25519 -f ~/actions_key -N "" -C "github-actions"
echo "command=\"bash $HOME/tg-anti-delete/update.sh\",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty $(cat ~/actions_key.pub)" >> ~/.ssh/authorized_keys
cat ~/actions_key
```

Скопируйте **весь** вывод последней команды, от строки
`-----BEGIN OPENSSH PRIVATE KEY-----` до `-----END OPENSSH PRIVATE KEY-----`
включительно.

На GitHub: **Settings** → **Secrets and variables** → **Actions** →
**New repository secret** — создайте два секрета:

| Name | Secret |
|---|---|
| `SERVER_SSH_KEY` | скопированный приватный ключ целиком |
| `SERVER_HOST` | `130.162.236.6` |

Затем удалите копию ключа с сервера (в GitHub он уже сохранён):

```bash
rm ~/actions_key ~/actions_key.pub
```

---

## Шаг 4. Проверка

На GitHub: **Actions** → **Deploy to server** → **Run workflow** → **Run
workflow**.

Через ~30 секунд должна появиться зелёная галочка ✅. В логе будет
«Обновлений нет» — это нормально, код уже свежий.

Готово. Дальше любое изменение в репозитории попадает на сервер само.

---

## Полезное

| Что | Как |
|---|---|
| Обновить вручную | в боте `/admin` → **🔄 Обновить бота** (или `/update`); на сервере `bash ~/tg-anti-delete/update.sh`; на GitHub **Run workflow** |
| Журнал обновлений на сервере | `journalctl -u tg-anti-delete-update -n 30` |
| Красный ❌ в Actions | откройте его — там видно, что пошло не так; бот при этом работает на прежней версии |
| Сменился IP сервера | обновите секрет `SERVER_HOST` |
