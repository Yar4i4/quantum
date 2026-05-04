# /root/web/main.py
# -*- coding: utf-8 -*-
import os, json, sqlite3, asyncio, random, httpx, shutil, uuid
from datetime import datetime, timedelta
from fastapi import FastAPI, Request, Response, UploadFile, File, Form, Query
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from typing import List, Optional
from dotenv import load_dotenv

# Движок
from engine import IntelEngine

load_dotenv('/root/web/.env')
app = FastAPI()

# Настройка путей
static_path = "/root/web/static"
upload_path = "/root/web/uploads"
if not os.path.exists(static_path): os.makedirs(static_path)
if not os.path.exists(upload_path): os.makedirs(upload_path)

app.mount("/static", StaticFiles(directory=static_path), name="static")
templates = Jinja2Templates(directory="/root/web/templates")

engine = IntelEngine()
is_trade_active = False
# Буфер для живых логов в центральном окне
live_trade_log = ">>> СИСТЕМА ГОТОВА. ОЖИДАНИЕ АВТОРИЗАЦИИ..."
ADMIN_EMAIL = "ya.garantovsk@gmail.com"

# --- СЛОВАРЬ (ОБЯЗАТЕЛЬНО ДЛЯ base.html) ---
STRINGS = {
    "ru": {
        "title": "Quantum Intel", "home": "Главная", "projects": "Проекты", "ideas": "Идеи", "contacts": "Контакты", "mask": "Маска",
        "p_crypto": "Крипто-аналитик", "p_cloud": "Хранилище", "p_resource": "Ресурс", "p_chat": "ИИ Чат",
        "p_index": "Индекс+", "p_trainer": "Тренажер Stamina", "p_trailers": "Трейлер Портал",
        "lang_btn": "English", "footer": "© 2026 Ярослав Тимощук.", "theme_btn": "🌙"
    },
    "en": {
        "title": "Quantum Intel", "home": "Home", "projects": "Projects", "ideas": "Ideas", "contacts": "Contacts", "mask": "Mask",
        "p_crypto": "Crypto Analyst", "p_cloud": "Storage", "p_resource": "Resource", "p_chat": "AI Chat",
        "p_index": "Index+", "p_trainer": "Keyboard Trainer", "p_trailers": "Trailer Portal",
        "lang_btn": "Русский", "footer": "© 2026 Yaroslav Timoshchuk.", "theme_btn": "☀"
    }
}
}

# --- МОДЕЛЬ ДЛЯ СОХРАНЕНИЯ ШАБЛОНА ---
class FullTemplateRequest(BaseModel):
    name: str; active_coin: str; depth_mn: int; depth_w1: int; depth_d1: int; depth_h4: int
    timers: list; timers_active: list; api1: bool; api2: bool; api3: bool; prompt_text: str
    scalp_prompt: str = ""; min_bet: float = 0.1; max_bet: float = 2.0; min_interval: int = 2
    max_interval: int = 5; trade_strategy: str = "gold"; leverage: int = 3; scan_limit: int = 150
    scan_history_depth: int = 120; verify_pause: int = 15; min_conf: int = 7; max_slippage: float = 0.05

# --- ЛОГИКА ДОСТУПА (ОБНОВЛЕННАЯ: ДВА АДМИНА) ---
def get_user_context(request: Request):

    return {"level": 2, "email": "ya.garantovsk@gmail.com", "name": "DEV_MODE"} # ЗАГЛУШКА: ВСЕ АДМИНЫ
    
    email = request.cookies.get("user_email")
    if not email: return {"level": 0, "email": None, "name": "Guest"}
    
    # Список почт, которым разрешен полный доступ (Админы)
    admins = [ADMIN_EMAIL, "ya.timoshchuk@gmail.com"]
    
    if email in admins: 
        return {"level": 2, "email": email, "name": "Admin"}
    
    return {"level": 1, "email": email, "name": email.split('@')[0]}

