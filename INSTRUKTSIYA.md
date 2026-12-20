# Пошаговая инструкция: от нуля до работающего бота

## Что понадобится

- Компьютер (Windows, macOS или Linux).
- Банковская карта (только для проверки в Oracle Cloud, деньги не списываются).
- **Telegram Premium** — без него нельзя подключить бота через
  «Telegram Business → Чат-боты». Это касается и вас, и **каждого
  пользователя** вашего бота.

---

## Шаг 1. Скачайте архив с ботом

Скачайте `tg-anti-delete.zip` и распакуйте, например в папку «Загрузки».

---

## Шаг 2. Создайте бота в @BotFather

1. Откройте в Telegram **@BotFather** → **Start**.
2. Отправьте `/newbot`.
3. Введите **имя** бота (любое, например `Anti Delete`).
4. Введите **username** — должен заканчиваться на `bot`, например
   `my_antidelete_bot`.
5. BotFather пришлёт **токен** вида `7123456789:AAH...`. Скопируйте его и
   никому не показывайте.
6. Откройте настройки бота: `/mybots` → ваш бот → **Bot Settings**
   (Mode Settings):
   - **Secretary Mode** — **включить** (в старых версиях называлось
     Business Mode). Без этого бота нельзя подключить к чатам.
   - **Allow Groups** — выключить (бот работает только с личными чатами).
   - **Restrict bot usage** — **не включать**, иначе новые люди не смогут
     подать заявку.

---

## Шаг 3. Узнайте свой Telegram ID

Откройте **@userinfobot** → **Start**. Он пришлёт число, например
`123456789`. Это ваш ID администратора.

---

## Шаг 4. Зарегистрируйтесь в Oracle Cloud

1. Откройте https://www.oracle.com/cloud/free/ → **Start for free**.
2. Заполните почту, страну, имя.
3. **Home Region** выберите ближайший (например, Frankfurt). Поменять его
   потом **нельзя**.
4. Привяжите карту (спишут и вернут небольшую сумму для проверки).
5. Дождитесь письма о готовности аккаунта.

---

## Шаг 5. Создайте сервер

Войдите в https://cloud.oracle.com → меню **☰** → **Compute** →
**Instances** → **Create instance**.

1. **Name:** `tg-bot`.
2. **Image and shape** → **Edit**:
   - **Change image** → **Ubuntu** → **Canonical Ubuntu 24.04** → Select.
   - **Change shape** → **Ampere** → `VM.Standard.A1.Flex`, 1 OCPU, 6 GB.
     Если ошибка *Out of capacity* — выберите **Specialty and previous
     generation** → `VM.Standard.E2.1.Micro`.
3. **Networking:** *Create new virtual cloud network*, *Create new public
   subnet*, включено **Assign a public IPv4 address**.
4. **Add SSH keys:** **Generate a key pair for me** → **Save private key**.
   Файл `ssh-key-....key` сохранится в «Загрузки». **Не теряйте его.**
5. Нажмите **Create**.

Через 1–2 минуты статус станет **Running**. Скопируйте **Public IP
address** (например, `130.61.12.34`).

---

## Шаг 6. Подключитесь к серверу

### Windows

Откройте **PowerShell** (Пуск → «PowerShell»):

```powershell
cd $HOME\Downloads
Rename-Item (Get-ChildItem ssh-key-*.key | Select-Object -First 1) oracle.key
icacls .\oracle.key /inheritance:r
icacls .\oracle.key /grant:r "$($env:USERNAME):(R)"
ssh -i .\oracle.key ubuntu@ВАШ_IP
```

### macOS / Linux

Откройте **Терминал**:

```bash
cd ~/Downloads
mv ssh-key-*.key oracle.key
chmod 600 oracle.key
ssh -i oracle.key ubuntu@ВАШ_IP
```

На вопрос `Are you sure you want to continue connecting?` напишите `yes`.
Если видите `ubuntu@tg-bot:~$` — вы на сервере. Чтобы выйти: `exit`.

---

## Шаг 7. Загрузите бота на сервер

Откройте **второе** окно PowerShell/Терминала (на своём компьютере) и
выполните:

```bash
cd ~/Downloads                     # Windows: cd $HOME\Downloads
scp -i oracle.key tg-anti-delete.zip ubuntu@ВАШ_IP:~
```

Затем в окне, где вы подключены к серверу:

```bash
sudo apt-get update && sudo apt-get install -y unzip
unzip tg-anti-delete.zip
cd tg-anti-delete
```

---

## Шаг 8. Впишите настройки

На сервере:

```bash
nano .env
```

Вставьте (правой кнопкой мыши) и замените значения на свои:

