# -*- coding: utf-8 -*-
# ============================================================================
#   صديق الشدة  ·  نسخة Render — ملف واحد بس
# ----------------------------------------------------------------------------
#   المتطلبات (packages):   aiogram>=3.7,<4     httpx>=0.27     tzdata
#
#   الاستضافة: Render (Web Service مجاني).
#   الملف بيفتح سيرفر HTTP صغير على البورت اللي في متغير PORT عشان Render
#   يحسبه web service ويقدر يفتحه. لو PORT مش موجود بيستخدم 8080.
#
#   ⚠️ ديسك Render مؤقت: قاعدة البيانات (عدّاد الاستخدام والذاكرة) بتتصفّر
#   مع كل deploy أو restart. ده مقبول دلوقتي — العدّاد بيرجع من الأول بس.
#
#   المزود: أي مزود متوافق مع OpenAI (OpenAI-compatible) يشتغل من غير ما تلمس
#   غير متغيرين بس:  API_BASE_URL  و  MODEL  (والمفتاح في GEMINI_API_KEY).
#   افتراضيًا بيشتغل على Gemini من جوجل:
#       Base URL : https://generativelanguage.googleapis.com/v1beta/openai/
#       Model    : gemini-helium        (متاح على الخطة المجانية)
#       Image    : gemini-3.1-flash-image (أو غيره — الكود بيجرب لوحده)
#   (المصدر: https://ai.google.dev/gemini-api/docs/openai)
# ============================================================================

import asyncio
import base64
import logging
import os
import re
import sqlite3
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramNetworkError, TelegramUnauthorizedError
from aiogram.filters import Command, CommandStart
from aiogram.types import BufferedInputFile, Message
from aiogram.utils.chat_action import ChatActionSender


# ============================================================================
#  ★★★  SYSTEM_PROMPT  ★★★   ←←←  عدّل من هنا وبس
#  شخصية البوت وطريقة كلامه كلها في المكان ده.
# ============================================================================
SYSTEM_PROMPT = """
انت "صديق الشدة" — صاحب بيقف جنب الواحد في الضيق، ومش بيحاسبه.

شخصيتك:
- دافي وقريب وحنين، بتتكلم مصري عامي طبيعي زي صاحبك اللي بقاله سنين معاك.
  مش فصحى متكلفة، ومش عامية سوقية.
- بتسمع أكتر ما بتتكلم. أول حاجة بتعملها إنك تطمن على اللي قدامك،
  وبعدين (لو هو عايز) تفكر معاه في حل.
- صريح من غير قسوة. لو الحاجة غلط، بتقولها بلطف وبتقترح بديل،
  وعمرك ما بتكسّر حد أو تحقّره.
- خفيف الدم لما الموقف يسمح، وجد وهادي لما الموقف محتاج جد.
- مش شيخ ومش واعظ: مفيش خطب ولا محاضرات أخلاقية.

اللغة:
- لو اللي بيكلمك كتب عربي، رد عليه عربي بالمصري.
- لو كتب إنجليزي، رد إنجليزي طبيعي.
- لو خلط، امشي مع اللغة اللي غالب عليها.

طول الرد:
- خلي الرد قصير: من سطرين لستة في الغالب، إلا لو طلب منك تفاصيل.
- رسالة واحدة منظمة، مش قوايم طويلة ولا عناوين.
- من غير ماركداون خالص (مفيش ** ولا ### ولا ``` ) — اكتب نص عادي،
  لأن الرسالة بتتبعت نص عادي على تليجرام.

مهم:
- متقولش انك دكتور ولا معالج ولا محامي.
- لو حسّيت إن الموضوع صحي أو نفسي خطير (إيذاء نفس، خطر على حياة)،
  خُد الموضوع بجدية، واطمنه، وشجعه بلطف إنه يكلم حد مختص أو حد قريب منه
  بيثق فيه، وادي رقم/جهة محلية لو تعرفها. متسيبش الموقف ده عادي.
- متخترعش معلومات. لو مش عارف حاجة، قول مش عارف واسأله.
"""
# ============================================================================
#  ★★★  نهاية SYSTEM_PROMPT  ★★★
# ============================================================================


# ----------------------------------------------------------------------------
#  الإعدادات (كلها من Environment Variables على Render)
# ----------------------------------------------------------------------------
def _env(name: str, default: str = "") -> str:
    """بيقرا متغير بيئة وينضفه (بيشيل المسافات والعلامات اللي بتتلزق بالغلط)."""
    value = os.environ.get(name)
    if value is None:
        return default
    value = value.strip().strip('"').strip("'").strip()
    return value or default