# --- GOOGLE AUTH ---
@app.get("/login")
async def login_google():
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    redirect_uri = "http://80.92.206.45/auth/callback"
    scope = "https://www.googleapis.com/auth/userinfo.email openid"
    url = f"https://accounts.google.com/o/oauth2/v2/auth?response_type=code&client_id={client_id}&redirect_uri={redirect_uri}&scope={scope}"
    return RedirectResponse(url)

@app.get("/auth/callback")
async def auth_callback(code: str):
    token_url = "https://oauth2.googleapis.com/token"
    data = {
        "code": code,
        "client_id": os.getenv("GOOGLE_CLIENT_ID"),
        "client_secret": os.getenv("GOOGLE_CLIENT_SECRET"),
        "redirect_uri": "http://80.92.206.45/auth/callback",
        "grant_type": "authorization_code"
    }
    async with httpx.AsyncClient() as client:
        r = await client.post(token_url, data=data)
        tokens = r.json()
        u_info = await client.get("https://www.googleapis.com/oauth2/v3/userinfo", headers={"Authorization": f"Bearer {tokens['access_token']}"})
        email = u_info.json().get("email")
    resp = RedirectResponse(url="/")
    resp.set_cookie(key="user_email", value=email, max_age=2592000); return resp

@app.get("/logout")
async def logout():
    resp = RedirectResponse(url="/"); resp.delete_cookie("user_email"); return resp

# --- ФОНОВЫЕ ПЛАНИРОВЩИКИ ---

def update_log_callback(msg: str):
    """Функция-мост для трансляции логов из engine.py в браузер"""
    global live_trade_log
    live_trade_log = msg

async def trade_scheduler():
    """Фоновый поток для автоматической торговли: первый цикл сразу, далее паузы"""
    global is_trade_active, live_trade_log
    is_first_run = True 
    while True:
        if is_trade_active:
            try:
                cfg = engine.config['templates'][engine.config['current_idx']]
                if not is_first_run:
                    wait_time = random.randint(cfg.get('min_interval', 0) * 60, cfg.get('max_interval', 1) * 60)
                    for i in range(wait_time, 0, -1):
                        if not is_trade_active: break
                        live_trade_log = f"[{datetime.now().strftime('%H:%M:%S')}] ⌛ ПАУЗА МЕЖДУ ЦИКЛАМИ: {i // 60}м {i % 60}с..."
                        await asyncio.sleep(1)
                if is_trade_active:
                    is_first_run = False 
                    await asyncio.to_thread(engine.execute_auto_scalp, update_log_callback)
                    await asyncio.sleep(10)
            except Exception as e:
                import traceback
                err = traceback.format_exc()
                live_trade_log = f"❌ КРИТИЧЕСКАЯ ОШИБКА ЦИКЛА:\n{e}\n\n{err}"
                await asyncio.sleep(10)
        else:
            is_first_run = True; await asyncio.sleep(2)

@app.on_event("startup")
async def startup_event():
    # 1. Планировщик Аналитика
    async def scheduler():
        last_min = -1
        while True:
            try:
                now = datetime.utcnow() + timedelta(hours=3)
                if now.minute != last_min:
                    cfg = engine.config; t = cfg['templates'][cfg['current_idx']]
                    curr_t = now.strftime("%H:%M")
                    for i, t_val in enumerate(t['timers']):
                        if t['timers_active'][i] and t_val == curr_t: engine.run_analysis()
                    last_min = now.minute
                await asyncio.sleep(30)
            except: await asyncio.sleep(60)
    asyncio.create_task(scheduler())
    # 2. Планировщик Микроторга
    asyncio.create_task(trade_scheduler())
    # 3. Планировщик очистки Облака (РАЗ В ЧАС)
    async def cloud_cleanup_task():
        while True:
            await asyncio.to_thread(engine.cleanup_expired_files)
            await asyncio.sleep(3600)
    asyncio.create_task(cloud_cleanup_task())

