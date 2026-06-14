#!/usr/bin/env python3
"""
DRIP CLIENT RESET BOT v5.2 - الإصدار المخصص لسيرفر Render
يتجاوز Cloudflare باستخدام متصفح Chromium حقيقي وصارم
"""

import os
import sys
import logging
import html
import json
import asyncio
import re
import time
import cloudscraper
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# ===== الإعدادات =====
TELEGRAM_BOT_TOKEN = "7758835459:AAFln9S_7V2wBsjpa5V7J-W93rklmDAjxic"
ADMIN_USER_IDS = []

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.DEBUG)
logger = logging.getLogger(__name__)

def escape_html(text):
    return html.escape(str(text))

def is_admin(user_id):
    return user_id in ADMIN_USER_IDS

# هيدرز المتصفح
REAL_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ar,en-US;en;q=0.9",
    "Content-Type": "application/json",
    "X-Requested-With": "XMLHttpRequest",
}

# ============================================================
# محرك API المتطور المخصص للسيرفر
# ============================================================
class APIEngine:
    SUCCESS = ['success', 'done', 'reset', 'verified']
    ERROR = ['error', 'fail', 'invalid', 'denied', 'not found', 'wrong', 'incorrect', 'expired', 'banned']
    COOLDOWN = ['second', 'segundo', 'cooldown', 'wait']
    
    def __init__(self):
        # محرك البديل
        self.scraper = cloudscraper.create_scraper(browser={'browser': 'chrome', 'platform': 'windows', 'mobile': False}, delay=15)
        self.scraper.headers.update(REAL_HEADERS)
        
        # إعداد DrissionPage لبيئة سيرفر Linux (Render)
        try:
            from DrissionPage import ChromiumOptions
            self.co = ChromiumOptions()
            self.co.set_argument('--headless')  # إجباري على السيرفر
            self.co.set_argument('--no-sandbox')
            self.co.set_argument('--disable-gpu')
            self.co.set_argument('--disable-dev-shm-usage')
            
            # تحديد مسار الكروم الذي سيقوم ملف التثبيت render-build.sh بجلبه
            chrome_path = "/opt/render/project/.render/chrome/opt/google/chrome/google-chrome"
            if os.path.exists(chrome_path):
                self.co.set_browser_path(chrome_path)
            
            self.co.set_user_agent(REAL_HEADERS["User-Agent"])
            self.co.set_timeouts(15, 15, 15)
            self.drission_available = True
            logger.info("✅ محرك DrissionPage جاهز ومعد للسيرفر")
        except Exception as e:
            logger.warning(f"⚠️ فشل إعداد DrissionPage السيرفر: {e}")
            self.drission_available = False
    
    def extract_base_domain(self, url: str) -> str:
        return "/".join(url.split("/")[:3])
    
    def check_json_response(self, raw_text: str, key: str, system_name: str) -> dict:
        text = raw_text.strip()
        
        # رفض الـ HTML قاطعاً لمنع النجاح الوهمي
        if text.startswith('<!') or text.startswith('<html') or (text.startswith('<') and '{' not in text[:100]):
            logger.warning(f"🔴 [HTML مرفوض] {system_name}")
            return {"valid": False, "error": "❌ الموقع محمي أو غير متاح (رد HTML حقيقي)"}
        
        try:
            data = json.loads(text)
        except:
            return {"valid": False, "error": "❌ استجابة غير معروفة (ليست JSON)"}
        
        logger.info(f"📦 [JSON صريح] {system_name}: {json.dumps(data, ensure_ascii=False)[:300]}")
        text_lower = json.dumps(data).lower()
        
        # فحص Cooldown
        for cw in self.COOLDOWN:
            if cw in text_lower:
                nums = re.findall(r'\d+', text)
                cd = int(nums[0]) if nums else 60
                return {"valid": True, "key": key, "cooldown": cd, "message": f"⏳ {cd}ث", "reset_done": False}
        
        # فحص الأخطاء الصريحة
        if isinstance(data, dict):
            for field in ['status', 'success', 'result', 'code', 'error']:
                if field in data:
                    val = str(data[field]).lower()
                    if val in ['error', 'false', '0', 'fail', 'invalid', 'denied', 'not_found']:
                        msg = self._extract_message(data)
                        return {"valid": False, "error": f"❌ {msg[:150]}"}
            
            for ew in self.ERROR:
                if ew in text_lower:
                    msg = self._extract_message(data)
                    return {"valid": False, "error": f"❌ {msg[:150]}"}
        
        # فحص النجاح الحقيقي
        if isinstance(data, dict):
            for field in ['status', 'success', 'result', 'code']:
                if field in data:
                    val = str(data[field]).lower()
                    if val in ['success', 'true', '1', 'ok', 'done', 'yes', 'active', 'valid']:
                        msg = self._extract_message(data)
                        return {"valid": True, "key": key, "source": system_name, "message": f"✅ {msg[:150]}", "reset_done": True}
            
            for sw in self.SUCCESS:
                if sw in text_lower:
                    msg = self._extract_message(data)
                    return {"valid": True, "key": key, "source": system_name, "message": f"✅ {msg[:150]}", "reset_done": True}
        
        return {"valid": False, "error": "❌ استجابة غير متوقعة من السيرفر"}
    
    def _extract_message(self, data) -> str:
        if isinstance(data, dict):
            for key in ['message', 'msg', 'response', 'text', 'info', 'details', 'error', 'reason']:
                if key in data:
                    val = data[key]
                    return val if isinstance(val, str) else json.dumps(val)
        return str(data)[:100]
    
    def reset_key_via_drission(self, url: str, payload: dict, system_name: str, key: str) -> dict:
        if not self.drission_available:
            return None
        try:
            from DrissionPage import ChromiumPage
            page = ChromiumPage(self.co)
            base_url = self.extract_base_domain(url)
            page.get(base_url)
            time.sleep(4)  # انتظار حل حماية المتصفح التلقائية
            
            # تمرير كود الـ Fetch الآمن لمنع مشاكل كسر الجافاسكريبت
            js_code = f"""
            (async () => {{
                try {{
                    const payloadData = {json.dumps(payload)};
                    const r = await fetch("{url}", {{
                        method: "POST",
                        headers: {{"Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest"}},
                        body: JSON.stringify(payloadData)
                    }});
                    return await r.text();
                }} catch(e) {{ return "FETCH_ERROR: " + e.message; }}
            }})();
            """
            raw_text = page.run_js(js_code)
            page.quit()
            
            if raw_text.startswith("FETCH_ERROR"):
                return {"valid": False, "error": f"❌ {raw_text}"}
            
            return self.check_json_response(raw_text, key, system_name)
        except Exception as e:
            return {"valid": False, "error": f"❌ متصفح السيرفر: {str(e)[:50]}"}
    
    def reset_key_via_cloudscraper(self, url: str, payload: dict, system_name: str, key: str) -> dict:
        try:
            base_url = self.extract_base_domain(url)
            self.scraper.get(base_url, timeout=10)
            resp = self.scraper.post(url, json=payload, timeout=15)
            return self.check_json_response(resp.text, key, system_name)
        except Exception as e:
            return {"valid": False, "error": f"❌ اتصال احتياطي: {str(e)[:50]}"}
    
    def reset_key(self, url: str, payload: dict, system_name: str, key: str) -> dict:
        if self.drission_available:
            res = self.reset_key_via_drission(url, payload, system_name, key)
            if res and (res.get("valid") or "حقيقي" not in res.get("error", "")):
                return res
        return self.reset_key_via_cloudscraper(url, payload, system_name, key)

