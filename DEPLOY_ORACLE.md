# Запуск бота на Oracle Cloud Free (бесплатно)

Нашему боту хватит самого маленького сервера. Входящие порты, домен и SSL
**не нужны**: бот сам ходит в Telegram за обновлениями.

## 1. Регистрация

1. Откройте https://www.oracle.com/cloud/free/ → **Start for free**.
2. Укажите почту, страну, имя.
3. **Home Region** (домашний регион) выбирайте внимательно: **поменять его потом
   нельзя**, и бесплатный сервер создаётся только в нём. Берите ближайший к вам
   (например, Frankfurt, Stockholm, Amsterdam).
4. Привяжите банковскую карту. Её нужна только для проверки: спишут и вернут
   небольшую сумму. Виртуальные и предоплаченные карты часто не принимают.
5. Дождитесь письма, что аккаунт готов (иногда до нескольких часов).

## 2. Создание сервера

**Меню ☰ → Compute → Instances → Create instance**

| Поле | Что выбрать |
|---|---|
| Name | `tg-bot` |
| Image | **Change image → Ubuntu → Canonical Ubuntu 24.04** |
| Shape | **Change shape** → *Ampere* → `VM.Standard.A1.Flex`, **1 OCPU, 6 GB**. Если пишет *Out of capacity* → *Specialty and previous generation* → `VM.Standard.E2.1.Micro` (1 GB — нашему боту хватает) |
| Networking | *Create new virtual cloud network* + *public subnet*, галочка **Assign a public IPv4 address** |
| Add SSH keys | **Generate a key pair for me → Save private key** (сохраните файл `.key`, без него на сервер не зайти!) |
| Boot volume | Оставить по умолчанию |

Везде должна стоять пометка **Always Free-eligible** — тогда платить не нужно.

Нажмите **Create**. Через 1–2 минуты статус станет *Running*. Скопируйте
**Public IP address**.

> **Out of host capacity** — в вашем регионе закончились бесплатные Ampere.
> Попробуйте другой *Availability domain*, повторите позже или выберите
> `E2.1.Micro`.

## 3. Подключение к серверу

**Windows (PowerShell), macOS, Linux:**

```bash
ssh -i путь/к/ssh-key.key ubuntu@ВАШ_IP
```

На macOS/Linux перед этим: `chmod 600 путь/к/ssh-key.key`.
С телефона можно через приложение **Termius** (импортируйте `.key`).

## 4. Загрузка бота

С вашего компьютера (не с сервера) скопируйте файлы:

```bash
scp -i путь/к/ssh-key.key business_bot.py bot.py storage.py requirements.txt \
    .env.example deploy.sh ubuntu@ВАШ_IP:~/tg-anti-delete/
```

(Если папки ещё нет: сначала на сервере `mkdir ~/tg-anti-delete`.)
Папки `.venv` и `data` **не копируйте**.

## 5. Установка и запуск

На сервере:

```bash
cd ~/tg-anti-delete
sudo timedatectl set-timezone Asia/Tashkent   # чтобы время в уведомлениях было ваше
bash deploy.sh          # создаст .env и попросит вписать токен
nano .env               # впишите BOT_TOKEN, ADMIN_ID и LANGUAGE, сохранить: Ctrl+O, Enter, Ctrl+X
bash deploy.sh          # установит всё и запустит бота
```

Готово: бот работает круглосуточно и сам перезапускается после сбоев и
перезагрузки сервера.

Полезные команды:

```bash
journalctl -u tg-anti-delete -f          # логи в реальном времени
sudo systemctl restart tg-anti-delete    # перезапуск (например, после правки .env)
sudo systemctl stop tg-anti-delete       # остановить
```

## 6. Важные моменты

- **Oracle может забрать «простаивающий» сервер.** Бесплатный сервер считается
  простаивающим, если 7 дней подряд загрузка процессора и сети ниже 20%
  (у Ampere — ещё и памяти). Наш бот очень лёгкий, так что риск есть.
  Официальный способ избежать этого — перевести аккаунт на **Pay As You Go**
  (Billing → Upgrade): бесплатные ресурсы остаются бесплатными, но тогда
  карта может быть списана, если вы создадите что-то платное. Если решите так
  сделать — включите **Budgets** с уведомлением, например при $1.
- **Делайте копию базы**: в `data/business.db` вся сохранённая переписка.
  Скачать к себе:
  `scp -i ssh-key.key ubuntu@ВАШ_IP:~/tg-anti-delete/data/business.db .`
- **Вариант `bot.py` (userbot)** — перед `bash deploy.sh bot.py` один раз
  запустите `.venv/bin/python bot.py` вручную и войдите по коду, чтобы
  создался файл сессии.
