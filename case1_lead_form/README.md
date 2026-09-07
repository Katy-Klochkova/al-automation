# Кейс 1: Заявка с сайта → Telegram + Google Sheets

## Что делает

Клиент заполняет HTML-форму на сайте → Make получает данные через Webhook → отправляет уведомление владельцу в Telegram + пишет строку в Google Sheets.

## Архитектура

```
HTML-форма
   ↓ (POST JSON)
Make Webhook (Custom webhook)
   ↓
Telegram Bot (Send a Text Message)
   ↓
Google Sheets (Add a Row)
```

## Файлы

- `lead_form.html` — HTML-форма для приёма заявок (перед публикацией подставь свой `WEBHOOK_URL`)
- Make сценарий хранится в облаке Make, доступ через https://make.com

## Как воспроизвести с нуля

1. **Создать Google Sheets:**
   - Открыть https://sheets.google.com
   - Создать таблицу, например `Leads`
   - В первой строке: `Дата | Имя | Телефон | Email | Сообщение`

2. **Создать Telegram-бота:**
   - Открыть @BotFather в Telegram
   - `/newbot`, придумать имя и username
   - Скопировать токен
   - Найти бота по username, нажать Start
   - Узнать свой chat_id через @userinfobot

3. **Собрать сценарий в Make:**
   - Create a new scenario
   - Добавить модуль Webhooks → Custom webhook, имя `lead-form`, скопировать URL
   - Добавить модуль Telegram Bot → Send a Text Message
     - Connection: вставить токен бота
     - Chat ID: твой chat_id
     - Text: `Новая заявка! Имя: {{2.name}} Телефон: {{2.phone}} ...`
   - Добавить модуль Google Sheets → Add a Row
     - Подключить Google-аккаунт (ВАЖНО: разрешить все scopes)
     - Search by path → My Drive → таблица → лист
     - Колонки: Дата → `{{now}}`, Имя → `{{2.name}}`, и т.д.
   - Сохранить и включить

4. **Создать HTML-форму:**
   - Скопировать `lead_form.html` к себе
   - В скрипте заменить `WEBHOOK_URL` на URL своего webhook из Make
   - Открыть в браузере, заполнить, отправить

Важно: URL webhook — это секрет. Не публикуй его в открытых репозиториях и чатах: любой, кто его знает, может слать фейковые заявки в твой Telegram.

## Частые ошибки

- **`Request had insufficient authentication scopes (Status Code: 403)`** в Google Sheets — нужно переподключить Google-аккаунт в Make с полным доступом. Или удалить доступ в https://myaccount.google.com/permissions и подключить заново.

- **`Модуль X ссылается на несуществующий модуль [ID модуля 1]`** — в Telegram/Sheets используется `{{1.name}}`, а модуль Webhook у тебя под номером 2. Заменить все `1` на `2` в формулах.

- **`Webhook: Value must not be empty`** — в настройках модуля Webhook не выбран конкретный webhook. Кликнуть на модуль, в поле "Webhook" выбрать `lead-form` из списка.

- **`Идентификатор чата: Значение не должно быть пустым`** в Telegram — не вписан Chat ID. Вписать свой chat_id вручную.

- **`Shared Drive: Value must not be empty`** в Google Sheets — в настройках модуля выбрать `My Drive` явно.