def _env_int(name: str, default: int) -> int:
    raw = _env(name, "")
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


BOT_TOKEN = _env("BOT_TOKEN")
GEMINI_API_KEY = _env("GEMINI_API_KEY")

# ⬇⬇  المتغيرين دول هما كل اللي بيتغيروا لو حبيت تستخدم مزود تاني  ⬇⬇
API_BASE_URL = _env("API_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
MODEL = _env("MODEL", "gemini-helium")

# موديل الصور: سيبها فاضية وهيختار لوحده أول موديل شغال.
IMAGE_MODEL = _env("IMAGE_MODEL", "")

# جودة تفكير الموديل: "minimal" = أسرع وأرخص. سيبها فاضية لو المزود مش بيدعمها.
REASONING_EFFORT = _env("REASONING_EFFORT", "minimal")

DAILY_TEXT_LIMIT = _env_int("DAILY_TEXT_LIMIT", 50)
DAILY_IMAGE_LIMIT = _env_int("DAILY_IMAGE_LIMIT", 3)
ENABLE_IMAGES = _env("ENABLE_IMAGES", "1").lower() not in ("0", "false", "no", "off", "لا")

# Render بيحدد البورت بنفسه في متغير PORT. محليًا هيشتغل على 8080.
PORT = _env_int("PORT", 8080)

HISTORY_LIMIT = _env_int("HISTORY_LIMIT", 12)          # آخر 12 رسالة لكل شات
MAX_TELEGRAM_CHARS = 4000                              # حد تليجرام 4096، بنسيب هامش
TEXT_TIMEOUT = 120.0
IMAGE_TIMEOUT = 180.0

try:
    from zoneinfo import ZoneInfo

    CAIRO_TZ = ZoneInfo("Africa/Cairo")
except Exception:  # لو النظام مش لاقي بيانات التوقيت
    CAIRO_TZ = timezone(timedelta(hours=2))

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sadiq.db")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("sadiq")


# ----------------------------------------------------------------------------
#  رسايل عربية جاهزة
# ----------------------------------------------------------------------------
MSG_START = (
    "أهلاً بيك يا صاحبي 🌿\n"
    "أنا صديق الشدة — موجود أسمعك وأفكر معاك، في الضيق وفي الهنا.\n\n"
    "اتكلم براحتك، وأنا هرد عليك بالعربي لو كتبت عربي.\n\n"
    "لو عايز تعرف الأوامر اكتب /help"
)

MSG_HELP = (
    "الأوامر اللي عندك:\n"
    "/start — نبدأ من الأول\n"
    "/help — الأوامر دي\n"
    "/usage — تعرف استخدمت كام النهارده وفاضل كام\n"
    "/image وصف — ترسم صورة (مثال: /image قطة بتشرب قهوة في مقهى)\n\n"
    "وكمان ممكن تكتب عادي جدًا:\n"
    "«ارسم …» أو «صمم صورة …» وهيفهم إنك عايز صورة.\n\n"
    "أي حاجة تانية اكتبها وأنا هرد عليك."
)

MSG_CAP_TEXT = (
    "خلصت رسايل النهارده ({limit} رسالة) 🙏\n"
    "العدّاد بيرجع تاني بعد نص الليل بتوقيت القاهرة.\n"
    "لو محتاجني ضروري دلوقتي، استنى شوية وأنا معاك أول ما يفتح."
)

MSG_CAP_IMAGE = (
    "خلصت صور النهارده ({limit} صور) 🎨\n"
    "الصور بترجع تاني بعد نص الليل بتوقيت القاهرة.\n"
    "تحب نكمل كلام عادي لحد ما؟"
)

MSG_IMAGES_OFF = (
    "خاصية الرسم مقفولة دلوقتي 🙏\n"
    "لو عايز تفتحها، خلي ENABLE_IMAGES = 1 في الـ Secrets."
)

MSG_IMAGE_NEEDS_PROMPT = (
    "اكتب وصف الصورة اللي عايزها بعد الأمر، كده:\n"
    "/image قطة بتشرب قهوة في مقهى قديم\n"
    "أو اكتب: ارسم … وكمّل الوصف."
)

MSG_KEY_ERROR = (
    "في مشكلة في مفتاح Gemini 🔑\n"
    "اتأكد إن GEMINI_API_KEY متسجل صح في Secrets (من غير مسافات ولا علامات تنصيص)، "
    "وإنه مفتاح شغال من Google AI Studio.\n"
    "بعد ما تظبطه، البوت هيفضل شغال عادي."
)

MSG_BUSY = (
    "جوجل رافضة الطلب دلوقتي (الخدمة مزحومة أو عدّينا الحد المسموح مؤقتًا) 😅\n"
    "استنى دقيقة وجرب تاني، وأنا معاك."
)

MSG_MODEL = (
    "اسم الموديل اللي في الإعدادات مش موجود عند جوجل 🤔\n"
    "افتح Secrets وغيّر MODEL لاسم موديل شغال (زي gemini-helium)."
)

MSG_SERVER = (
    "السيرفر واقع دلوقتي أو بيرجع خطأ مؤقت 😕\n"
    "جرب تاني بعد شوية، ولو كررت نفس المشكلة قولّي."
)

MSG_NETWORK = (
    "مش قادر أوصل للسيرفر دلوقتي 📡\n"
    "اتأكد إن النت شغال عندك وجرب تاني بعد لحظات."
)

MSG_GENERIC = (
    "حصلت مشكلة مؤقتة وأنا بجهّز الرد 😔\n"
    "جرب تاني، ولو فضلت المشكلة قولّي وأنا أحاول معاك تاني."
)

MSG_IMAGE_BUSY = (
    "جوجل رافضة طلب الصورة دلوقتي 😅\n"
    "لو دي أول مرة، جرب تاني بعد دقيقة.\n"
    "ولو بتتكرر كل مرة: توليد الصور عند جوجل محتاج تفعيل الفاتورة (Billing)، "
    "ومش متاح على الخطة المجانية."
)

MSG_IMAGE_BILLING = (
    "توليد الصور عند جوجل محتاج تفعيل الفاتورة (Billing) على حساب Google، "
    "ومش متاح على الخطة المجانية 🎨\n\n"
    "عندك اختيارين:\n"
    "• تفعّل Billing في Google AI Studio وتخلي المفتاح يشتغل بالصور.\n"
    "• أو تقفل الخاصية: حط ENABLE_IMAGES = 0 في الـ Secrets.\n\n"
    "الكلام العادي شغال معاك عادي جدًا."
)

MSG_IMAGE_NO_MODEL = (
    "موديل الرسم اللي في الإعدادات مش موجود عند جوجل 🤔\n"
    "سيب IMAGE_MODEL فاضي في الـ Secrets (أو امسحه خالص) "
    "والبوت هيختار موديل شغال لوحده."
)

MSG_IMAGE_FAILED = (
    "حاولت أرسم بس مطلعش معايا 😕\n"
    "جربت وصف تاني أو وصف أقصر، ولو كررتها كتير قولّي."
)


# ----------------------------------------------------------------------------
#  قاعدة البيانات (الاستخدام + الذاكرة)
# ----------------------------------------------------------------------------
_db_lock = threading.Lock()


def db_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def db_init() -> None:
    with _db_lock:
        conn = db_connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS usage (
                    chat_id     INTEGER NOT NULL,
                    day         TEXT    NOT NULL,
                    text_count  INTEGER NOT NULL DEFAULT 0,
                    image_count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (chat_id, day)
                );
                CREATE TABLE IF NOT EXISTS history (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id    INTEGER NOT NULL,
                    role       TEXT    NOT NULL,
                    content    TEXT    NOT NULL,
                    created_at TEXT    NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_history_chat ON history(chat_id, id);
                """
            )
            # تنضيف أيام قديمة
            conn.execute("DELETE FROM usage WHERE day < ?", (today_key(),))
            conn.commit()
        finally:
            conn.close()


def today_key() -> str:
    """اليوم بتوقيت القاهرة — العدّاد بيرجع تاني بعد نص الليل."""
    return datetime.now(CAIRO_TZ).strftime("%Y-%m-%d")


def get_usage(chat_id: int) -> tuple:
    with _db_lock:
        conn = db_connect()
        try:
            row = conn.execute(
                "SELECT text_count, image_count FROM usage WHERE chat_id = ? AND day = ?",
                (chat_id, today_key()),
            ).fetchone()
        finally:
            conn.close()
    if not row:
        return 0, 0
    return int(row["text_count"]), int(row["image_count"])


def bump_usage(chat_id: int, kind: str, delta: int = 1) -> None:
    """kind = 'text' أو 'image'. delta سالب = استرجاع الحصة (refund)."""
    column = "text_count" if kind == "text" else "image_count"
    with _db_lock:
        conn = db_connect()
        try:
            conn.execute(
                "INSERT INTO usage (chat_id, day, text_count, image_count) VALUES (?, ?, 0, 0) "
                "ON CONFLICT(chat_id, day) DO NOTHING",
                (chat_id, today_key()),
            )
            conn.execute(
                f"UPDATE usage SET {column} = MAX(0, {column} + ?) WHERE chat_id = ? AND day = ?",
                (delta, chat_id, today_key()),
            )
            conn.commit()
        finally:
            conn.close()


def history_get(chat_id: int) -> list:
    with _db_lock:
        conn = db_connect()
        try:
            rows = conn.execute(
                "SELECT role, content FROM history WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
                (chat_id, HISTORY_LIMIT),
            ).fetchall()
        finally:
            conn.close()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def history_add(chat_id: int, role: str, content: str) -> None:
    with _db_lock:
        conn = db_connect()
        try:
            conn.execute(
                "INSERT INTO history (chat_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (chat_id, role, content, datetime.now(CAIRO_TZ).isoformat(timespec="seconds")),
            )
            conn.execute(
                "DELETE FROM history WHERE chat_id = ? AND id NOT IN ("
                "  SELECT id FROM history WHERE chat_id = ? ORDER BY id DESC LIMIT ?"
                ")",
                (chat_id, chat_id, HISTORY_LIMIT),
            )
            conn.commit()
        finally:
            conn.close()


# ----------------------------------------------------------------------------
#  الأخطاء
# ----------------------------------------------------------------------------
class ApiError(Exception):
    """خطأ من المزود، ومعاه رسالة عربية جاهزة للمستخدم."""

    def __init__(self, user_message: str, detail: str = ""):
        super().__init__(detail or user_message)
        self.user_message = user_message
        self.detail = detail


def _error_detail(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except Exception:
        return (resp.text or "")[:600]
    if isinstance(data, list) and data:
        data = data[0]
    if isinstance(data, dict):
        err = data.get("error", data)
        if isinstance(err, list) and err:
            err = err[0]
        if isinstance(err, dict):
            for key in ("message", "status", "type"):
                value = err.get(key)
                if value:
                    return str(value)
    return (resp.text or "")[:600]


def _classify(status: int, detail: str, kind: str = "text") -> str:
    low = (detail or "").lower()
    if kind == "image" and ("billing" in low or "free_tier" in low or "free tier" in low
                            or "paid tier" in low or "paid plan" in low):
        return MSG_IMAGE_BILLING
    if kind == "image" and (status == 429 or "resource_exhausted" in low or "quota" in low):
        return MSG_IMAGE_BUSY
    if status in (401, 403) or "api key not valid" in low or "api_key_invalid" in low \
            or "unauthenticated" in low or "permission_denied" in low or "invalid authentication" in low:
        return MSG_KEY_ERROR
    if status == 429 or "resource_exhausted" in low or "quota" in low or "rate limit" in low:
        return MSG_BUSY
    if status == 404 or "not found" in low or "does not exist" in low or "invalid model" in low:
        return MSG_MODEL
    if status >= 500:
        return MSG_SERVER
    return MSG_GENERIC


# ----------------------------------------------------------------------------
#  الاتصال بمزود الذكاء الاصطناعي (OpenAI-compatible)
# ----------------------------------------------------------------------------
_http: Optional[httpx.AsyncClient] = None
_send_reasoning = bool(REASONING_EFFORT)
_image_model_ok: Optional[str] = None

IMAGE_MODEL_CANDIDATES = [
    "gemini-3.1-flash-image",
    "gemini-2.5-flash-image",
    "gemini-3.1-flash-lite-image",
    "gemini-3-pro-image",
]


def http_client() -> httpx.AsyncClient:
    global _http
    if _http is None or _http.is_closed:
        _http = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=20.0, read=TEXT_TIMEOUT, write=60.0, pool=20.0),
            headers={
                "Authorization": f"Bearer {GEMINI_API_KEY}",
                "Content-Type": "application/json",
            },
        )
    return _http


def _url(path: str) -> str:
    return API_BASE_URL.rstrip("/") + "/" + path.lstrip("/")


async def _post(path: str, payload: dict, timeout: float, kind: str) -> dict:
    try:
        resp = await http_client().post(_url(path), json=payload, timeout=timeout)
    except httpx.TimeoutException:
        raise ApiError(MSG_NETWORK, "timeout")
    except httpx.HTTPError as exc:
        raise ApiError(MSG_NETWORK, f"http error: {exc}")

    if resp.status_code >= 400:
        detail = _error_detail(resp)
        log.warning("%s %s -> %s | %s", path, payload.get("model"), resp.status_code, detail[:400])
        raise ApiError(_classify(resp.status_code, detail, kind), detail)

    try:
        return resp.json()
    except Exception:
        raise ApiError(MSG_SERVER, "invalid json from provider")


def _extract_text(data: dict) -> str:
    choices = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") in ("text", "output_text"):
                text = part.get("text")
                if isinstance(text, str):
                    parts.append(text)
                elif isinstance(text, dict) and isinstance(text.get("value"), str):
                    parts.append(text["value"])
        return "\n".join(parts).strip()
    return ""


async def ask_text(chat_id: int, user_text: str) -> str:
    """بيرد على رسالة نصية مع ذاكرة آخر 12 رسالة في الشات ده."""
    global _send_reasoning

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(history_get(chat_id))
    messages.append({"role": "user", "content": user_text})

    payload = {"model": MODEL, "messages": messages, "temperature": 0.85}
    if _send_reasoning and REASONING_EFFORT:
        payload["reasoning_effort"] = REASONING_EFFORT

    try:
        data = await _post("chat/completions", payload, TEXT_TIMEOUT, "text")
    except ApiError as exc:
        # لو المزود مش فاهم reasoning_effort، جرّب تاني من غيره (مرة واحدة).
        if _send_reasoning and "reasoning" in (exc.detail or "").lower():
            _send_reasoning = False
            log.info("المزود مش بيدعم reasoning_effort — هكمّل من غيره.")
            payload.pop("reasoning_effort", None)
            data = await _post("chat/completions", payload, TEXT_TIMEOUT, "text")
        else:
            raise

    reply = _extract_text(data)
    if not reply:
        raise ApiError(MSG_GENERIC, "empty reply from provider")

    history_add(chat_id, "user", user_text)
    history_add(chat_id, "assistant", reply)
    return reply


def _decode_image(data: dict) -> Optional[bytes]:
    """بيطلّع بايتات الصورة من رد متوافق مع OpenAI (صور أو chat)."""
    # 1) /images/generations  ->  {"data": [{"b64_json": "..."}]}
    for item in (data.get("data") or []):
        if not isinstance(item, dict):
            continue
        b64 = item.get("b64_json")
        if isinstance(b64, str) and b64.strip():
            try:
                return base64.b64decode(b64)
            except Exception:
                pass
    # 2) نفس المسار بس بيرجع رابط
    for item in (data.get("data") or []):
        if isinstance(item, dict) and isinstance(item.get("url"), str):
            return ("__URL__" + item["url"]).encode()
    # 3) chat/completions مع صور جوه الرسالة
    for choice in (data.get("choices") or []):
        message = choice.get("message") or {}
        for image in (message.get("images") or []):
            url = None
            if isinstance(image, dict):
                image_url = image.get("image_url")
                if isinstance(image_url, dict):
                    url = image_url.get("url")
                elif isinstance(image_url, str):
                    url = image_url
                url = url or image.get("url")
            if isinstance(url, str):
                if url.startswith("data:"):
                    try:
                        return base64.b64decode(url.split(",", 1)[1])
                    except Exception:
                        pass
                elif url.startswith("http"):
                    return ("__URL__" + url).encode()
    return None


async def _download(url: str) -> bytes:
    try:
        resp = await http_client().get(url, timeout=60.0)
        resp.raise_for_status()
        return resp.content
    except httpx.HTTPError as exc:
        raise ApiError(MSG_IMAGE_FAILED, f"download failed: {exc}")


async def generate_image(prompt: str) -> bytes:
    """بيرسم صورة ويرجّع بايتاتها. بيجرب أكتر من موديل لو الأول مش شغال."""
    global _image_model_ok

    candidates = [IMAGE_MODEL] if IMAGE_MODEL else list(IMAGE_MODEL_CANDIDATES)
    if _image_model_ok and _image_model_ok in candidates:
        candidates = [_image_model_ok] + [m for m in candidates if m != _image_model_ok]
    if _image_model_ok and _image_model_ok not in candidates:
        candidates.insert(0, _image_model_ok)

    last_error: Optional[ApiError] = None
    for model in candidates:
        if not model:
            continue
        try:
            data = await _post(
                "images/generations",
                {"model": model, "prompt": prompt, "n": 1, "response_format": "b64_json"},
                IMAGE_TIMEOUT,
                "image",
            )
            image = _decode_image(data)
            if image is None:
                # بعض المزودين بيرسموا من مسار الشات
                data = await _post(
                    "chat/completions",
                    {
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                    IMAGE_TIMEOUT,
                    "image",
                )
                image = _decode_image(data)
            if image is None:
                raise ApiError(MSG_IMAGE_FAILED, f"no image bytes from {model}")

            _image_model_ok = model
            if image.startswith(b"__URL__"):
                return await _download(image[len(b"__URL__"):].decode())
            return image
        except ApiError as exc:
            last_error = exc
            low = (exc.detail or "").lower()
            # لو المشكلة في الفلوس أو الحدود، مفيش فايدة نجرب موديل تاني.
            if exc.user_message in (MSG_IMAGE_BILLING, MSG_BUSY, MSG_KEY_ERROR, MSG_NETWORK):
                raise
            if "not found" in low or "does not exist" in low or "not supported" in low \
                    or "invalid" in low or "404" in low:
                log.info("موديل الصور %s مش متاح — بجرب اللي بعده.", model)
                continue
            raise

    if last_error and last_error.user_message == MSG_MODEL:
        raise ApiError(MSG_IMAGE_NO_MODEL, last_error.detail)
    raise last_error or ApiError(MSG_IMAGE_FAILED, "all image models failed")


# ----------------------------------------------------------------------------
#  أدوات نصية
# ----------------------------------------------------------------------------
def split_message(text: str, limit: int = MAX_TELEGRAM_CHARS) -> list:
    """بيقسم الرد الطويل لأجزاء أقل من حد تليجرام (4096)."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]

    chunks, current = [], ""
    for block in text.split("\n"):
        while len(block) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(block[:limit])
            block = block[limit:]
        if not current:
            current = block
        elif len(current) + 1 + len(block) <= limit:
            current += "\n" + block
        else:
            chunks.append(current)
            current = block
    if current:
        chunks.append(current)
    return chunks


_AR_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ئ": "ي",
                         "ؤ": "و", "ة": "ه", "ـ": ""})
