import os
import json
import re
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

BOT_TOKEN = (os.environ.get("BOT_TOKEN") or "").strip()
GEMINI_API_KEY = (os.environ.get("GEMINI_API_KEY") or "").strip()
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

def get_oda_news(limit=5):
    url = "https://" + "t.me" + "/s/dnipropetrovskaODA"
    try:
        html = fetch_url(url, timeout=12)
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
                posts.append(clean[:600])
        return "\n---\n".join(posts)
    except Exception as e:
        print("ODA fetch error:", e)
        return ""

def get_rss_titles(url, limit=8):
    try:
        xml_data = fetch_url(url, timeout=12)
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

def get_available_models():
    host = "generativelanguage" + ".googleapis.com"
    list_url = "https://" + host + "/v1beta/models?key=" + GEMINI_API_KEY
    bad_words = ["tts", "audio", "image", "vision", "embedding", "aqa", "learnlm", "omni", "thinking", "exp", "preview"]
    models = []
    try:
        raw = fetch_url(list_url, timeout=12)
        data = json.loads(raw)
        for m in data.get("models", []):
            name = m.get("name", "").replace("models/", "")
            low = name.lower()
            methods = m.get("supportedGenerationMethods", [])
            if "generateContent" in methods and "flash" in low:
                if not any(b in low for b in bad_words):
                    models.append(name)
    except Exception as e:
        print("Model list error:", e)
    return models if models else ["gemini-2.0-flash", "gemini-1.5-flash"]

def ask_gemini(prompt):
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is empty!")
    host = "generativelanguage" + ".googleapis.com"
    models_to_try = get_available_models()
    last_err = None

    for model_name in models_to_try:
        print("Trying model:", model_name)
        path = "/v1beta/models/" + model_name + ":generateContent?key=" + GEMINI_API_KEY
        url = "https://" + host + path
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.35,
                "maxOutputTokens": 2048
            }
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                text = res["candidates"][0]["content"]["parts"][0]["text"].strip()
                if len(text) >= 60:
                    return text
                else:
                    print(f"Model {model_name} returned too short text:", text)
        except Exception as e:
            print(f"Model {model_name} error:", e)
            last_err = e

    raise RuntimeError(f"Failed to generate valid text: {last_err}")

