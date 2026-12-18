"""LINKDROP Web: single-process, temporary browser-to-browser file transfer."""
import base64
import io
import os
import secrets
import tempfile
import threading
import shutil
import time
from pathlib import Path
from urllib.parse import quote

import qrcode
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
TTL = 600
MAX_ACTIVE_SESSIONS_PER_OWNER = 5
MAX_PENDING_PER_SESSION = 5
MAX_TOTAL_STORED_BYTES = 400 * 1024 * 1024
MAX_ACTIVE_UPLOADS = 3
BLOCKED_EXTENSIONS = {".exe", ".bat", ".cmd", ".com", ".scr", ".ps1", ".vbs", ".js", ".jar", ".msi", ".sh", ".app", ".hta", ".wsf", ".reg", ".dmg", ".pkg"}
MAX_SIZE = 100 * 1024 * 1024
TEMP = Path(tempfile.mkdtemp(prefix="linkdrop-web-"))
sessions = {}
pending = {}
owners = {}
lock = threading.RLock()
upload_slots = threading.BoundedSemaphore(MAX_ACTIVE_UPLOADS)
PUBLIC_BASE_URL = os.environ.get("LINKDROP_PUBLIC_URL", "").rstrip("/")


def cleanup():
    now = time.time()
    with lock:
        for owner, expires in list(owners.items()):
            if expires <= now:
                owners.pop(owner, None)
        for token, item in list(sessions.items()):
            if item["expires"] <= now:
                sessions.pop(token, None)
                if item["mode"] == "download":
                    Path(item["path"]).unlink(missing_ok=True)
        for key, item in list(pending.items()):
            if item["created"] + TTL <= now or item["token"] not in sessions:
                pending.pop(key, None)
                Path(item["path"]).unlink(missing_ok=True)


def cleanup_loop():
    while True:
        time.sleep(30)
        try:
            cleanup()
        except Exception:
            pass


@app.on_event("startup")
def start_cleanup():
    threading.Thread(target=cleanup_loop, daemon=True).start()


def ensure_session_capacity(owner):
    with lock:
        active = sum(1 for item in sessions.values() if item["owner"] == owner)
        if active >= MAX_ACTIVE_SESSIONS_PER_OWNER:
            raise HTTPException(429, "Too many active sessions. Stop an existing transfer.")


def ensure_storage_capacity():
    # Soft cap; concurrent uploads can exceed this temporarily.
    with lock:
        paths = {str(item["path"]) for item in sessions.values() if item["mode"] == "download"}
        paths.update(str(item["path"]) for item in pending.values())
    total = sum(Path(path).stat().st_size for path in paths if Path(path).is_file())
    if total >= MAX_TOTAL_STORED_BYTES:
        raise HTTPException(503, "Server temporarily at capacity")


def owner_id(request: Request):
    cleanup()
    value = request.cookies.get("ld_owner", "")
    with lock:
        if not value or value not in owners:
            raise HTTPException(401, "Open LINKDROP home page again")
        owners[value] = time.time() + TTL * 2
    return value


def check_origin(request: Request):
    # All mutations originate from the LINKDROP page, not another website.
    origin = request.headers.get("origin")
    if origin:
        expected = PUBLIC_BASE_URL or str(request.base_url).rstrip("/")
        if origin.rstrip("/") != expected:
            raise HTTPException(403, "Origin not allowed")
    elif request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Cross-site request blocked")


def public_url(request: Request, path: str):
    return (PUBLIC_BASE_URL or str(request.base_url).rstrip("/")) + path


def qr_image(url):
    image = qrcode.make(url)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()