```
BOT_TOKEN=7123456789:AAH-ваш-токен
ADMIN_ID=123456789
LANGUAGE=ru
PRICE_STARS=0
TRIAL_DAYS=7
SUPPORT_CONTACT=@ваш_ник
```

- `LANGUAGE=uz` — уведомления на узбекском.
- `PRICE_STARS=0` — пока бесплатно. Платную подписку включите позже (шаг 12).

Сохранить: **Ctrl+O**, **Enter**. Выйти: **Ctrl+X**.

---

## Шаг 9. Запустите бота

```bash
sudo timedatectl set-timezone Asia/Tashkent
bash deploy.sh
```

Должно появиться: **✅ Бот запущен и будет сам стартовать после
перезагрузки сервера.** Теперь окно можно закрыть — бот работает сам.

Если появилось **❌** — скопируйте текст ошибки и пришлите мне.

---

## Шаг 10. Подключите бота к своему Telegram

1. Откройте своего бота → **Start**. Он ответит инструкцией и строкой
   «👑 Вы администратор».
2. **Настройки → Telegram Business → Чат-боты** (Chatbots).
3. Введите `@username_вашего_бота` → **Добавить**.
4. Доступ: **Все личные чаты** (All 1-to-1 chats) → сохранить.
5. Бот напишет: **✅ Бот подключён.**

**Проверка:** попросите друга написать вам сообщение, потом изменить его и
удалить. Бот пришлёт оба уведомления.

---

## Шаг 11. Повседневное управление

**В Telegram (у админа):**

| Команда | Что делает |
|---|---|
| `/admin` | Панель: версия бота, кнопки **👥 Пользователи** и **🔄 Обновить бота** |
| `/users` | Список пользователей и заявок с кнопками |
| `/update` | Сразу проверить GitHub и обновить бота |
| `/give ID ДНИ` | Выдать доступ на любое число дней, например `/give 123456789 45` |
| `/status` | Ваш статус |

Новые пользователи приходят вам заявкой с кнопками **✅ Принять /
❌ Отклонить**.

**На сервере** (подключиться — шаг 6, затем `cd tg-anti-delete`):

| Команда | Что делает |
|---|---|
| `journalctl -u tg-anti-delete -f` | Логи в реальном времени (выход Ctrl+C) |
| `sudo systemctl restart tg-anti-delete` | Перезапуск (после правки `.env`) |
| `sudo systemctl stop tg-anti-delete` | Остановить |
| `nano .env` | Изменить настройки |

**Копия базы** (на своём компьютере):

```bash
scp -i oracle.key ubuntu@ВАШ_IP:~/tg-anti-delete/data/business.db .
```

**Обновление бота** (если я пришлю новую версию): загрузите новый архив
(шаг 7), затем на сервере:

```bash
cd ~ && unzip -o tg-anti-delete.zip && cd tg-anti-delete && bash deploy.sh
```

Файл `.env` и база при этом сохраняются.

---

## Шаг 12. Включите платную подписку (когда будете готовы)

1. На сервере: `nano .env` → `PRICE_STARS=100` (цена за месяц в Stars).
2. `sudo systemctl restart tg-anti-delete`.

Дальше: новые пользователи после одобрения получают 7 дней бесплатно, потом
бот сам предлагает оплатить подписку. Вам приходят уведомления об оплате.
В `/users` у каждого пользователя появится кнопка **📅 Выдать дни**: нажмите
её и выберите +7 / +30 / +90 / +365 дней или просто отправьте боту число
(например `45`). То же самое командой: `/give ID ДНИ`. Дни добавляются к
текущему сроку доступа.

---

## Шаг 13. Автообновление с GitHub

Когда код лежит в GitHub-репозитории, любое изменение в нём **сразу**
попадает на сервер (через GitHub Actions, обычно меньше минуты): сервер
скачивает его и перезапускает бота. Плюс раз в сутки запасная проверка. Вам в Telegram
придёт «🔄 Обновление бота» со списком изменений. Если новая версия сломана,
сервер сам вернёт прежнюю и сообщит об этом. `.env` и база не затрагиваются.

Настройка описана отдельно после создания репозитория (см. `GITHUB.md`, репозиторий Bekk-cap1/eyetele_bot).

## Если что-то не работает

| Проблема | Что делать |
|---|---|
| В Telegram нет раздела «Чат-боты» | Нужен Telegram Premium |
| «This bot doesn't support Secretary Mode yet» / бот не подключается | В @BotFather не включён Secretary Mode (шаг 2.6) |
| `Permission denied (publickey)` | Неверный путь к ключу или IP; на Windows повторите команды `icacls` |
| `Out of capacity` при создании сервера | Выберите `VM.Standard.E2.1.Micro` или попробуйте позже |
| Бот молчит | `journalctl -u tg-anti-delete -n 50` и пришлите вывод мне |