def send_telegram(text):
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is empty!")
    host = "api.telegram" + ".org"
    url = "https://" + host + "/bot" + BOT_TOKEN + "/sendMessage"
    chunks = [text[i:i+3900] for i in range(0, len(text), 3900)]
    for part in chunks:
        payload = {
            "chat_id": CHANNEL_ID,
            "text": part,
            "disable_web_page_preview": True
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            print("Telegram HTTP", e.code, e.read().decode("utf-8", errors="ignore"))
            raise

def build_morning_post():
    oda = get_oda_news(limit=5)
    channel_link = "https://" + "t.me" + "/nashe_verkhivtsevo"
    prompt = f"""Ти адміністратор міського Telegram-каналу міста Верхівцеве (Дніпропетровська область) «НАШЕ ВЕРХІВЦЕВЕ».
Напиши ранковий пост-привітання та оперативне зведення за ніч на основі офіційних повідомлень Дніпропетровської ОВА нижче.

ПРАВИЛА:
- Жива, природна, стримана українська мова без пафосу.
- Почни рівно так: «☀️ Доброго ранку, Верхівцеве!»
- Коротко, чітко та по суті розкажи, як минула ніч на Дніпропетровщині (робота ППО, обстріли, або якщо ніч минула спокійно — напиши це).
- СУВОРО ЗАБОРОНЕНО вживати панібратські чи солодкі звертання типу «рідні», «любі», «дорогі», «кохані», «землячки»!
- СУВОРО ЗАБОРОНЕНО писати прогноз погоди!
- СУВОРО ЗАБОРОНЕНО ставити питання підписникам у кінці посту!
- Не використовуй Markdown-зірочки (**) чи решітки (#), пиши чистим текстом з емодзі.
- В кінці побажай спокійного та вдалого дня мешканцям міста без зайвих сентиментів, і обов'язково додай рівно цей рядок:
👉 Підписатися на НАШЕ ВЕРХІВЦЕВЕ: {channel_link}

Офіційні дані ОВА:
{oda if oda else "Ніч у громаді та області минула без надзвичайних повідомлень у стрічці ОВА."}
"""
    return ask_gemini(prompt)

def build_evening_post():
    oda = get_oda_news(limit=5)
    ukrinform_url = "https://" + "www.ukrinform.ua" + "/rss/block-lastnews"
    suspilne_url = "https://" + "suspilne.media" + "/rss/all.rss"
    sport_url = "https://" + "www.ukrinform.ua" + "/rss/rubric-sports"
    ua_news = get_rss_titles(ukrinform_url, limit=8)
    suspilne = get_rss_titles(suspilne_url, limit=8)
    sport_news = get_rss_titles(sport_url, limit=8)
    channel_link = "https://" + "t.me" + "/nashe_verkhivtsevo"

    prompt = f"""Ти адміністратор міського Telegram-каналу міста Верхівцеве (Дніпропетровська область) «НАШЕ ВЕРХІВЦЕВЕ».
Напиши вечірній підсумок дня для жителів міста на основі свіжих новин нижче.

ПРАВИЛА:
- Жива, природна, стримана українська мова без пафосу.
- Почни із заголовка: «🌙 Підсумки дня для Верхівцевого»
- Розділи пост на 4 чіткі блоки з емодзі (по 2–3 найважливіші події у кожному, коротко і зрозуміло):
  1) 🇺🇦 Дніпропетровщина (що відбувалося в області за день)
  2) 📰 Україна (головні рішення, фронт, енергетика, важливі новини країни)
  3) 🌍 Світ (ключові міжнародні події дня)
  4) ⚽️ Спорт (головні спортивні новини дня)
- В кінці напиши стримане, нормальне побажання: «Тихої та спокійної ночі, Верхівцеве!»
- СУВОРО ЗАБОРОНЕНО вживати слова «рідні», «любі», «дорогі», «кохані» або подібні звертання!
- СУВОРО ЗАБОРОНЕНО писати прогноз погоди!
- СУВОРО ЗАБОРОНЕНО ставити питання підписникам у кінці посту!
- Не використовуй Markdown-зірочки (**) чи решітки (#), пиши чистим текстом з емодзі.
- В самому кінці обов'язково додай рівно цей рядок:
👉 Підписатися на НАШЕ ВЕРХІВЦЕВЕ: {channel_link}

Дані ОВА:
{oda}

Новини Укрінформ:
{ua_news}

Новини Суспільне:
{suspilne}

Новини спорту:
{sport_news}
"""
    return ask_gemini(prompt)

def main():
    now = datetime.now(KYIV_TZ)
    today_str = now.strftime("%Y-%m-%d")
    current_minutes = now.hour * 60 + now.minute
    state = load_state()

    is_manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"

    # Утреннее окно: 07:50 (470 мин) - 08:55 (535 мин)
    morning_key = f"morning_{today_str}"
    if (is_manual and now.hour < 15) or (470 <= current_minutes <= 535 and not state.get(morning_key)):
        text = build_morning_post()
        send_telegram(text)
        state[morning_key] = True
        save_state(state)
        print("Morning post sent!")
        return

    # Вечернее окно: 21:00 (1260 мин) - 21:55 (1315 мин)
    evening_key = f"evening_{today_str}"
    if (is_manual and now.hour >= 15) or (1260 <= current_minutes <= 1315 and not state.get(evening_key)):
        text = build_evening_post()
        send_telegram(text)
        state[evening_key] = True
        save_state(state)
        print("Evening post sent!")
        return

    print(f"No post needed at {now.strftime('%H:%M')} Kyiv time.")

if __name__ == "__main__":
    main()