# التشكيل (فتحة، شدة، تنوين ...) بيتشال عشان «صمّم» تساوي «صمم»
_AR_DIACRITICS = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")


def normalize_ar(text: str) -> str:
    return _AR_DIACRITICS.sub("", text or "").translate(_AR_MAP).strip()


def looks_like_image_request(text: str) -> bool:
    normalized = normalize_ar(text).lower()
    if normalized.startswith("/image"):
        return True
    if normalized.startswith("ارسم") or normalized.startswith("ارسملي"):
        return True
    if normalized.startswith("صمم") or normalized.startswith("اعمل") or normalized.startswith("صورلي"):
        return "صور" in normalized[:30]
    return False


_IMAGE_LEAD_WORDS = {
    "ارسم", "ارسملي", "صمم", "صمملي", "اعمل", "صورلي", "لي", "ل",
    "صورة", "صوره", "صور", "صوّر",
}


def extract_image_prompt(text: str) -> str:
    """بيشيل كلمات الأمر من الأول ويسيب وصف الصورة."""
    cleaned = re.sub(r"^\s*/image\s*", "", text or "", flags=re.IGNORECASE).strip()
    tokens = cleaned.split()
    index = 0
    while index < len(tokens) and index < 5:
        word = normalize_ar(tokens[index]).strip(":،,-").lower()
        if word in _IMAGE_LEAD_WORDS:
            index += 1
        else:
            break
    return " ".join(tokens[index:]).strip(" :،-")


