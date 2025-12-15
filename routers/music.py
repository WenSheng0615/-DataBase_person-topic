import os
import json
from fastapi import APIRouter, Form
from fastapi.responses import JSONResponse
import redis
import yt_dlp
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

router = APIRouter(prefix="/api/music", tags=["music"])

# Redis 連線
r = redis.Redis(
    host='redis-11812.c326.us-east-1-3.ec2.cloud.redislabs.com',
    port=11812,
    decode_responses=True,
    username="default",
    password="peayWIVDRyeiuuVFDTeBE3T7Ia75H4wT",
    socket_timeout=5
)

# 路徑設定
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN_FILE = os.path.join(BASE_DIR, 'token.json')
FFMPEG_PATH = os.path.join(BASE_DIR, 'ffmpeg.exe')

if os.path.exists(FFMPEG_PATH):
    print(f"✅ [Music] FFmpeg 準備就緒")
else:
    print(f"⚠️ [Music] 找不到 FFmpeg，串流將無法運作！")

def get_youtube_service():
    if not os.path.exists(TOKEN_FILE): return None
    try:
        creds = Credentials.from_authorized_user_file(TOKEN_FILE)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open(TOKEN_FILE, 'w') as token:
                token.write(creds.to_json())
        return build('youtube', 'v3', credentials=creds)
    except: return None

@router.get("/stream")
async def get_audio_stream(video_id: str):
    print(f"🎵 正在解析: {video_id} ...")
    try:
        ydl_opts = {
            'format': 'bestaudio/best',
            'noplaylist': True,
            'quiet': True,
            'skip_download': True,
            'ffmpeg_location': FFMPEG_PATH
        }
        
        url = f"https://www.youtube.com/watch?v={video_id}"
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return JSONResponse({
                "url": info['url'], 
                "title": info['title'], 
                "thumbnail": info.get('thumbnail'),
                "duration": info.get('duration')
            })
    except Exception as e:
        print(f"❌ 解析失敗: {e}")
        return JSONResponse({"error": str(e)}, 500)

@router.get("/search")
async def search_youtube(query: str):
    cache_key = f"yt:search:{query}"
    try:
        if r.exists(cache_key):
            return JSONResponse({"items": json.loads(r.get(cache_key))})
    except: pass

    try:
        service = get_youtube_service()
        if not service: return JSONResponse({"error": "未登入"}, 401)
        
        req = service.search().list(part="snippet", maxResults=20, q=query, type="video")
        res = req.execute()
        
        items = []
        for i in res.get('items', []):
            try:
                # 安全讀取縮圖
                thumbs = i['snippet'].get('thumbnails', {})
                thumb_url = thumbs.get('medium', {}).get('url') or thumbs.get('default', {}).get('url') or ''
                
                items.append({
                    'id': i['id']['videoId'],
                    'title': i['snippet']['title'],
                    'thumbnail': thumb_url,
                    'channel': i['snippet']['channelTitle']
                })
            except: continue
        
        try: r.set(cache_key, json.dumps(items), ex=86400)
        except: pass

        return JSONResponse({"items": items})
    except Exception as e: return JSONResponse({"error": str(e)}, 500)

@router.get("/playlists")
async def get_my_playlists():
    try:
        service = get_youtube_service()
        if not service: return JSONResponse({"error": "未登入"}, 401)
        
        # 這裡可能會失敗 (如果沒有頻道)
        req = service.playlists().list(part="snippet,contentDetails", mine=True, maxResults=50)
        res = req.execute()
        
        playlists = []
        for i in res.get('items', []):
            try:
                # ★★★ 關鍵修正：安全讀取縮圖，防止 500 錯誤 ★★★
                snippet = i.get('snippet', {})
                thumbs = snippet.get('thumbnails', {})
                # 優先用 medium，沒有就用 default，再沒有就給空字串
                thumb_url = thumbs.get('medium', {}).get('url') or thumbs.get('default', {}).get('url') or ''
                
                playlists.append({
                    'id': i['id'], 
                    'title': snippet.get('title', '未命名歌單'), 
                    'thumbnail': thumb_url, 
                    'count': i['contentDetails']['itemCount']
                })
            except Exception as item_error:
                print(f"⚠️ 跳過一個有問題的歌單: {item_error}")
                continue

        return JSONResponse({"playlists": playlists})
    except Exception as e:
        print(f"❌ 讀取歌單失敗 (可能是沒有 YouTube 頻道): {e}")
        # 發生錯誤回傳空列表，不要報錯
        return JSONResponse({"playlists": []})

@router.get("/playlist/items")
async def get_playlist_items(playlist_id: str):
    try:
        service = get_youtube_service()
        req = service.playlistItems().list(part="snippet,id", playlistId=playlist_id, maxResults=50)
        res = req.execute()
        items = []
        for i in res.get('items', []):
            try:
                snippet = i.get('snippet', {})
                # 排除已刪除的影片 (沒有 videoOwnerChannelTitle)
                if 'videoOwnerChannelTitle' in snippet:
                    thumbs = snippet.get('thumbnails', {})
                    thumb_url = thumbs.get('medium', {}).get('url') or thumbs.get('default', {}).get('url') or ''
                    
                    items.append({
                        'id': snippet['resourceId']['videoId'], 
                        'itemId': i['id'], 
                        'title': snippet.get('title'), 
                        'thumbnail': thumb_url, 
                        'channel': snippet.get('videoOwnerChannelTitle')
                    })
            except: continue
        return JSONResponse({"items": items})
    except Exception as e: return JSONResponse({"error": str(e)}, 500)

@router.post("/playlist/add_song")
async def add_song_to_playlist(playlist_id: str=Form(...), video_id: str=Form(...)):
    try:
        service = get_youtube_service()
        service.playlistItems().insert(part="snippet", body={"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}}).execute()
        return {"status": "success"}
    except Exception as e: return JSONResponse({"error": str(e)}, 500)

@router.post("/playlist/remove_song")
async def remove_song_from_playlist(item_id: str=Form(...)):
    try:
        service = get_youtube_service()
        service.playlistItems().delete(id=item_id).execute()
        return {"status": "success"}
    except Exception as e: return JSONResponse({"error": str(e)}, 500)

@router.get("/user")
async def get_user_info():
    try:
        from routers.auth import get_creds
        from googleapiclient.discovery import build
        creds = get_creds()
        if not creds: return JSONResponse({"error": "未登入"})
        service = build('oauth2', 'v2', credentials=creds)
        info = service.userinfo().get().execute()
        return JSONResponse({"info": info})
    except: return JSONResponse({"error": "Failed"})

@router.get("/history")
async def get_history():
    try:
        data = r.lrange("user:music:history", 0, 49)
        return JSONResponse({"history": [json.loads(h) for h in data]})
    except: return JSONResponse({"history": []})

@router.post("/history/add")
async def add_history(id: str=Form(...), title: str=Form(...), channel: str=Form(...), thumbnail: str=Form(...)):
    try:
        item = json.dumps({"id": id, "title": title, "channel": channel, "thumbnail": thumbnail})
        r.lrem("user:music:history", 0, item)
        r.lpush("user:music:history", item)
        r.ltrim("user:music:history", 0, 49)
        return {"status": "success"}
    except: return {"status": "error"}