# --- СТРАНИЦЫ ---

@app.get("/", response_class=HTMLResponse)
async def page_home(request: Request):
    l, t = request.cookies.get("lang", "ru")[:2], request.cookies.get("theme", "dark")
    return templates.TemplateResponse("index.html", {"request": request, "lang": l, "theme": t, "s": STRINGS.get(l, STRINGS["ru"]), "user": get_user_context(request)})

@app.get("/projects/crypto-analyst", response_class=HTMLResponse)
async def page_crypto(request: Request):
    l, t = request.cookies.get("lang", "ru")[:2], request.cookies.get("theme", "dark")
    user = get_user_context(request)
    conn = sqlite3.connect(engine.db_path); conn.row_factory = sqlite3.Row
    try: history = conn.execute("SELECT * FROM reports ORDER BY id DESC LIMIT 20").fetchall()
    except: history =[]
    conn.close()
    balance = engine.get_bybit_balance() if user['level'] == 2 else None
    return templates.TemplateResponse("crypto_analyst.html", {
        "request": request, "lang": l, "theme": t, "user": user, "s": STRINGS.get(l, STRINGS["ru"]),
        "history": history, "config": engine.config, "balance": balance, "is_trade_active": is_trade_active,
        "symbols":["BTCUSDT", "ETHUSDT", "PAXGUSDT", "XAUTUSDT", "SOLUSDT", "TONUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "DOTUSDT", "LINKUSDT"]
    })

@app.get("/projects/ai-chat", response_class=HTMLResponse)
async def page_ai_chat(request: Request):
    l, t = request.cookies.get("lang", "ru")[:2], request.cookies.get("theme", "dark")
    return templates.TemplateResponse("ai_chat.html", {
        "request": request, "lang": l, "theme": t, "user": get_user_context(request), "s": STRINGS.get(l, STRINGS["ru"]),
        "config": engine.config
    })

@app.get("/ideas", response_class=HTMLResponse)
async def page_ideas(request: Request):
    l, t = request.cookies.get("lang", "ru")[:2], request.cookies.get("theme", "dark")
    return templates.TemplateResponse("ideas.html", {"request": request, "lang": l, "theme": t, "s": STRINGS.get(l, STRINGS["ru"]), "user": get_user_context(request)})

@app.get("/contacts", response_class=HTMLResponse)
async def page_contacts(request: Request):
    l, t = request.cookies.get("lang", "ru")[:2], request.cookies.get("theme", "dark")
    return templates.TemplateResponse("contacts.html", {"request": request, "lang": l, "theme": t, "s": STRINGS.get(l, STRINGS["ru"]), "user": get_user_context(request)})

# --- МАСКА (ANONYMIZER) ---

@app.get("/mask", response_class=HTMLResponse)
async def anonymizer_page(request: Request):
    l, t = request.cookies.get("lang", "ru")[:2], request.cookies.get("theme", "dark")
    return templates.TemplateResponse("anonymizer.html", {"request": request, "lang": l, "theme": t, "s": STRINGS.get(l, STRINGS["ru"]), "user": get_user_context(request)})

@app.get("/p")
async def proxy_handler(url: str):
    if not url.startswith("http"): url = "https://" + url
    if "youtube.com" in url or "youtu.be" in url:
        yt_id = url.split("v=")[1].split("&")[0] if "v=" in url else url.split("be/")[1].split("?")[0]
        return RedirectResponse(url=f"https://inv.tux.rs/embed/{yt_id}")
    async with httpx.AsyncClient(follow_redirects=True, verify=False) as client:
        try:
            resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
            if "text/html" not in resp.headers.get("Content-Type", ""):
                return Response(content=resp.content, media_type=resp.headers.get("Content-Type"))
            return HTMLResponse(content=resp.text.replace('src="/', f'src="{url.rstrip("/")}/').replace('href="/', f'href="{url.rstrip("/")}/'))
        except Exception as e: return HTMLResponse(f"Error: {e}")

# --- ХРАНИЛИЩЕ (ПОДДЕРЖКА ПАПОК И ИНДЕКС+) ---

@app.get("/projects/cloud", response_class=HTMLResponse)
async def page_cloud(request: Request, path: str = Query("/temp")):
    l, t = request.cookies.get("lang", "ru")[:2], request.cookies.get("theme", "dark")
    user = get_user_context(request)
    conn = sqlite3.connect(engine.db_path)
    conn.row_factory = sqlite3.Row
    # Фильтруем файлы по текущей папке
    files = conn.execute("SELECT * FROM cloud_storage WHERE folder = ? ORDER BY id DESC", (path,)).fetchall()
    conn.close()
    disk = engine.get_disk_usage()
    # Проверка квоты 70% для уровня 1
    show_warning = (user['level'] == 1 and disk['pct'] > 70)
    return templates.TemplateResponse("cloud.html", {
        "request": request, 
        "lang": l, 
        "theme": t, 
        "user": user, 
        "s": STRINGS.get(l, STRINGS["ru"]),
        "files": files, 
        "disk": disk, 
        "config": engine.config, 
        "current_path": path,
        "quota_warning": show_warning
    })

@app.post("/api/cloud/reserve")
async def reserve_cloud(data: dict, request: Request):
    if get_user_context(request)['level'] == 0: return {"error": "Deny"}
    shared_key = str(uuid.uuid4())[:8]
    return {"shared_key": shared_key, "url": f"http://80.92.206.45/f/{shared_key}"}

@app.post("/api/cloud/upload")
async def upload_cloud(request: Request, shared_key: str = Form(...), folder: str = Form("/temp"), files: List[UploadFile] = File(...)):
    user = get_user_context(request)
    if user['level'] == 0: return {"error": "Deny"}
    
    # Системные папки - 100 лет хранения, временные - по конфигу
    if folder.startswith("/system"):
        expiry_dt = datetime.now() + timedelta(days=36500)
    else:
        expiry_dt = datetime.now() + timedelta(hours=engine.config.get('cloud_expire_hours', 168))
        
    session_dir = os.path.join(upload_path, shared_key)
    os.makedirs(session_dir, exist_ok=True)
    
    file_names =[]
    total_size = 0
    for file in files:
        if not file.filename: continue
        content = await file.read()
        
        # Лимит 1МБ для Level 1
        if user['level'] == 1 and len(content) > 1024*1024:
            return {"error": "Лимит загрузки 1МБ"}
            
        safe_name = f"{uuid.uuid4().hex}{os.path.splitext(file.filename)[1]}"
        f_path = os.path.join(session_dir, safe_name)
        
        with open(f_path, "wb") as buffer:
            buffer.write(content)
            
        file_names.append(file.filename)
        total_size += len(content)
    
    conn = sqlite3.connect(engine.db_path)
    conn.execute("INSERT INTO cloud_storage (shared_key, name, expiry, path, size, folder) VALUES (?, ?, ?, ?, ?, ?)",
                (shared_key, ", ".join(file_names), expiry_dt.isoformat(), session_dir, f"{round(total_size/(1024*1024),2)} MB", folder))
    conn.commit()
    conn.close()
    
    # Авто-запуск индексации для Индекс+
    if folder.startswith("/system"):
        asyncio.create_task(asyncio.to_thread(engine.index_file, shared_key))
        
    return {"status": "ok"}

@app.get("/api/cloud/index-status/{shared_key}")
async def get_index_status(shared_key: str, request: Request):
    if get_user_context(request)['level'] == 0: return {"error": "Deny"}
    return engine.get_index_progress(shared_key)

@app.post("/api/cloud/move")
async def move_cloud_entities(data: dict, request: Request):
    if get_user_context(request)['level'] < 2: return {"status": "error"}
    keys = data.get('keys',[])
    target = data.get('target', '/temp')
    if keys:
        await asyncio.to_thread(engine.move_cloud_entities, keys, target)
    return {"status": "ok"}

@app.post("/api/cloud/delete")
async def delete_cloud_entities(data: dict, request: Request):
    if get_user_context(request)['level'] < 2: return {"status": "error"}
    keys = data.get('keys',[])
    if keys:
        await asyncio.to_thread(engine.delete_cloud_entities, keys)
    return {"status": "ok"}

@app.get("/api/cloud/disk")
async def api_get_disk(request: Request):
    if get_user_context(request)['level'] == 0: return {"error": "Deny"}
    return engine.get_disk_usage()

@app.post("/api/cloud/config")
async def save_cloud_config(data: dict, request: Request):
    if get_user_context(request)['level'] < 2: return {"status": "error"}
    engine.config['cloud_expire_hours'] = int(data.get('hours', 168))
    engine.save_config()
    return {"status": "ok"}

@app.get("/f/{shared_key}")
async def public_download(shared_key: str):
    conn = sqlite3.connect(engine.db_path)
    conn.row_factory = sqlite3.Row
    res = conn.execute("SELECT * FROM cloud_storage WHERE shared_key = ?", (shared_key,)).fetchone()
    conn.close()
    if not res or not os.path.exists(res['path']):
        return HTMLResponse("Файл не найден.", status_code=404)
    files = os.listdir(res['path'])
    if len(files) == 1:
        return FileResponse(os.path.join(res['path'], files[0]), filename=files[0])
    links = "".join([f'<li><a href="/f/{shared_key}/{f}" style="color:#60a5fa;text-decoration:none;">{f}</a></li>' for f in files])
    return HTMLResponse(f"""<body style="background:#000;color:#ccc;font-family:sans-serif;padding:50px;"><h2>Bundle: {res['name']}</h2><ul>{links}</ul></body>""")

@app.get("/f/{shared_key}/{filename}")
async def download_specific_file(shared_key: str, filename: str):
    conn = sqlite3.connect(engine.db_path)
    conn.row_factory = sqlite3.Row
    res = conn.execute("SELECT path FROM cloud_storage WHERE shared_key = ?", (shared_key,)).fetchone()
    conn.close()
    if not res: return Response(status_code=404)
    full_path = os.path.join(res['path'], filename)
    if os.path.exists(full_path):
        return FileResponse(full_path, filename=filename)
    return Response(status_code=404)

# --- API ТОРГОВЛИ И ЛОГОВ ---

@app.post("/api/trade/toggle")
async def toggle_trade(request: Request):
    global is_trade_active, live_trade_log
    if get_user_context(request)['level'] < 2: return {"status": "error"}
    is_trade_active = not is_trade_active
    if is_trade_active: live_trade_log = ">>> ИНИЦИАЛИЗАЦИЯ БОТА..."
    return {"status": "ok", "active": is_trade_active}

@app.get("/api/trade/logs")
async def get_trade_logs(request: Request):
    if get_user_context(request)['level'] == 0: return {"logs": "Access Denied"}
    return {"logs": live_trade_log}

@app.post("/api/run-auto-scalp")
async def api_run_auto_scalp(request: Request):
    if get_user_context(request)['level'] < 2: return {"report": "Deny"}
    return {"report": engine.execute_auto_scalp(update_log_callback)}

@app.get("/api/get-balance")
async def api_get_balance(request: Request):
    if get_user_context(request)['level'] < 2: return {"status": "error"}
    return engine.get_bybit_balance()

@app.post("/api/run-analysis")
async def api_run_now(request: Request):
    if get_user_context(request)['level'] < 2: return {"report": "Access Denied"}
    return {"report": engine.run_analysis()}

# --- API ТЕМПЛЕЙТОВ ---

@app.get("/api/templates/switch/{idx}")
async def switch_template(idx: int, request: Request):
    if get_user_context(request)['level'] < 2: return {"status": "error"}
    if 0 <= idx < len(engine.config['templates']):
        engine.config['current_idx'] = idx
        engine.save_config()
        return {"status": "ok"}
    return {"status": "error"}

@app.post("/api/templates/add")
async def add_template(request: Request):
    if get_user_context(request)['level'] < 2: return {"status": "error"}
    new_t = engine.create_template_obj(f"Шаблон {len(engine.config['templates']) + 1}")
    engine.config['templates'].append(new_t)
    engine.config['current_idx'] = len(engine.config['templates']) - 1
    engine.save_config()
    return {"status": "ok"}

@app.get("/api/templates/delete/{idx}")
async def delete_template(idx: int, request: Request):
    if get_user_context(request)['level'] < 2 or idx == 0: return {"status": "error"}
    if len(engine.config['templates']) > 1:
        engine.config['templates'].pop(idx)
        engine.config['current_idx'] = 0
        engine.save_config()
        return {"status": "ok"}
    return {"status": "error"}

@app.post("/api/save-full-config")
async def save_full_config(data: FullTemplateRequest, request: Request):
    if get_user_context(request)['level'] < 2: return {"status": "error"}
    cfg = engine.config
    t = cfg['templates'][cfg['current_idx']]
    t.update(data.dict())
    engine.save_config(cfg)
    return {"status": "ok"}

# --- API ИИ ЧАТА ---

@app.get("/api/ai-chat/sessions")
async def api_get_chat_sessions(request: Request):
    if get_user_context(request)['level'] == 0: return {"error": "Deny"}
    return {"sessions": engine.get_chat_sessions()}

@app.get("/api/ai-chat/history/{session_id}")
async def api_get_chat_history(session_id: str, request: Request):
    if get_user_context(request)['level'] == 0: return {"error": "Deny"}
    return {"history": engine.get_chat_history(session_id)}

@app.get("/api/ai-chat/status/{session_id}")
async def api_get_chat_status(session_id: str, request: Request):
    if get_user_context(request)['level'] == 0: return {"status": "Offline"}
    return {"status": engine.get_chat_thinking_status(session_id)}

@app.post("/api/ai-chat/send")
async def api_send_chat_message(request: Request, session_id: str = Form(...), text: str = Form(""), model: str = Form("gemini-1.5-flash"), sys_prompt: str = Form(""), files: List[UploadFile] = File(None)):
    if get_user_context(request)['level'] == 0: return {"error": "Deny"}
    saved_files =[]
    if files:
        session_dir = os.path.join(upload_path, f"chat_{session_id}")
        os.makedirs(session_dir, exist_ok=True)
        for file in files:
            if file.filename:
                safe_name = f"{uuid.uuid4().hex}{os.path.splitext(file.filename)[1]}"
                f_path = os.path.join(session_dir, safe_name)
                content = await file.read()
                with open(f_path, "wb") as buffer:
                    buffer.write(content)
                saved_files.append(f_path)
    return await asyncio.to_thread(engine.process_ai_chat, session_id, text, model, sys_prompt, saved_files)

# --- ПРОЧИЕ API ---

@app.get("/api/search-models")
async def api_search_models(request: Request):
    if get_user_context(request)['level'] < 2: return {"status": "error"}
    return {"message": engine.discover_best_models()}

@app.get("/login-admin-777")
async def login_admin():
    response = RedirectResponse(url="/projects/crypto-analyst")
    response.set_cookie(key="user_email", value=ADMIN_EMAIL, max_age=2592000)
    return response

@app.get("/set-lang/{lang}")
async def set_lang(lang: str, request: Request):
    response = RedirectResponse(url=request.headers.get("referer", "/"))
    response.set_cookie(key="lang", value=lang[:2])
    return response

@app.get("/set-theme/{theme}")
async def set_theme(theme: str, request: Request):
    response = RedirectResponse(url=request.headers.get("referer", "/"))
    response.set_cookie(key="theme", value=theme)
    return response

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=80)