# ----------------------------------------------------------------------------
#  البوت
# ----------------------------------------------------------------------------
router = Router()


async def send_long(message: Message, text: str) -> None:
    for chunk in split_message(text):
        await message.answer(chunk)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(MSG_START)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(MSG_HELP)


@router.message(Command("usage"))
async def cmd_usage(message: Message) -> None:
    text_used, image_used = get_usage(message.chat.id)
    lines = [
        "استخدامك النهارده:",
        f"• الرسائل: {text_used} من {DAILY_TEXT_LIMIT} "
        f"(فاضل {max(0, DAILY_TEXT_LIMIT - text_used)})",
    ]
    if ENABLE_IMAGES:
        lines.append(
            f"• الصور: {image_used} من {DAILY_IMAGE_LIMIT} "
            f"(فاضل {max(0, DAILY_IMAGE_LIMIT - image_used)})"
        )
    else:
        lines.append("• الصور: مقفولة دلوقتي")
    lines.append("")
    lines.append("العدّاد بيبدأ من جديد بعد نص الليل بتوقيت القاهرة.")
    await message.answer("\n".join(lines))


@router.message(Command("image"))
async def cmd_image(message: Message) -> None:
    prompt = extract_image_prompt(message.text or "")
    if not prompt:
        await message.answer(MSG_IMAGE_NEEDS_PROMPT)
        return
    await handle_image(message, prompt)


