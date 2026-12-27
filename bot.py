import os
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

BOT_TOKEN = os.environ.get("BOT_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
CHANNEL_ID = "@nashe_verkhivtsevo"
STATE_FILE = "state.json"

KYIV_TZ = timezone(timedelta(hours=2))


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def fetch_url(url, timeout=15):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def get_oda_news(limit=6):
    try:
        html = fetch_url("https://t.me")
        blocks = re.findall(
            r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
            html,
            re.DOTALL
        )
        posts = []
        for b in blocks[-limit:]:
            clean = re.sub(r"<br\s*/?>", "\n", b)
            clean = re.sub(r"<[^>]+>", "", clean)
            clean = clean.strip()
            if clean:
                posts.append(clean)
        return "\n---\n".join(posts)
    except Exception as e:
        print("ODA fetch error:", e)
        return ""


def get_rss_titles(url, limit=12):
    try:
        xml_data = fetch_url(url)
        root = ET.fromstring(xml_data)
        titles = []
        for item in root.findall(".//item")[:limit]:
            t = item.find("title")
            if t is not None and t.text:
                titles.append("- " + t.text.strip())
        return "\n".join(titles)
    except Exception as e:
        print("RSS fetch error:", url, e)
        return ""


def ask_gemini(prompt):
    url = f"https://googleapis.com{GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4}
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        return res["candidates"][0]["content"]["parts"][0]["text"].strip()


def send_telegram(text):
    url = f"https://telegram.org{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHANNEL_ID,
        "text": text,
        "disable_web_page_preview": True
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_morning_post():
    oda = get_oda_news(limit=6)
    prompt = f"""Ти адміністратор міського Telegram-каналу міста Верхівцеве (Дніпропетровська область) «НАШЕ ВЕРХІВЦЕВЕ».
Напиши ранковий пост-привітання та оперативне зведення за ніч на основі офіційних повідомлень Дніпропетровської ОВА нижче.

ПРАВИЛА:
- Жива, природна українська мова.
- Почни з теплого привітання: «☀️ Доброго ранку, Верхівцеве!»
- Коротко, чітко та по суті розкажи, як минула ніч на Дніпропетровщині (робота ППО, обстріли, або якщо ніч минула спокійно — напиши це).
- СУВОРО ЗАБОРОНЕНО писати прогноз погоди!
- СУВОРО ЗАБОРОНЕНО ставити питання підписникам у кінці посту!
- Використовуй емодзі для візуального розділення блоків, без зайвої води.
- Не використовуй Markdown-зірочки (**) чи решітки (#), пиши чистим текстом з емодзі.
- В самому кінці обов'язково додай рівно цей рядок:
👉 Підписатися на НАШЕ ВЕРХІВЦЕВЕ: https://t.me

Офіційні дані ОВА:
{oda if oda else "Ніч у громаді та області минула без надзвичайних повідомлень у стрічці ОВА."}
"""
    return ask_gemini(prompt)


def build_evening_post():
    oda = get_oda_news(limit=8)
    ua_news = get_rss_titles("https://ukrinform.ua", limit=15)
    suspilne = get_rss_titles("https://suspilne.media", limit=15)

    prompt = f"""Ти адміністратор міського Telegram-каналу міста Верхівцеве (Дніпропетровська область) «НАШЕ ВЕРХІВЦЕВЕ».
Напиши вечірній підсумок дня для жителів міста на основі свіжих новин нижче.

ПРАВИЛА:
- Жива, природна українська мова.
- Почни із заголовка: «🌙 Підсумки дня для Верхівцевого»
- Розділи пост на 3 чіткі блоки з емодзі (по 2–3 найважливіші події у кожному, коротко і зрозуміло):
  1) 🇺🇦 Дніпропетровщина (що відбувалося в області за день)
  2) 📰 Україна (головні рішення, фронт, енергетика, важливі новини країни)
  3) 🌍 Світ (ключові міжнародні події дня)
- В кінці побажай спокійної та тихої ночі жителям Верхівцевого.
- СУВОРО ЗАБОРОНЕНО писати прогноз погоди!
- СУВОРО ЗАБОРОНЕНО ставити питання підписникам у кінці посту!
- Не використовуй Markdown-зірочки (**) чи решітки (#), пиши чистим текстом з емодзі.
- В самому кінці обов'язково додай рівно цей рядок:
👉 Підписатися на НАШЕ ВЕРХІВЦЕВЕ: https://t.me

Дані ОВА:
{oda}

Новини Укрінформ:
{ua_news}

Новини Суспільне:
{suspilne}
"""
    return ask_gemini(prompt)


def main():
    now = datetime.now(KYIV_TZ)
    today_str = now.strftime("%Y-%m-%d")
    current_minutes = now.hour * 60 + now.minute
    state = load_state()

    # Утреннее окно: 08:30 (510 мин) - 09:25 (565 мин)
    morning_key = f"morning_{today_str}"
    if 510 <= current_minutes <= 565 and not state.get(morning_key):
        text = build_morning_post()
        send_telegram(text)
        state[morning_key] = True
        save_state(state)
        print("Morning post sent!")
        return

    # Вечернее окно: 21:00 (1260 мин) - 21:55 (1315 мин)
    evening_key = f"evening_{today_str}"
    if 1260 <= current_minutes <= 1315 and not state.get(evening_key):
        text = build_evening_post()
        send_telegram(text)
        state[evening_key] = True
        save_state(state)
        print("Evening post sent!")
        return

    print(f"No post needed at {now.strftime('%H:%M')} Kyiv time.")


if __name__ == "__main__":
    main()
