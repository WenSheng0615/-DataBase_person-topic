let ws;
let deleteTargetId = null;

// 確保 QRCode 函式庫已載入
if (!window.QRCode) {
    const script = document.createElement('script');
    script.src = "https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js";
    document.head.appendChild(script);
}

document.addEventListener('DOMContentLoaded', () => {
    initChat();
    injectCustomModal(); // 注入美型彈窗
});

function initChat() {
    loadChatHistory();
    connectWebSocket();
}

// 1. WebSocket 連線
function connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/api/chat/ws`;

    console.log("連線 WebSocket:", wsUrl);
    ws = new WebSocket(wsUrl);

    ws.onmessage = (event) => {
        try {
            const payload = JSON.parse(event.data);
            if (payload.type === 'new_message') {
                renderMessage(payload.data);
            } else if (payload.type === 'system' && payload.action === 'reload') {
                loadChatHistory();
            }
        } catch (e) { console.error(e); }
    };

    ws.onclose = () => setTimeout(connectWebSocket, 3000);
}

// 2. 發送訊息
async function sendChat() {
    const input = document.getElementById('chat-input');
    const content = input.value.trim();
    if (!content) return;

    input.value = '';
    const btn = document.querySelector('.btn-send');
    if (btn) {
        btn.style.transform = "scale(0.9)";
        setTimeout(() => btn.style.transform = "scale(1)", 150);
    }

    try {
        await fetch(`/api/chat/send?content=${encodeURIComponent(content)}`, { method: 'POST' });
    } catch (e) { alert("發送失敗"); }
}

// 3. 渲染訊息 (含縮圖、刪除按鈕)
function renderMessage(msg, autoScroll = true) {
    const container = document.getElementById('chat-messages');
    if (!container) return;

    // 移除空狀態 (小飛機)
    const empty = container.querySelector('.chat-empty-state');
    if (empty) empty.remove();

    const wrapper = document.createElement('div');
    wrapper.className = 'msg-wrapper';

    let contentHtml = '';
    const content = msg.content;
    const lower = content.toLowerCase();

    // 縮圖與連結判斷
    if (lower.match(/\.(jpeg|jpg|gif|png|webp)$/) != null) {
        contentHtml = `
            <a href="${content}" target="_blank">
                <img src="${content}" style="max-width: 200px; border-radius: 8px; margin-top: 5px;" onload="scrollToBottom()">
            </a>`;
    }
    else if (lower.includes('youtube.com') || lower.includes('youtu.be')) {
        const videoId = getYouTubeID(content);
        if (videoId) {
            contentHtml = `
                <div style="margin-top: 5px;">
                    <a href="${content}" target="_blank">
                        <img src="https://img.youtube.com/vi/${videoId}/hqdefault.jpg" style="width: 200px; border-radius: 8px;">
                        <div style="font-size: 12px; color: #888; margin-top:2px;"><i class="fa-brands fa-youtube"></i> 點擊播放</div>
                    </a>
                </div>`;
        } else {
            contentHtml = `<a href="${content}" target="_blank" style="color: #4facfe; text-decoration: underline;">${content}</a>`;
        }
    }
    else {
        if (content.startsWith('http')) {
            contentHtml = `<a href="${content}" target="_blank" style="color: #4facfe; text-decoration: underline;">${content}</a>`;
        } else {
            contentHtml = content.replace(/</g, "&lt;").replace(/>/g, "&gt;");
        }
    }

    // 刪除按鈕
    wrapper.innerHTML = `
        <div class="msg-actions">
            <button class="msg-btn del" onclick="openDeleteModal('${msg.id}')" title="刪除">
                <i class="fa-solid fa-trash"></i>
            </button>
        </div>
        <div class="msg-bubble text-card">
            ${contentHtml}
        </div>
        <div class="msg-time">${msg.time}</div>
    `;

    container.appendChild(wrapper);
    if (autoScroll) scrollToBottom();
}

// 4. 清空按鈕功能
function clearAllChat() {
    deleteTargetId = 'ALL';
    const modal = document.getElementById('custom-delete-modal');
    const msg = document.getElementById('custom-delete-msg');
    if (modal && msg) {
        msg.innerText = "確定要清空所有聊天紀錄嗎？";
        modal.style.display = 'flex';
    }
}

// 5. ★★★ 載入紀錄 (關鍵修正：找回小飛機) ★★★
async function loadChatHistory() {
    try {
        const res = await fetch('/api/chat/history');
        const data = await res.json();
        const container = document.getElementById('chat-messages');
        container.innerHTML = '';

        if (data.messages && data.messages.length > 0) {
            data.messages.forEach(msg => renderMessage(msg, false));
            scrollToBottom();
        } else {
            // ★ 這裡改回了原本的設計 ★
            container.innerHTML = `
                <div class="chat-empty-state">
                    <div class="chat-empty-content">
                        <div class="empty-icon"><i class="fa-solid fa-paper-plane"></i></div>
                        <div class="empty-text">跨裝置傳送門</div>
                        <div class="empty-sub">手機掃描 QR Code，即刻傳送文字與圖片</div>
                        <button class="empty-btn" onclick="showQrCode()">
                            <i class="fa-solid fa-qrcode"></i> 手機連線
                        </button>
                    </div>
                </div>`;
        }
    } catch (e) { console.error(e); }
}

function scrollToBottom() {
    const container = document.getElementById('chat-messages');
    if (container) container.scrollTop = container.scrollHeight;
}

// 6. QR Code (抓本機 IP)
async function showQrCode() {
    const modal = document.getElementById('qr-modal');
    const container = document.getElementById('qrcode-container');
    if (!modal || !container) return;

    modal.style.display = 'flex';
    container.innerHTML = '載入中...';

    try {
        const res = await fetch('/api/chat/ip');
        const data = await res.json();
        const connectUrl = data.url;

        container.innerHTML = '';
        if (typeof QRCode !== 'undefined') {
            new QRCode(container, {
                text: connectUrl,
                width: 180,
                height: 180,
                colorDark: "#000000",
                colorLight: "#ffffff",
                correctLevel: QRCode.CorrectLevel.H
            });
        }

        const redText = modal.querySelector(".text-danger");
        if (redText) {
            redText.className = "";
            redText.style.color = "white";
            redText.innerText = connectUrl;
        }

        const hintText = modal.querySelector(".text-muted");
        if (hintText) hintText.innerText = "請確保手機與電腦連線至同一 Wi-Fi";

    } catch (e) {
        container.innerHTML = "取得 IP 失敗";
    }
}

function closeQrModal() {
    const modal = document.getElementById('qr-modal');
    if (modal) modal.style.display = 'none';
}

function getYouTubeID(url) {
    const regExp = /^.*(youtu.be\/|v\/|u\/\w\/|embed\/|watch\?v=|&v=)([^#&?]*).*/;
    const match = url.match(regExp);
    return (match && match[2].length === 11) ? match[2] : null;
}

// 7. 美型彈窗
function injectCustomModal() {
    if (document.getElementById('custom-delete-modal')) return;
    const modalHtml = `
    <div id="custom-delete-modal" style="display: none; position: fixed; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0, 0, 0, 0.6); backdrop-filter: blur(5px); z-index: 10000; justify-content: center; align-items: center;">
        <div style="background: rgba(40, 40, 40, 0.95); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 12px; padding: 25px; width: 320px; text-align: center; box-shadow: 0 10px 30px rgba(0,0,0,0.5); color: white;">
            <div style="font-size: 18px; font-weight: bold; margin-bottom: 10px;">確認操作</div>
            <div id="custom-delete-msg" style="font-size: 14px; color: #ccc; margin-bottom: 25px;">確定執行？</div>
            <div style="display: flex; gap: 10px; justify-content: center;">
                <button onclick="closeDeleteModal()" style="background: transparent; border: 1px solid #555; color: #fff; padding: 8px 20px; border-radius: 6px; cursor: pointer;">取消</button>
                <button onclick="confirmDelete()" style="background: #ff4d4f; border: none; color: #fff; padding: 8px 20px; border-radius: 6px; cursor: pointer; font-weight: bold;">確定</button>
            </div>
        </div>
    </div>`;
    document.body.insertAdjacentHTML('beforeend', modalHtml);
}

function openDeleteModal(msgId) {
    deleteTargetId = msgId;
    const modal = document.getElementById('custom-delete-modal');
    const msg = document.getElementById('custom-delete-msg');
    if (modal && msg) {
        msg.innerText = "確定要刪除這則訊息嗎？";
        modal.style.display = 'flex';
    }
}

function closeDeleteModal() {
    const modal = document.getElementById('custom-delete-modal');
    if (modal) modal.style.display = 'none';
    deleteTargetId = null;
}

async function confirmDelete() {
    if (!deleteTargetId) return;
    if (deleteTargetId === 'ALL') {
        await fetch('/api/chat/clear', { method: 'POST' });
    } else {
        const fd = new FormData();
        fd.append('msg_id', deleteTargetId);
        await fetch('/api/chat/delete', { method: 'POST', body: fd });
    }
    closeDeleteModal();
}