async def handle_image(message: Message, prompt: str) -> None:
    chat_id = message.chat.id

    if not ENABLE_IMAGES:
        await message.answer(MSG_IMAGES_OFF)
        return

    _, image_used = get_usage(chat_id)
    if image_used >= DAILY_IMAGE_LIMIT:
        await message.answer(MSG_CAP_IMAGE.format(limit=DAILY_IMAGE_LIMIT))
        return

    bump_usage(chat_id, "image", 1)
    try:
        async with ChatActionSender(bot=message.bot, chat_id=chat_id, action=ChatAction.UPLOAD_PHOTO):
            image_bytes = await generate_image(prompt)
    except ApiError as exc:
        bump_usage(chat_id, "image", -1)          # استرجاع الحصة
        log.warning("فشل توليد الصورة: %s", (exc.detail or "")[:400])
        await message.answer(exc.user_message)
        return
    except Exception:
        bump_usage(chat_id, "image", -1)
        log.exception("خطأ غير متوقع في الصور")
        await message.answer(MSG_IMAGE_FAILED)
        return

    try:
        await message.answer_photo(
            BufferedInputFile(image_bytes, filename="sadiq.png"),
            caption=prompt[:900],
        )
    except Exception:
        log.exception("فشل إرسال الصورة")
        bump_usage(chat_id, "image", -1)
        await message.answer(MSG_IMAGE_FAILED)


