from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Form
import redis.asyncio as redis
import json
import asyncio
import time
import socket # ★ 新增：用來抓本機 IP
import os

router = APIRouter(prefix="/api/chat", tags=["chat"])

# Redis 設定
REDIS_URL = os.getenv("REDIS_URL", "redis://default:peayWIVDRyeiuuVFDTeBE3T7Ia75H4wT@redis-11812.c326.us-east-1-3.ec2.cloud.redislabs.com:11812")
r = redis.from_url(REDIS_URL, decode_responses=True)

# --- ★ 新增：抓取本機區域網路 IP (給 QR Code 用) ---
def get_local_ip():
    try:
        # 建立一個 UDP 連線來測試對外 IP (不會真的傳送資料)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"

@router.get("/ip")
async def get_ip_address():
    """回傳電腦在 Wi-Fi 中的 IP，例如 192.168.1.10"""
    ip = get_local_ip()
    # 假設本機跑在 port 8000 (FastAPI 預設)
    # 如果您部署到 Render，這個邏輯其實也沒關係，因為 Render 有自己的網域
    return {"ip": ip, "url": f"http://{ip}:8000"}

# --- 1. 發送訊息 ---
@router.post("/send")
async def send_message(content: str):
    if not content.strip():
        return {"status": "empty"}

    msg_id = str(int(time.time() * 1000))
    timestamp = time.strftime("%H:%M", time.localtime())
    
    # 智慧判斷類型
    msg_type = "text"
    content_lower = content.lower()
    if content_lower.endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp')):
        msg_type = "image"
    elif "youtube.com" in content_lower or "youtu.be" in content_lower:
        msg_type = "video"
    elif content_lower.startswith("http"):
        msg_type = "link"

    message_data = {
        "id": msg_id,
        "type": msg_type, 
        "content": content,
        "time": timestamp,
        "user_id": "User"
    }
    
    await r.rpush("chat:history", json.dumps(message_data))
    await r.ltrim("chat:history", -50, -1)

    ws_payload = json.dumps({
        "type": "new_message",
        "data": message_data
    })
    await r.publish("chat_channel", ws_payload)

    return {"status": "sent", "msg_id": msg_id}

# --- 2. WebSocket 連線 ---
@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    pubsub = r.pubsub()
    
    try:
        await pubsub.subscribe("chat_channel")
        
        async def reader():
            try:
                while True:
                    message = await pubsub.get_message(ignore_subscribe_messages=True)
                    if message:
                        await websocket.send_text(message['data'])
                    await asyncio.sleep(0.01)
            except:
                pass

        task = asyncio.create_task(reader())

        while True:
            await websocket.receive_text()

    except WebSocketDisconnect:
        pass
    finally:
        try:
            task.cancel()
            await pubsub.unsubscribe("chat_channel")
        except: pass

# --- 3. 歷史紀錄 ---
@router.get("/history")
async def get_history():
    raw_messages = await r.lrange("chat:history", 0, -1)
    messages = [json.loads(m) for m in raw_messages]
    return {"messages": messages}

# --- 4. 清空紀錄 ---
@router.post("/clear")
async def clear_history():
    await r.delete("chat:history")
    await r.publish("chat_channel", json.dumps({"type": "system", "action": "reload"}))
    return {"status": "cleared"}

# --- 5. 刪除單條訊息 ---
@router.post("/delete")
async def delete_message(msg_id: str = Form(...)):
    raw_messages = await r.lrange("chat:history", 0, -1)
    target_msg = None
    for raw in raw_messages:
        msg = json.loads(raw)
        if msg.get("id") == msg_id:
            target_msg = raw
            break
            
    if target_msg:
        await r.lrem("chat:history", 1, target_msg)
        await r.publish("chat_channel", json.dumps({"type": "system", "action": "reload"}))
        return {"status": "deleted"}
        
    return {"status": "not_found"}

# --- 6. 編輯訊息 (保留介面) ---
@router.post("/edit")
async def edit_message(msg_id: str = Form(...), new_content: str = Form(...)):
    return {"status": "edited"}