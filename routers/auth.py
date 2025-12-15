import os
import json
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, JSONResponse
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from google.auth.transport.requests import Request as GoogleRequest

# 允許 HTTP 測試
os.environ['OAUTHLIB_RELAX_TOKEN_SCOPE'] = '1'

router = APIRouter(prefix="/api/auth", tags=["auth"])

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CREDENTIALS_FILE = os.path.join(BASE_DIR, 'credentials.json')
# ★ 萬能鑰匙：誰登入就存這裡，直接覆蓋
TOKEN_FILE = os.path.join(BASE_DIR, 'token.json')

SCOPES = [
    'https://www.googleapis.com/auth/drive',
    'https://www.googleapis.com/auth/youtube',
    'https://www.googleapis.com/auth/calendar',
    'https://www.googleapis.com/auth/userinfo.profile',
    'https://www.googleapis.com/auth/userinfo.email',
    'openid'
]

# ★ 請確認這跟 Google Console 設定一致 ★
APP_URL = "http://127.0.0.1:8000"
REDIRECT_URI = f"{APP_URL}/api/auth/callback"

@router.get("/login")
async def login():
    if not os.path.exists(CREDENTIALS_FILE):
        return JSONResponse({"error": "找不到 credentials.json"}, 500)
    
    try:
        # 1. 建立 Web 授權流程
        flow = Flow.from_client_secrets_file(
            CREDENTIALS_FILE, 
            scopes=SCOPES, 
            redirect_uri=REDIRECT_URI
        )
        
        # 2. 產生網址 (強制顯示同意畫面以取得 Refresh Token)
        url, state = flow.authorization_url(
            access_type='offline', 
            include_granted_scopes='true',
            prompt='consent'
        )
        
        # 3. 回傳網址給前端跳轉 (這是修復登入卡死的關鍵)
        return {"status": "redirect", "url": url}
    except Exception as e:
        return JSONResponse({"error": str(e)}, 500)

@router.get("/callback")
async def auth_callback(request: Request):
    code = request.query_params.get('code')
    if not code: return JSONResponse({"error": "No code"}, 400)

    try:
        # 1. 用 Code 換 Token
        flow = Flow.from_client_secrets_file(
            CREDENTIALS_FILE, 
            scopes=SCOPES, 
            redirect_uri=REDIRECT_URI
        )
        flow.fetch_token(code=code)
        creds = flow.credentials
        
        # 2. ★ 暴力存檔：直接覆蓋 token.json ★
        if os.path.exists(TOKEN_FILE):
            try: os.remove(TOKEN_FILE)
            except: pass
            
        with open(TOKEN_FILE, 'w') as token:
            token.write(creds.to_json())
            token.flush()
            os.fsync(token.fileno()) # 強制寫入硬碟
        
        print(f"✅ 登入成功！Token 已更新")

        return RedirectResponse(url="/")
        
    except Exception as e:
        print(f"❌ 登入失敗: {e}")
        return JSONResponse({"error": str(e)}, 500)

@router.get("/user")
async def get_user_info(request: Request):
    # 檢查是否有 token.json
    if not os.path.exists(TOKEN_FILE):
        return JSONResponse({"logged_in": False})
    
    try:
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
        # 自動刷新 Token
        if creds.expired and creds.refresh_token:
            creds.refresh(GoogleRequest())
            with open(TOKEN_FILE, 'w') as token:
                token.write(creds.to_json())
        
        # 直接問 Google 拿資料 (最準確)
        service = build('oauth2', 'v2', credentials=creds)
        info = service.userinfo().get().execute()

        return JSONResponse({
            "logged_in": True, 
            "info": {
                "name": info.get('name'),
                "email": info.get('email'),
                "picture": info.get('picture')
            }
        })
    except:
        return JSONResponse({"logged_in": False})

@router.get("/logout")
async def logout(request: Request):
    # 刪除檔案 (斷開與 Google 的連結)
    if os.path.exists(TOKEN_FILE):
        try: os.remove(TOKEN_FILE)
        except: pass
    return {"status": "logged_out"}