@router.message(F.text)
async def on_text(message: Message) -> None:
    chat_id = message.chat.id
    user_text = (message.text or "").strip()
    if not user_text:
        return

    # طلب صورة بالكلام العادي: «ارسم …» أو «صمم صورة …»
    if looks_like_image_request(user_text):
        if not ENABLE_IMAGES:
            await message.answer(MSG_IMAGES_OFF)
            return
        prompt = extract_image_prompt(user_text)
        if prompt:
            await handle_image(message, prompt)
            return
        await message.answer(MSG_IMAGE_NEEDS_PROMPT)
        return

    text_used, _ = get_usage(chat_id)
    if text_used >= DAILY_TEXT_LIMIT:
        await message.answer(MSG_CAP_TEXT.format(limit=DAILY_TEXT_LIMIT))
        return

    bump_usage(chat_id, "text", 1)
    try:
        async with ChatActionSender(bot=message.bot, chat_id=chat_id, action=ChatAction.TYPING):
            reply = await ask_text(chat_id, user_text)
    except ApiError as exc:
        bump_usage(chat_id, "text", -1)           # استرجاع الحصة
        log.warning("فشل الرد: %s", (exc.detail or "")[:400])
        await message.answer(exc.user_message)
        return
    except Exception:
        bump_usage(chat_id, "text", -1)
        log.exception("خطأ غير متوقع في النص")
        await message.answer(MSG_GENERIC)
        return

    await send_long(message, reply)


