import re
import json
from workers import WorkerEntrypoint, Response, Request
from urllib.parse import urlparse, parse_qs

class Default(WorkerEntrypoint):
    async def fetch(self, request: Request, env):
        # فقط GET رو هندل کن (POST برای تلگرام webhook اگر بخوای)
        if request.method == س"GET":
            # استخراج URL از query params
            url_params = parse_qs(urlparse(str(request.url)).query)
            youtube_url = url_params.get("url", [None])[0]
            
            if not youtube_url:
                return Response(json.dumps({"error": "لینک یوتیوب نامعتبر است!"}), status=400, headers={"Content-Type": "application/json"})
            
            video_id = self.extract_video_id(youtube_url)
            if not video_id:
                return Response(json.dumps({"error": "شناسه ویدیو معتبر نیست!"}), status=400, headers={"Content-Type": "application/json"})
            
            thumbnail_url = await self.get_best_thumbnail(video_id)
            if not thumbnail_url:
                return Response(json.dumps({"error": "تامبنیل پیدا نشد! (ویدیو خصوصی یا حذف شده؟)"}), status=400, headers={"Content-Type": "application/json"})
            
            # برگردون JSON با URL (برای دانلود دستی) یا redirect
            result = {
                "success": True,
                "video_id": video_id,
                "thumbnail_url": thumbnail_url,
                "message": f"دانلود کن: {thumbnail_url}"
            }
            
            # اگر بخوای redirect کنه به تامبنیل (برای دانلود مستقیم):
            # return Response(None, status=302, headers={"Location": thumbnail_url})
            
            return Response(json.dumps(result, ensure_ascii=False), status=200, headers={"Content-Type": "application/json"})
        
        # اختیاری: اگر webhook تلگرام باشه (POST از تلگرام)
        elif request.method == "POST" and env.BOT_TOKEN:  # BOT_TOKEN رو از secrets ست کن
            update = await request.json()
            if "message" in update and "text" in update["message"]:
                message_text = update["message"]["text"]
                chat_id = update["message"]["chat"]["id"]
                
                # چک کن اگر لینک یوتیوب باشه (ساده: اگر youtube.com تو متن باشه)
                if "youtube.com" in message_text or "youtu.be" in message_text:
                    video_id = self.extract_video_id(message_text)
                    if video_id:
                        thumbnail_url = await self.get_best_thumbnail(video_id)
                        if thumbnail_url:
                            # sendPhoto به تلگرام
                            api_url = f"https://api.telegram.org/bot{env.BOT_TOKEN}/sendPhoto"
                            payload = {
                                "chat_id": chat_id,
                                "photo": thumbnail_url,
                                "caption": f"تامبنیل ویدیو {video_id}"
                            }
                            api_request = await env.fetch(
                                api_url,
                                method="POST",
                                headers={"Content-Type": "application/json"},
                                body=json.dumps(payload)
                            )
                            if not api_request.ok:
                                await env.fetch(f"https://api.telegram.org/bot{env.BOT_TOKEN}/sendMessage", method="POST", headers={"Content-Type": "application/json"}, body=json.dumps({"chat_id": chat_id, "text": "خطا در ارسال تامبنیل!"}))
                
                return Response("OK", status=200)
        
        return Response("Method not allowed", status=405)

    def extract_video_id(self, youtube_url):
        """ استخراج Video ID از لینک‌های یوتیوب (عادی + لایو) """
        patterns = [
            r"youtube\.com/watch\?v=([^&]+)",  # لینک استاندارد
            r"youtu\.be/([^?]+)",              # لینک کوتاه
            r"youtube\.com/embed/([^?]+)",      # لینک iframe
            r"youtube\.com/live/([^?]+)",       # لینک‌های Live جدید
        ]
        for pattern in patterns:
            match = re.search(pattern, youtube_url)
            if match:
                return match.group(1)
        return None

    async def get_best_thumbnail(self, video_id):
        """ بررسی و انتخاب بهترین تامبنیل موجود (لایو یا معمولی) """
        possible_thumbnails = [
            f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg",  # کیفیت بالا
            f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg",  # کیفیت معمولی
            f"https://i.ytimg.com/vi/{video_id}/sddefault_live.jpg",  # تامبنیل لایو
        ]

        for thumb_url in possible_thumbnails:
            # HEAD request با env.fetch
            head_request = await self.env.fetch(thumb_url, method="HEAD")
            if head_request.status == 200:
                return thumb_url
        
        return None

# اجرا
app = Default()