engine = APIEngine()

# ===== أنظمة التحقق =====
async def check_hg_cheats(key):
    engine.scraper.headers.update({"Referer": "https://hgcheats.com/", "Origin": "https://hgcheats.com"})
    for u, p, n in [("https://hgcheats.com/api/reset", {"username": key}, "HG1"), ("https://hgcheats.com/api/reset", {"key": key}, "HG2")]:
        res = engine.reset_key(u, p, f"HG_{n}", key)
        if res.get("valid"): return res
    return res

async def check_drip_client(key):
    engine.scraper.headers.update({"Referer": "https://dripclient.hgcheats.com/", "Origin": "https://dripclient.hgcheats.com"})
    for u, p, n in [("https://dripclient.hgcheats.com/api/reset", {"username": key}, "DRIP1"), ("https://dripclient.hgcheats.com/api/reset", {"key": key}, "DRIP2")]:
        res = engine.reset_key(u, p, f"DRIP_{n}", key)
        if res.get("valid"): return res
    return res

async def check_br_mods(key):
    engine.scraper.headers.update({"Referer": "https://www.brmods.hgcheats.com/", "Origin": "https://www.brmods.hgcheats.com"})
    return engine.reset_key("https://www.brmods.hgcheats.com/api/reset", {"username": key}, "BRMODS", key)

# ===== البوت ووظائفه =====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    status = "DrissionPage 🌐 (Render Server)" if engine.drission_available else "Cloudscraper ⚠️"
    await update.message.reply_text(
        f"🎯 <b>DRIP CLIENT RESET BOT v5.2</b>\n━━━━━━━━━━━━━━━━━━━━━━\n"
        f"⚙️ <b>البيئة:</b> {status}\n📌 أرسل مفتاحاً من 10 أرقام لبدء فحص HWID الصارم بدون نتائج وهمية.",
        parse_mode="HTML"
    )