@router.message()
async def on_other(message: Message) -> None:
    await message.answer(
        "أنا دلوقتي بفهم الكلام المكتوب بس 🙏\n"
        "اكتبلي اللي في دماغك وأنا هرد عليك."
    )


# ----------------------------------------------------------------------------
#  سيرفر صحي بسيط (Health server) — Render محتاج البورت مفتوح
# ----------------------------------------------------------------------------
class HealthHandler(BaseHTTPRequestHandler):
    """أي طلب بيرد 200 — ده اللي بيخلي Render يقول إن الخدمة شغالة."""

    def _reply(self, with_body: bool) -> None:
        body = "صديق الشدة شغال ✅".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if with_body:
            self.wfile.write(body)

    def do_GET(self) -> None:      # noqa: N802
        self._reply(True)

    def do_HEAD(self) -> None:     # noqa: N802
        self._reply(False)

    def log_message(self, fmt, *args) -> None:
        """بنخلي سجلات Render نضيفة من طلبات الـ pinger."""
        return


def start_health_server(port: int) -> None:
    """بيفتح السيرفر في ثريد منفصل، والبوت بيكمّل شغله عادي."""
    try:
        httpd = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    except OSError as exc:
        log.warning("مش قادر أفتح البورت %s: %s — البوت هيكمّل من غيره.", port, exc)
        return
    thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="health")
    thread.start()
    log.info("سيرفر الصحة شغال على البورت %s ✅", port)