async def save_upload(file):
    name = Path((file.filename or "file").replace("\\", "/")).name
    if name in ("", ".", "..") or "\x00" in name:
        raise HTTPException(400, "Invalid filename")
    if Path(name).suffix.lower() in BLOCKED_EXTENSIONS:
        raise HTTPException(400, "File type not allowed")
    path = TEMP / secrets.token_hex(20)
    size = 0
    try:
        with path.open("xb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_SIZE:
                    raise HTTPException(413, "Maximum size: 100 MB")
                output.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    return name, path, size


def get_session(token, mode):
    cleanup()
    with lock:
        item = sessions.get(token)
        if not item or item["mode"] != mode:
            raise HTTPException(404, "Link expired")
        return item.copy()


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    cleanup()
    value = request.cookies.get("ld_owner")
    with lock:
        if not value or value not in owners:
            value = secrets.token_urlsafe(32)
        owners[value] = time.time() + TTL * 2
    response = HTMLResponse(DESKTOP, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    secure = (PUBLIC_BASE_URL.startswith("https://") or request.url.scheme == "https")
    response.set_cookie("ld_owner", value, httponly=True, secure=secure, samesite="strict", max_age=TTL * 2, path="/")
    return response


@app.post("/api/share")
async def share(request: Request, file: UploadFile = File(...)):
    check_origin(request)
    owner = owner_id(request)
    ensure_session_capacity(owner)
    ensure_storage_capacity()
    if not upload_slots.acquire(blocking=False):
        raise HTTPException(429, "Too many uploads. Try again shortly")
    try:
        name, path, size = await save_upload(file)
    finally:
        upload_slots.release()
    token = secrets.token_urlsafe(32)
    with lock:
        sessions[token] = {"mode": "download", "owner": owner, "path": str(path), "name": name, "expires": time.time() + TTL}
    url = public_url(request, "/download/" + token)
    return {"token": token, "url": url, "qr": qr_image(url)}


@app.get("/download/{token}")
def download(token: str):
    item = get_session(token, "download")
    path = Path(item["path"])
    if not path.is_file():
        raise HTTPException(404, "File unavailable")

    def chunks():
        with path.open("rb") as source:
            while chunk := source.read(1024 * 1024):
                yield chunk

    return StreamingResponse(chunks(), media_type="application/octet-stream", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(item["name"], safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
    })


@app.post("/api/receive")
def receive(request: Request):
    check_origin(request)
    owner = owner_id(request)
    ensure_session_capacity(owner)
    token = secrets.token_urlsafe(32)
    with lock:
        sessions[token] = {"mode": "upload", "owner": owner, "expires": time.time() + TTL}
    url = public_url(request, "/send/" + token)
    return {"token": token, "url": url, "qr": qr_image(url)}


@app.get("/send/{token}", response_class=HTMLResponse)
def send_page(token: str):
    get_session(token, "upload")
    return HTMLResponse(PHONE.replace("__TOKEN__", token), headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@app.post("/api/send/{token}")
async def upload_from_phone(token: str, request: Request, file: UploadFile = File(...)):
    check_origin(request)
    get_session(token, "upload")
    with lock:
        if sum(1 for item in pending.values() if item["token"] == token and item["status"] in ("waiting", "ready", "downloading")) >= MAX_PENDING_PER_SESSION:
            raise HTTPException(429, "Too many incoming files")
    ensure_storage_capacity()
    if not upload_slots.acquire(blocking=False):
        raise HTTPException(429, "Too many uploads. Try again shortly")
    try:
        name, path, size = await save_upload(file)
    finally:
        upload_slots.release()
    key = secrets.token_urlsafe(24)
    with lock:
        if token not in sessions or sessions[token]["expires"] <= time.time():
            path.unlink(missing_ok=True)
            raise HTTPException(404, "Link expired")
        pending[key] = {"token": token, "name": name, "path": str(path), "size": size,
                        "created": time.time(), "status": "waiting"}
    return {"id": key}


@app.get("/api/pending")
def list_pending(request: Request, token: str = ""):
    owner = owner_id(request)
    cleanup()
    with lock:
        return [{"id": key, "name": item["name"], "size": item["size"]}
                for key, item in pending.items()
                if item["status"] == "waiting" and item["token"] == token
                and token in sessions and sessions[token]["owner"] == owner]


@app.post("/api/approve/{key}")
def approve(key: str, request: Request, accept: bool = True):
    check_origin(request)
    owner = owner_id(request)
    cleanup()
    with lock:
        item = pending.get(key)
        if not item or item["status"] != "waiting":
            raise HTTPException(404, "Request expired")
        session = sessions.get(item["token"])
        if not session or session["owner"] != owner:
            raise HTTPException(403, "Not your transfer")
        if not accept:
            Path(item["path"]).unlink(missing_ok=True)
            item["status"] = "rejected"
            return {"status": "rejected"}
        item["status"] = "ready"
        item["download_token"] = secrets.token_urlsafe(32)
        return {"status": "ready", "download_url": "/api/received/" + item["download_token"]}


@app.get("/api/received/{download_token}")
def received_download(download_token: str, request: Request):
    owner = owner_id(request)
    cleanup()
    with lock:
        key = next((key for key, item in pending.items() if item.get("download_token") == download_token), None)
        item = pending.get(key) if key else None
        if not item or item["status"] != "ready":
            raise HTTPException(404, "Download expired")
        session = sessions.get(item["token"])
        if not session or session["owner"] != owner:
            raise HTTPException(403, "Not your transfer")
        path, name = Path(item["path"]), item["name"]
        if not path.is_file():
            raise HTTPException(404, "File unavailable")
        item["status"] = "downloading"

    def chunks():
        completed = False
        try:
            with path.open("rb") as source:
                while chunk := source.read(1024 * 1024):
                    yield chunk
            completed = True
        finally:
            with lock:
                current = pending.get(key)
                if current and current["status"] == "downloading":
                    current["status"] = "approved" if completed else "waiting"
                    current.pop("download_token", None)
                    if completed:
                        path.unlink(missing_ok=True)

    return StreamingResponse(chunks(), media_type="application/octet-stream", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(name, safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
    })


@app.get("/api/status/{key}")
def status(key: str):
    cleanup()
    with lock:
        item = pending.get(key)
        if not item:
            raise HTTPException(404, "Request expired")
        return {"status": item["status"]}


@app.post("/api/stop")
def stop(request: Request, token: str):
    check_origin(request)
    owner = owner_id(request)
    with lock:
        item = sessions.get(token)
        if not item or item["owner"] != owner:
            raise HTTPException(403, "Not your transfer")
        sessions.pop(token)
        if item["mode"] == "download":
            Path(item["path"]).unlink(missing_ok=True)
        for key, entry in list(pending.items()):
            if entry["token"] == token:
                Path(entry["path"]).unlink(missing_ok=True)
                pending.pop(key, None)
    return {"ok": True}


DESKTOP = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LINKDROP</title>
<style>
:root {
    color-scheme: dark;
    --bg: #101419;
    --card: #1b252c;
    --line: #34434a;
    --mint: #b9efd0;
    --muted: #9eacb6;
}
* { box-sizing: border-box; }
body {
    margin: 0;
    background: var(--bg);
    color: #f4f7f6;
    font: 15px "Segoe UI", Arial, sans-serif;
}
.wrap {
    max-width: 920px;
    margin: auto;
    padding: 46px 28px 65px;
}
.brand {
    display: flex;
    align-items: center;
    gap: 16px;
    margin-bottom: 36px;
}
.logo {
    background: var(--mint);
    color: #10231d;
    border-radius: 17px;
    width: 52px;
    height: 52px;
    display: grid;
    place-items: center;
    font-size: 28px;
    font-weight: 700;
}
.brand strong {
    font-size: 31px;
    letter-spacing: -1px;
}
.tabs {
    display: flex;
    background: #202b31;
    border-radius: 13px;
    padding: 6px;
    gap: 6px;
    margin-bottom: 20px;
}
button {
    border: 0;
    border-radius: 13px;
    padding: 16px 24px;
    background: var(--mint);
    color: #11251c;
    font: inherit;
    font-weight: 750;
    cursor: pointer;
}
button:disabled {
    opacity: .55;
    cursor: wait;
}
.tabs button {
    flex: 1;
    background: transparent;
    color: #a6b4b8;
}
.tabs button.active {
    background: #355044;
    color: #f1fff7;
}
.card {
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 25px;
    padding: 36px;
    margin-bottom: 18px;
}
h2 {
    margin: 0 0 24px;
    font-size: 24px;
}
h3 {
    margin: 30px 0 12px;
    font-size: 17px;
}
.filepick {
    border: 1px dashed #52615e;
    background: #202f2d;
    border-radius: 17px;
    padding: 25px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 16px;
}
.filename {
    color: #c2d0cc;
    overflow-wrap: anywhere;
    flex: 1;
}
.actions {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin: 25px 0 15px;
}
.secondary {
    background: #354149;
    color: white;
}
.danger {
    background: #543b3b;
    color: #ffe3e3;
}
.result {
    display: none;
    margin-top: 22px;
}
.result img {
    display: block;
    width: 220px;
    height: 220px;
    background: white;
    border-radius: 16px;
    padding: 12px;
    margin-bottom: 16px;
}
a {
    color: var(--mint);
    overflow-wrap: anywhere;
}
.muted {
    color: var(--muted);
    font-size: 13px;
}
.status {
    color: #f3c999;
    margin: 12px 0;
    min-height: 20px;
    overflow-wrap: anywhere;
}
.pending {
    padding: 14px 0;
    border-bottom: 1px solid var(--line);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
}
.pending button { padding: 10px 16px; }
.hidden { display: none; }
footer {
    color: #829199;
    font-size: 12px;
    margin-top: 20px;
}
@media(max-width:600px) {
    .wrap { padding: 25px 16px; }
    .card { padding: 24px; }
}
</style>
</head>
<body>
<main class="wrap">

<div class="brand">
    <div class="logo">↗</div>
    <strong>LINKDROP</strong>
</div>

<div class="tabs">
    <button id="sendTab" class="active" onclick="tab('send')">
        Send
    </button>
    <button id="receiveTab" onclick="tab('receive')">
        Receive
    </button>
</div>

<section id="sendPanel" class="card">
    <h2>Send a file</h2>

    <div class="filepick">
        <input id="filePicker" type="file" hidden
               onchange="chooseFile()">
        <button onclick="$('filePicker').click()">
            Choose File ↗
        </button>
        <span id="fileName" class="filename">
            No file selected
        </span>
    </div>

    <div class="actions">
        <button id="shareButton" onclick="share()">
            Generate QR
        </button>
        <button class="secondary" onclick="stop('send')">
            Stop sharing
        </button>
    </div>

    <div id="sendStatus" class="status"></div>

    <div id="sendResult" class="result">
        <img id="sendQR" alt="Download QR">
        <div class="muted">Scan to download</div>
        <p><a id="sendLink" target="_blank"
              rel="noopener"></a></p>
        <div class="muted">Expires in 10 min</div>
    </div>
</section>

<section id="receivePanel" class="card hidden">
    <h2>Receive a file</h2>

    <div class="actions">
        <button onclick="receive()">Generate QR</button>
        <button class="secondary" onclick="stop('receive')">
            Stop receiving
        </button>
    </div>

    <div id="receiveStatus" class="status"></div>

    <div id="receiveResult" class="result">
        <img id="receiveQR" alt="Upload QR">
        <div class="muted">Scan to send</div>
        <p><a id="receiveLink" target="_blank"
              rel="noopener"></a></p>
        <div class="muted">Expires in 10 min</div>
    </div>

    <h3>Incoming files</h3>
    <div id="pending" class="muted">No files yet</div>
</section>

<footer>
    Temporary file transfer · Avoid sensitive files
</footer>

</main>

<script>
const $ = id => document.getElementById(id);
function checkNetworkNotice() {
    if (sessionStorage.getItem('linkdropNoticeSeen')) {
        return true;
    }

    const accepted = confirm(
        'Use LINKDROP only over an HTTPS connection when online.\n' +
        'Anyone with a transfer link can access that transfer.\n\n' +
        'Continue?'
    );

    if (accepted) {
        sessionStorage.setItem('linkdropNoticeSeen', 'yes');
    }

    return accepted;
}
const tokens = {send:null, receive:null};

function tab(which) {
    for (const k of ['send','receive']) {
        $(k+'Panel').classList.toggle('hidden', k!==which);
        $(k+'Tab').classList.toggle('active', k===which);
    }
}

async function post(url, body) {
    const response = await fetch(url, {
        method:'POST',
        body
    });
    const data = await response.json().catch(()=>({}));
    if (!response.ok)
        throw Error(data.detail || 'Request failed');
    return data;
}

function chooseFile() {
    const file = $('filePicker').files[0];
    $('fileName').textContent =
        file ? file.name : 'No file selected';
}

function showResult(kind, data) {
    tokens[kind] = data.token;
    $(kind+'QR').src = data.qr;
    $(kind+'Link').textContent = data.url;
    $(kind+'Link').href = data.url;
    $(kind+'Result').style.display = 'block';
    $(kind+'Status').textContent = 'QR ready';
}

async function share() {
if (!checkNetworkNotice()) return;
    const file = $('filePicker').files[0];
    if (!file) {
        $('sendStatus').textContent = 'Choose a file first';
        return;
    }
    if (file.size > 100*1024*1024) {
        $('sendStatus').textContent = 'Maximum size: 100 MB';
        return;
    }

    $('shareButton').disabled = true;
    $('sendStatus').textContent = 'Preparing…';

    try {
        if (tokens.send) await stop('send');

        const body = new FormData();
        body.append('file', file);

        showResult('send', await post('/api/share',body));
    } catch(e) {
        $('sendStatus').textContent = e.message;
    } finally {
        $('shareButton').disabled = false;
    }
}

async function receive() {
if (!checkNetworkNotice()) return;
    try {
        if (tokens.receive) await stop('receive');
        $('receiveStatus').textContent = 'Preparing…';
        showResult('receive', await post('/api/receive'));
    } catch(e) {
        $('receiveStatus').textContent = e.message;
    }
}

async function stop(kind) {
    if (tokens[kind]) {
        try {
            await post('/api/stop?token='+
                encodeURIComponent(tokens[kind]));
        } catch(e) {}
    }
    tokens[kind] = null;
    $(kind+'Result').style.display = 'none';
    $(kind+'Status').textContent = 'Stopped';
}

async function decide(id, accept, button) {
    button.disabled = true;
    $('receiveStatus').textContent =
        accept ? 'Preparing download…' : 'Rejecting…';

    try {
        const data = await post(
            '/api/approve/'+encodeURIComponent(id)+
            '?accept='+accept
        );

        if (data.status === 'ready') {
            const save = confirm('Save this file to your device?\n\nChoose OK to download or Cancel to skip.');
            if (save) {
                $('receiveStatus').textContent = 'Download started';
                window.location.href = data.download_url;
            } else {
                $('receiveStatus').textContent = 'Download cancelled';
            }
        }
        else if (data.status === 'cancelled')
            $('receiveStatus').textContent =
                'Save cancelled';
        else
            $('receiveStatus').textContent = 'Rejected';

        poll();
    } catch(e) {
        $('receiveStatus').textContent = e.message;
        button.disabled = false;
    }
}

async function poll() {
    try {
        if (!tokens.receive) return;
        const r = await fetch('/api/pending?token='+encodeURIComponent(tokens.receive));
        if (!r.ok) return;
        const items = await r.json();
        const root = $('pending');

        root.replaceChildren();

        if (!items.length) {
            root.textContent = 'No files yet';
            return;
        }

        for (const item of items) {
            const row = document.createElement('div');
            row.className = 'pending';

            const name = document.createElement('span');
            name.textContent = item.name + ' · ' +
                (item.size/1024/1024).toFixed(2)+' MB';

            const buttons = document.createElement('div');

            for (const [label,accept] of [
                ['Approve',true],['Reject',false]
            ]) {
                const b = document.createElement('button');
                b.textContent = label;
                if (!accept) b.className = 'danger';
                b.onclick = () => decide(item.id,accept,b);
                buttons.append(b);
            }

            row.append(name,buttons);
            root.append(row);
        }
    } catch(e) {}
}

poll();
setInterval(poll,2000);
</script>

<footer style="text-align:center; padding:24px 12px; font-size:12px; color:#8A9C96;">
  <div>LINKDROP © 2026</div>
  <div style="margin-top:5px;">Engineered by Ghala Alharbi</div>
</footer>

</body>
</html>
"""

PHONE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LINKDROP</title>
<style>
body {
    margin:0;
    background:#101419;
    color:#f4f7f6;
    font:16px -apple-system,"Segoe UI",sans-serif;
    padding:24px;
}
main {
    max-width:460px;
    margin:45px auto;
    background:#1b252c;
    border:1px solid #34434a;
    border-radius:22px;
    padding:28px;
}
h1 { font-size:29px; }
input { max-width:100%; margin:22px 0; }
button {
    border:0;
    border-radius:12px;
    padding:15px 24px;
    background:#b9efd0;
    color:#14271d;
    font-size:16px;
    font-weight:700;
}
#status {
    margin-top:20px;
    color:#b9efd0;
    overflow-wrap:anywhere;
}
</style>
</head>
<body>
<main>
<h1>↗ LINKDROP</h1>
<h2>Send a file</h2>
<input type="file" id="file">
<br>
<button onclick="send()">Send</button>
<div id="status"></div>
</main>

<script>
const token = "__TOKEN__";

async function send() {
    const file = document.getElementById('file').files[0];
    const status = document.getElementById('status');

    if (!file) {
        status.textContent = 'Choose a file first';
        return;
    }
    if (file.size > 100*1024*1024) {
        status.textContent = 'Maximum size: 100 MB';
        return;
    }

    status.textContent = 'Sending…';
    const body = new FormData();
    body.append('file',file);

    try {
        const r = await fetch('/api/send/'+token,{
            method:'POST',
            body
        });
        const data = await r.json();

        if (!r.ok)
            throw Error(data.detail || 'Upload failed');

        status.textContent = 'Waiting for approval…';

        const timer = setInterval(async()=>{
            try {
                const res = await fetch(
                    '/api/status/'+data.id
                );

                if (!res.ok) {
                    clearInterval(timer);
                    status.textContent = 'Expired';
                    return;
                }

                const result = await res.json();

                if (result.status === 'approved' ||
                    result.status === 'rejected') {
                    clearInterval(timer);
                    status.textContent =
                        result.status === 'approved'
                        ? '✓ Sent successfully'
                        : 'File rejected';
                }
            } catch(e) {
                clearInterval(timer);
                status.textContent = 'Connection lost';
            }
        },2000);

    } catch(e) {
        status.textContent = e.message;
    }
}
</script>

<footer style="text-align:center; padding:24px 12px; font-size:12px; color:#8A9C96;">
  <div>LINKDROP © 2026</div>
  <div style="margin-top:5px;">Engineered by Ghala Alharbi</div>
</footer>

</body>
</html>
"""