async def handle_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    key = update.message.text.strip()
    if not key.isdigit() or len(key) != 10:
        await update.message.reply_text("❌ <b>صيغة خاطئة!</b> المفتاح يجب أن يكون 10 أرقام فقط (بدون حروف).", parse_mode="HTML")
        return
    
    keyboard = [
        [InlineKeyboardButton("1️⃣ HG Cheats", callback_data=f"hg_{key}"), InlineKeyboardButton("2️⃣ Drip Client", callback_data=f"drip_{key}")],
        [InlineKeyboardButton("3️⃣ BR Mods", callback_data=f"br_{key}"), InlineKeyboardButton("🔍 الكل", callback_data=f"all_{key}")],
        [InlineKeyboardButton("❌ إلغاء", callback_data="cancel")]
    ]
    await update.message.reply_text(f"🔑 المفتاح: <code>{key}</code>\n\nاختر النظام المستهدف للتعديل وإعادة التعيين:", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard))

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    
    if data == "cancel":
        await query.edit_message_text("❌ تم الإلغاء.")
        return
        
    if data.startswith("hg_") or data.startswith("drip_") or data.startswith("br_") or data.startswith("all_"):
        system, key = data.split("_", 1)
        await query.edit_message_text(f"🔍 <b>جارٍ جلب البيانات وحل الحماية عبر المتصفح السحابي...</b>\n🔑 {key}", parse_mode="HTML")
        
        if system == "hg": res, s_name = await check_hg_cheats(key), "HG Cheats"
        elif system == "drip": res, s_name = await check_drip_client(key), "Drip Client"
        elif system == "br": res, s_name = await check_br_mods(key), "BR Mods"
        else:
            res = await check_hg_cheats(key)
            if not res.get("valid"): res = await check_drip_client(key)
            if not res.get("valid"): res = await check_br_mods(key)
            s_name = "All Systems"
            
        if res.get("valid"):
            msg = f"✅ <b>تم التحقق بنجاح!</b>\n━━━━━━━━━━━━━━━━\n🔑 <code>{key}</code>\n📌 النظام: {s_name}\n"
            if res.get("cooldown"): msg += f"⏳ تهدئة الحماية: {res['cooldown']}ث\n"
            msg += "━━━━━━━━━━━━━━━━"
            keyboard = [[InlineKeyboardButton("🔄 إعادة تعيين HWID", callback_data=f"do_reset_{system}_{key}")]]
            await query.edit_message_text(msg, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            await query.edit_message_text(f"❌ <b>فشل التحقق</b>\n━━━━━━━━━━━━━━━━\n🔑 <code>{key}</code>\n📌 {s_name}\n{escape_html(res.get('error', '❌ خطأ في الاستجابة'))}\n━━━━━━━━━━━━━━━━", parse_mode="HTML")

    if data.startswith("do_reset_"):
        _, _, system, key = data.split("_", 3)
        await query.edit_message_text(f"🔄 <b>جافا سكريبت: يتم مسح الـ HWID الآن...</b>\n🔑 {key}", parse_mode="HTML")
        res = await check_hg_cheats(key) if system == "hg" else (await check_drip_client(key) if system == "drip" else await check_br_mods(key))
        
        if res.get("valid") and res.get("reset_done"):
            msg = f"✅ <b>تمت إعادة تعيين HWID بنجاح!</b>\n━━━━━━━━━━━━━━━━\n🔑 <code>{key}</code>\n🔄 تم مسح كاش الجهاز القديم تلقائياً.\n━━━━━━━━━━━━━━━━"
        elif res.get("cooldown"):
            msg = f"⏳ <b>تنبيه فترة التهدئة!</b>\n━━━━━━━━━━━━━━━━\n🔑 <code>{key}</code>\n⏱️ انتظر {res['cooldown']} ثانية قبل المحاولة مجدداً.\n━━━━━━━━━━━━━━━━"
        else:
            msg = f"❌ <b>فشل في السيرفر</b>\n━━━━━━━━━━━━━━━━\n🔑 <code>{key}</code>\n❌ السبب: {escape_html(res.get('error', 'خطأ غير معروف'))}\n━━━━━━━━━━━━━━━━"
        await query.edit_message_text(msg, parse_mode="HTML")

def main():
    # توكن مدمج تلقائياً
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_key))
    app.add_handler(CallbackQueryHandler(button_handler))
    logger.info("🚀 البوت انطلق بنجاح على سيرفر Render السحابي")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