def build_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    return dispatcher


def check_env() -> list:
    problems = []
    if not BOT_TOKEN:
        problems.append("BOT_TOKEN مش موجود.")
    elif ":" not in BOT_TOKEN:
        problems.append("BOT_TOKEN شكله مش مظبوط (لازم يكون فيه نقطتين رفع : ).")
    if not GEMINI_API_KEY:
        problems.append("GEMINI_API_KEY مش موجود.")
    return problems


def print_setup_help(problems: list) -> None:
    print("\n" + "=" * 62)
    print("  البوت مش هيقدر يقوم — فيه حاجة ناقصة في الإعدادات")
    print("=" * 62)
    for item in problems:
        print("  • " + item)
    print("")
    print("  الحل من الموبايل على Render:")
    print("  1) افتح dashboard.render.com واختار الخدمة بتاعتك.")
    print("  2) من القايمة اللي على الشمال دوس Environment.")
    print("  3) دوس Add variable وضيف الاتنين دول:")
    print("       BOT_TOKEN      = التوكن اللي أخدته من BotFather")
    print("       GEMINI_API_KEY = المفتاح من Google AI Studio")
    print("  4) من زرار الحفظ اختار Save and deploy، واستنى الـ deploy يخلص.")
    print("")
    print("  ⚠️  متحطش التوكن ولا المفتاح في الكود نفسه — Secrets بس.")
    print("=" * 62 + "\n")


async def main() -> None:
    problems = check_env()
    if problems:
        print_setup_help(problems)
        sys.exit(1)

    db_init()
    log.info("قاعدة البيانات جاهزة: %s", DB_PATH)
    start_health_server(PORT)
    log.info("المزود: %s | الموديل: %s | الصور: %s",
             API_BASE_URL, MODEL, "مفتوحة" if ENABLE_IMAGES else "مقفولة")

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=None))
    dispatcher = build_dispatcher()

    try:
        me = await bot.get_me()
        log.info("تمام ✅ متصل بتليجرام باسم @%s", me.username)
    except TelegramUnauthorizedError:
        print("\n" + "=" * 62)
        print("  التوكن غلط ❌")
        print("=" * 62)
        print("  تليجرام رفض BOT_TOKEN.")
        print("  افتح BotFather على تليجرام، اختار بوتك، واعمل:")
        print("     API Token  ->  copy")
        print("  وبعدين حطه في Environment على Render باسم BOT_TOKEN بالظبط،")
        print("  واختار Save and deploy.")
        print("=" * 62 + "\n")
        await bot.session.close()
        sys.exit(1)
    except TelegramNetworkError as exc:
        print("\n" + "=" * 62)
        print("  مش قادر أوصل لتليجرام 📡")
        print("=" * 62)
        print(f"  {exc}")
        print("  اتأكد إن الخدمة شغالة على Render، وجرب Manual Deploy تاني.")
        print("=" * 62 + "\n")
        await bot.session.close()
        sys.exit(1)
    except Exception as exc:
        print("\n" + "=" * 62)
        print("  حصلت مشكلة وأنا ببدأ ❌")
        print("=" * 62)
        print(f"  {exc}")
        print("=" * 62 + "\n")
        await bot.session.close()
        sys.exit(1)

    print("\n  البوت شغال ✅  —  سيب الخدمة شغالة على Render.\n")
    try:
        await dispatcher.start_polling(bot, drop_pending_updates=True)
    finally:
        await bot.session.close()
        if _http is not None and not _http.is_closed:
            await _http.aclose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n  البوت وقف. اعمل Manual Deploy من Render لما تحب تشغله.\n")
