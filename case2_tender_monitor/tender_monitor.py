# -*- coding: utf-8 -*-
"""
AL automation / case2: мониторинг новых закупок по ключевым словам -> Telegram.

Источник данных: ГосПлан API v2 (v2test.gosplan.info — тестовый сервер, бесплатно,
без ключа; прод: v2.gosplan.info с API-ключом). Данные берутся из ЕИС (44-ФЗ, 223-ФЗ).

Запуск: python tender_monitor.py [--test]
  --test  отправить уведомление в Telegram даже если новых закупок нет
"""

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent

# Токены: переменные окружения либо файл .env рядом со скриптом
load_dotenv(ROOT / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
STATE_FILE = ROOT / "state.json"

# Ключевые слова по умолчанию, если в config.json keywords пустой
DEFAULT_KEYWORDS = ["подшипник", "насос"]


def http_json(url, params=None):
    if params:
        url = url + "?" + urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(
        url, headers={"User-Agent": "AL-automation-tender-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def http_json_retry(url, params=None, attempts=3):
    """Тестовый сервер ГосПлан иногда отдаёт таймаут/429 — повторяем запрос."""
    for n in range(attempts):
        try:
            return http_json(url, params)
        except Exception as e:
            if n == attempts - 1:
                raise
            print("  повтор %d из %d после ошибки: %s" % (n + 1, attempts - 1, e))
            time.sleep(5 * (n + 1))


def fetch(fz):
    """Возвращает объединённый список закупок. Классификаторы API принимает
    максимум по 5 кодов за запрос — разбиваем список на пачки."""
    base = CFG.get("api_base", "https://v2test.gosplan.info")
    codes = CFG.get("classifiers") or [None]
    out, seen = [], set()
    for i in range(0, len(codes), 5):
        params = {
            "published_forpast": CFG.get("published_forpast", "1d"),
            "sort": "published_at_desc",
            "limit": 100,
        }
        if CFG.get("stage"):
            params["stage"] = CFG["stage"]
        chunk = codes[i:i + 5]
        if chunk[0] is not None:
            params["classifier"] = chunk
        for item in http_json_retry("%s/fz%s/purchases" % (base, fz), params):
            if item["purchase_number"] not in seen:
                seen.add(item["purchase_number"])
                out.append(item)
    return out


def price_str(item):
    price = item.get("max_price")
    if not price:
        return None
    s = "%s %s" % (f"{price:,.0f}".replace(",", " "),
                   (item.get("currency_code") or "RUB").upper())
    return s


def build_pattern(keyword):
    """Слово с заглавными буквами в config (АСКВД, СКУиД, ИТ14) — аббревиатура:
    ищем по границам слова. Обычные слова — по корню (первые len-3 симв.),
    чтобы ловить любые падежи (модернизация/модернизацию и т.п.)."""
    parts = []
    for w in keyword.strip().split():
        low = w.lower()
        if any(c.isupper() for c in w):
            parts.append(r"\b" + re.escape(low) + r"\b")
        else:
            parts.append(re.escape(low[: len(low) - 3]) + r"\w*")
    return re.compile(r"\s+".join(parts))


KEYWORDS = [build_pattern(k) for k in (CFG.get("keywords") or DEFAULT_KEYWORDS)]
EXCLUDE = [build_pattern(k) for k in CFG.get("exclude_words", [])]


def matches(text):
    if not text:
        return False
    text = text.lower()
    if any(p.search(text) for p in EXCLUDE):
        return False
    return any(p.search(text) for p in KEYWORDS)


def deadline_str(item):
    raw = item.get("collecting_finished_at")
    if not raw:
        return None
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    days_left = (dt - datetime.now(dt.tzinfo)).total_seconds() / 86400
    mark = ""
    if days_left <= 3:
        mark = " — СРОЧНО"
    elif days_left <= 7:
        mark = " — дедлайн близко"
    return "%s (осталось %d дн.)%s" % (
        dt.strftime("%d.%m.%Y %H:%M"), round(days_left), mark)


def zakupki_url(number):
    return "https://zakupki.gov.ru/epz/order/quicksearch/search.html?searchString=" + number


def format_item(item, fz):
    lines = ["<b>%s</b>" % esc(item.get("object_info") or "(без наименования)")]
    sal = price_str(item)
    if sal:
        lines.append("НМЦК: %s" % sal)
    dl = deadline_str(item)
    if dl:
        lines.append("Окончание подачи заявок: %s" % dl)
    lines.append("ФЗ-%s, № %s" % (fz, item.get("purchase_number")))
    lines.append(zakupki_url(item.get("purchase_number", "")))
    return "\n".join(lines)


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def load_state():
    if STATE_FILE.exists():
        return set(json.loads(STATE_FILE.read_text(encoding="utf-8")))
    return set()


def save_state(seen):
    keep = sorted(seen)[-10000:]
    STATE_FILE.write_text(json.dumps(keep), encoding="utf-8")


def send_telegram(text):
    if not (BOT_TOKEN and CHAT_ID):
        return False
    data = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": text,
        "disable_web_page_preview": "true",
        "parse_mode": "HTML",
    }).encode()
    req = urllib.request.Request(
        "https://api.telegram.org/bot%s/sendMessage" % BOT_TOKEN, data=data)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp).get("ok", False)


def main():
    test_mode = "--test" in sys.argv
    seen = load_state()
    items = []
    for fz in CFG.get("fz", ["44"]):
        try:
            items += [(fz, i) for i in fetch(fz)]
        except Exception as e:
            print("Ошибка запроса ФЗ-%s: %s" % (fz, e))

    new = [(fz, i) for fz, i in items
           if matches(i.get("object_info") or "") and i["purchase_number"] not in seen]
    new.sort(key=lambda p: p[1].get("published_at") or "", reverse=True)

    if not new and not test_mode:
        print("Новых закупок по ключевым словам: 0 (проверено %d)" % len(items))
        return

    new = new[: CFG.get("max_results", 10)]
    for _, i in items:
        seen.add(i["purchase_number"])
    save_state(seen)

    header = "Новые закупки по профилю (%d)" % len(new)
    body = "\n\n".join("· " + format_item(i, fz) for fz, i in new)
    text = "<b>%s</b>\n\n%s" % (esc(header), body)

    if CFG.get("telegram_enabled") and send_telegram(text):
        print("Отправлено в Telegram: %d закупок" % len(new))
    else:
        print("Telegram недоступен (нет токена или ошибка). Вывод:\n")
        print(text.replace("<b>", "").replace("</b>", ""))


if __name__ == "__main__":
    main()