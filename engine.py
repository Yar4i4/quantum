# /root/web/engine.py
# -*- coding: utf-8 -*-
import os, time, json, sqlite3, requests, random, re, math, shutil
from datetime import datetime, timedelta
from google import genai
from pybit.unified_trading import HTTP
from dotenv import load_dotenv

# БИБЛИОТЕКИ ИНДЕКСАЦИИ (Теперь точно установлены)
import openpyxl
from pyxlsb import open_workbook as open_xlsb
from pypdf import PdfReader

load_dotenv('/root/web/.env')

def clean(val):
    if val and len(val) > 6: return val[3:-3]
    return ""

class IntelEngine:
    def __init__(self):
        self.db_path = '/root/web/web_portal.db'
        self.config_path = '/root/web/web_config.json'
        self.init_db()
        self.config = self.load_config()
        self.init_clients()
        # НОВОЕ: Хранилище статусов для чата
        self.thinking_states = {} 
        self.thinking_phrases =[
            "Синхронизация нейронных связей...",
            "Анализ квантовых вероятностей...",
            "Дедукция семантического поля...",
            "Сканирование индексных массивов...",
            "Формирование ответа ...",
            "Обработка мультимодальных векторов...",
            "Инициализация когнитивного ядра..."
        ]

    def init_db(self):
        conn = sqlite3.connect(self.db_path)
        # Таблица отчетов аналитика
        conn.execute("CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, date TEXT, content TEXT)")
        # ТАБЛИЦА ХРАНИЛИЩА
        conn.execute("""CREATE TABLE IF NOT EXISTS cloud_storage (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            shared_key TEXT, 
            name TEXT, 
            expiry TEXT, 
            path TEXT, 
            size TEXT,
            folder TEXT DEFAULT '/temp'
        )""")
        # Миграция: добавляем колонку если её нет в старой базе
        try: conn.execute("ALTER TABLE cloud_storage ADD COLUMN folder TEXT DEFAULT '/temp'")
        except: pass
        # ТАБЛИЦА ИИ ЧАТА
        conn.execute("""CREATE TABLE IF NOT EXISTS ai_chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            role TEXT,
            content TEXT,
            timestamp TEXT
        )""")
        # ИНДЕКС+ : Текстовые куски файлов
        conn.execute("""CREATE TABLE IF NOT EXISTS file_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shared_key TEXT,
            chunk_text TEXT
        )""")
        # ИНДЕКС+ : Статус прогресса
        conn.execute("""CREATE TABLE IF NOT EXISTS indexing_status (
            shared_key TEXT PRIMARY KEY,
            progress INTEGER DEFAULT 0,
            status TEXT DEFAULT 'pending'
        )""")
        conn.commit(); conn.close()

    def create_template_obj(self, name, is_master=False):
        """Создает структуру данных для одного шаблона"""
        prompt = """СТАТУС ТЕРМИНАЛА: [LIVE]. СИНХРОНИЗАЦИЯ ПОТОКА: [ОК].
ТЕКУЩАЯ ДАТА И ВРЕМЯ: {now_date}, {now_time} MSK.

Действуй как Главный Квантовый Стратег и Инсайдер (Tier-1 Elite). Твоя специализация — «чтение» рынка через движение теневых капиталов.

ВНИМАНИЕ! КРИТИЧЕСКОЕ ПРАВИЛО ВРЕМЕНИ И ДАННЫХ:
1. Сегодня ровно {now_date}, {now_time}.
2. Тебе СТРОГО ЗАПРЕЩЕНО использовать свою внутреннюю базу знаний для упоминания исторических пиков, дат или событий. Ты "слеп" ко всему, чего нет в тексте ниже.
3. Все прошлые максимумы и минимумы ты обязан вычислять ИСКЛЮЧИТЕЛЬНО из блока "ВХОДНЫЕ ДАННЫЕ" (там указаны даты в формате [mm-dd]). Не выдумывай того, чего нет в этих цифрах.
4. Последняя запись в каждом блоке данных — это состояние рынка ПРЯМО СЕЙЧАС. Твоя абсолютная точка отсчета: {price_marker}.

Цель анализа: {symbol}.

ВХОДНЫЕ ДАННЫЕ ДЛЯ ДЕДУКЦИИ:
[Глобальные циклы лет (MN)]: {mn}[Структура недель (W1)]: {w1}[Дневная волатильность и H4]: {d1} | {h4}[Инсайдерский фон и новости]: {news}

ТВОЯ МИССИЯ:
1. ЗАКУЛИСНЫЙ АНАЛИЗ: Выяви следы институциональных манипуляций. Что делают «Киты» прямо сейчас? Опирайся только на аномалии объемов из предоставленных данных.
2. ТЕНЕВЫЕ КАПИТАЛЫ (Shadow Capital): Проанализируй, куда текут деньги «умных игроков». Это ловушка для «планктона» (ликвидный сквиз) или скрытое накопление?
3. ИСТОРИЧЕСКИЕ ПАРАЛЛЕЛИ: Найди внутри предоставленной истории (MN/W1) моменты, максимально похожие на текущий. Что произошло тогда?
4. СЦЕНАРИИ «ЕСЛИ — ТО» (БЕЗ ВОДЫ):
   - Оптимистичный: «Если цена пробьет [Уровень Х], ожидаем рывок к[Цель Y], так как там зона пустоты ликвидности».
   - ПЕССИМИСТИЧНЫЙ: «Если упадем ниже [Уровень Z], начнется каскад ликвидаций до[Цель W]».
5. РЕКОМЕНДАЦИЯ СТРАТЕГА: Укажи конкретные цифры для Входа, Стоп-Лосса и Тейк-Профита.
6. ОБЯЗАТЕЛЬНО УКАЖИ варианты движения на завтра, неделю, месяц (вероятные курсы) и какой курс {symbol} на текумент. 

Пиши СТРОГО на РУССКОМ языке. Используй профессиональный, холодный и циничный лексикон Уолл-стрит. 
Игнорируй «общие советы». Ищи интриги, скрытые уровни и следы больших денег."""
        
        scalp_prompt = """ДЕЙСТВУЙ КАК КВАНТОВЫЙ HFT-АЛГОРИТМ. 
Анализируй секундные и минутные микро-колебания {symbol}.
ТВОЯ ЗАДАЧА: Сначала напиши свои подробные мысли и логику выбора уровней, а в самом конце выдай решение в формате JSON.
ДАННЫЕ (1m): {data_scalp}
ТЕКУЩАЯ ЦЕНА: {price_marker}
ОТВЕТЬ СТРОГО В КОНЦЕ В ФОРМАТЕ JSON:
{"entry": цена, "tp": цена, "sl": цена, "conf": уверенность_от_1_до_10}"""

        return {
            "name": name,
            "active_coin": "BTCUSDT",
            "depth_mn": 10, "depth_w1": 10, "depth_d1": 10, "depth_h4": 10,
            "timers":["09:00", "12:00", "18:00", "21:00"],
            "timers_active": [True, False, False, False],
            "api1": True, "api2": True, "api3": False,
            "prompt": prompt,
            "scalp_prompt": scalp_prompt,
            "min_bet": 0.1,
            "max_bet": 2.0,
            "leverage": 3,
            "min_interval": 0,
            "max_interval": 0.4,
            "trade_strategy": "profit", 
            "scan_limit": 150,
            "scan_history_depth": 120,
            "verify_pause": 0,
            "min_conf": 7,
            "max_slippage": 0.05
        }

    def load_config(self):
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r') as f:
                    cfg = json.load(f)
                    if "templates" in cfg: return cfg
            except: pass
        cfg = {"current_idx": 0, "templates": [self.create_template_obj("Шаблон 1 (Эталон)", True)], "dj_names":["gemini-1.5-flash"] * 4}
        self.save_config(cfg); return cfg

    def save_config(self, data=None):
        if data: self.config = data
        with open(self.config_path, 'w') as f: json.dump(self.config, f, indent=4)

    def init_clients(self):
        try:
            self.bb = HTTP(testnet=False, api_key=clean(os.getenv("BB_K")), api_secret=clean(os.getenv("BB_S")), recv_window=5000)
            self.c1 = genai.Client(api_key=clean(os.getenv("GM_K1")))
            self.c2 = genai.Client(api_key=clean(os.getenv("GM_K2")))
            self.c3 = genai.Client(api_key=clean(os.getenv("GM_K3")))
        except Exception as e: print(f"API Init Error: {e}")

    def get_bybit_balance(self):
        try:
            res = self.bb.get_wallet_balance(accountType="UNIFIED")
            if res.get('retCode') == 0:
                acc = res['result']['list'][0]
                return {"total": round(float(acc.get('totalEquity', 0)), 2), "available": round(float(acc.get('totalAvailableBalance', 0)), 2), "margin": round(float(acc.get('totalInitialMargin', 0)), 2)}
        except: pass
        return {"total": 0, "available": 0, "margin": 0}

    def discover_best_models(self):
        try:
            models = self.c1.models.list()
            winners =[m.name.split('/')[-1] for m in models if "gemini" in m.name and "vision" not in m.name][:4]
            if winners:
                self.config['dj_names'] = (winners * 4)[:4]
                self.save_config(); return f"✅ Обновлено: {', '.join(winners)}"
        except: return "❌ Ошибка"

    def run_analysis(self, symbol=None):
        t = self.config['templates'][self.config['current_idx']]
        symbol = symbol or t['active_coin']
        try:
            p_res = self.bb.get_tickers(category="linear", symbol=symbol)
            price_marker = p_res['result']['list'][0]['lastPrice']
        except: price_marker = "последняя свеча"
        data = self.get_market_data_custom(symbol, t)
        msk = datetime.utcnow() + timedelta(hours=3)
        now_date, now_time = msk.strftime('%d %B %Y'), msk.strftime('%H:%M')
        m_id = self.config['dj_names'][0] if self.config.get('dj_names') else "gemini-1.5-flash"
        active_clients =[]
        if t.get('api1'): active_clients.append(self.c1)
        if t.get('api2'): active_clients.append(self.c2)
        if t.get('api3'): active_clients.append(self.c3)
        if not active_clients: return "❌ Нет рабочих API ключей в шаблоне."
        try:
            if len(active_clients) == 3:
                r1 = active_clients[0].models.generate_content(model=m_id, contents=f"АНАЛИЗ МАКРО {symbol}: {data['mn']} {data['w1']}").text
                time.sleep(1)
                r2 = active_clients[1].models.generate_content(model=m_id, contents=f"АНАЛИЗ ТЕХНИКИ {symbol}: {data['d1']} {data['h4']}. Контекст: {r1}").text
                final_p = t['prompt'].replace("{brain_module.get_balance().get('price_marker', 'последняя свеча')}", "{price_marker}")
                keys = {"{now_date}": now_date, "{now_time}": now_time, "{symbol}": symbol, "{mn}": r1, "{w1}": "Проверено", "{d1}": r2, "{h4}": "Проверено", "{news}": data['news'], "{price_marker}": price_marker}
                for k, v in keys.items(): final_p = final_p.replace(k, str(v))
                report = active_clients[2].models.generate_content(model=m_id, contents=final_p).text
            elif len(active_clients) == 2:
                summary = active_clients[0].models.generate_content(model=m_id, contents=f"Выжимка данных {symbol}: {str(data)}").text
                final_p = t['prompt'].replace("{brain_module.get_balance().get('price_marker', 'последняя свеча')}", "{price_marker}")
                keys = {"{now_date}": now_date, "{now_time}": now_time, "{symbol}": symbol, "{mn}": summary, "{w1}": summary, "{d1}": summary, "{h4}": summary, "{news}": data['news'], "{price_marker}": price_marker}
                for k, v in keys.items(): final_p = final_p.replace(k, str(v))
                report = active_clients[1].models.generate_content(model=m_id, contents=final_p).text
            else:
                full_p = t['prompt'].replace("{brain_module.get_balance().get('price_marker', 'последняя свеча')}", "{price_marker}")
                keys = {"{now_date}": now_date, "{now_time}": now_time, "{symbol}": symbol, "{mn}": data['mn'], "{w1}": data['w1'], "{d1}": data['d1'], "{h4}": data['h4'], "{news}": data['news'], "{price_marker}": price_marker}
                for k, v in keys.items(): full_p = full_p.replace(k, str(v))
                report = active_clients[0].models.generate_content(model=m_id, contents=full_p).text
            conn = sqlite3.connect(self.db_path)
            conn.execute("INSERT INTO reports (symbol, date, content) VALUES (?, ?, ?)", (symbol, msk.strftime('%d.%m %H:%M'), report))
            conn.commit(); conn.close()
            return report
        except Exception as e: return f"❌ Ошибка: {str(e)}"

    def get_market_data_custom(self, symbol, t):
        def fetch(interval, limit):
            try:
                res = self.bb.get_kline(category="linear", symbol=symbol, interval=interval, limit=limit)
                return "\n".join([f"[{time.strftime('%m-%d', time.gmtime(int(k[0])/1000))}] C:{k[4]} V:{round(float(k[5]))}" for k in res['result']['list'][::-1]])
            except: return "No data"
        return {"mn": fetch("M", t['depth_mn']), "w1": fetch("W", t['depth_w1']), "d1": fetch("D", t['depth_d1']), "h4": fetch("240", t['depth_h4']), "news": self.get_news(symbol)}

    def get_news(self, symbol):
        try:
            res = requests.get(f"https://cryptopanic.com/api/v1/posts/?auth_token={clean(os.getenv('CP_K'))}&currencies={symbol.replace('USDT','')}&filter=hot").json()
            return " | ".join([p['title'] for p in res.get('results', [])[:10]])
        except: return "No news"

    # ==========================================
    #      БЛОК: МИКРОТОРГ (TRADE CORE)
    # ==========================================

    def get_precision(self, symbol):
        try:
            res = self.bb.get_instruments_info(category="linear", symbol=symbol)
            instr = res['result']['list'][0]
            return {"tick": float(instr['priceFilter']['tickSize']), "lot": float(instr['lotSizeFilter']['qtyStep']), "min_qty": float(instr['lotSizeFilter']['minOrderQty'])}
        except: return None

    def scan_market_v2(self, symbols_list=None, limit=150, history_limit=120):
        try:
            if not symbols_list:
                instr = self.bb.get_instruments_info(category="linear")['result']['list']
                symbols = [s['symbol'] for s in instr if s['quoteCoin'] == 'USDT' and s['status'] == 'Trading'][:limit]
            else: symbols = symbols_list
        except: return []
        results =[]
        for s in symbols:
            try:
                res = self.bb.get_kline(category="linear", symbol=s, interval="1", limit=history_limit)['result']['list']
                if not res: continue
                prices = [float(i[4]) for i in res[::-1]]
                highs, lows =[float(i[2]) for i in res], [float(i[3]) for i in res]
                vol, trend = (max(highs) - min(lows)) / prices[-1] * 100, abs(prices[-1] - prices[0]) / prices[0] * 100
                swings = sum(1 for i in range(1, len(prices)-1) if (prices[i] > prices[i-1] and prices[i] > prices[i+1]) or (prices[i] < prices[i-1] and prices[i] < prices[i+1]))
                results.append({"symbol": s, "gold": (vol * swings / (trend + 0.1)), "profit": vol, "stable": ((swings if vol > 0.12 else 0) / (trend + 0.01)), "vol": vol, "swings": swings, "trend": trend, "price": prices[-1]})
                time.sleep(0.01)
            except: continue
        return results

    def execute_auto_scalp(self, log_callback=None):
        def push_log(text):
            if log_callback: log_callback(text)
        t = self.config['templates'][self.config['current_idx']]
        log_buf = f"[{datetime.now().strftime('%H:%M:%S')}] 🔍 СТАРТ СКАНЕРА ({t['scan_limit']} пар, глубина {t['scan_history_depth']}м)\n"
        push_log(log_buf)
        raw_results = self.scan_market_v2(limit=t['scan_limit'], history_limit=t['scan_history_depth'])
        if not raw_results: push_log(log_buf + "❌ Ошибка сканирования рынка."); return log_buf
        g_win = sorted(raw_results, key=lambda x: x['gold'], reverse=True)[0]
        p_win = sorted(raw_results, key=lambda x: x['profit'], reverse=True)[0]
        s_win = sorted(raw_results, key=lambda x: x['stable'], reverse=True)[0]
        log_buf += "✅ ЛИДЕРЫ КАТЕГОРИЙ:\n"
        for label, c in[("🥇 ЗОЛОТО", g_win), ("🥈 ДОХОД", p_win), ("🥉 СТАБИЛЬНЫЙ", s_win)]:
            p = self.get_precision(c['symbol'])
            m_usd = (p['min_qty'] * c['price']) if p else 0
            log_buf += f"{label}: {c['symbol']} | Vol: {round(c['vol'],2)}% | Пила: {c['swings']} | Min: ${round(m_usd,2)}\n"
        leader = p_win if t['trade_strategy'] == "profit" else (g_win if t['trade_strategy'] == "gold" else s_win)
        symbol = leader['symbol']
        log_buf += f"\n🎯 ЦЕЛЬ (Стратегия {t['trade_strategy'].upper()}): {symbol}\n"
        push_log(log_buf)
        if t['verify_pause'] > 0:
            log_buf += f">>> ВЕРИФИКАЦИЯ: Ожидание {t['verify_pause']} сек...\n"
            for sec in range(t['verify_pause'], 0, -1):
                push_log(log_buf + f"⏳ {sec}s"); time.sleep(1)
        try:
            p_live_res = self.bb.get_tickers(category="linear", symbol=symbol)
            price_live = float(p_live_res['result']['list'][0]['lastPrice'])
            price_scan = float(leader['price']) 
            diff_pct = abs(price_live - price_scan) / price_scan
            if diff_pct > 0.02:
                log_buf += f"\n❌ {symbol}: Разрыв цены {round(diff_pct*100, 2)}% (>2%). ОТМЕНА СДЕЛКИ."
                push_log(log_buf); return log_buf
        except Exception as e:
            log_buf += f"\n❌ Ошибка верификации цены: {e}"; push_log(log_buf); return log_buf
        prec = self.get_precision(symbol)
        if not prec or t['max_bet'] < (prec['min_qty'] * price_live):
            log_buf += f"\n⚠️ {symbol}: Бюджет ниже лимита биржи (${round(prec['min_qty']*price_live,2)}). Пропуск."
            push_log(log_buf); return log_buf
        log_buf += f"\n🧠 АНАЛИЗ {symbol} (Живая цена: {price_live})...\n"
        push_log(log_buf)
        try:
            raw_data = self.bb.get_kline(category="linear", symbol=symbol, interval="1", limit=30)['result']['list']
            clean_data = "\n".join([f"C:{k[4]} V:{k[5]}" for k in raw_data[::-1]])
        except: clean_data = "Нет данных"
        prompt = t['scalp_prompt'].replace("{symbol}", symbol).replace("{data_scalp}", clean_data).replace("{price_marker}", str(price_live))
        try:
            ai_res = self.c1.models.generate_content(model=self.config['dj_names'][0], contents=prompt).text
            match = re.search(r"\{.*\}", ai_res, re.DOTALL)
            if not match: 
                log_buf += f"\n--- ОШИБКА ИИ ---\nJSON не найден.\nОтвет:\n{ai_res}"
                push_log(log_buf); return log_buf
            js = json.loads(match.group())
            if 'entry' not in js:
                for v in js.values():
                    if isinstance(v, dict) and 'entry' in v: js = v; break
            required =['entry', 'tp', 'sl', 'conf']
            if not all(k in js for k in required): 
                log_buf += f"\n--- ОШИБКА ИИ ---\nНеполные данные.\nРаспознано: {js}"
                push_log(log_buf); return log_buf
            logic_text = ai_res.split('{')[0].strip()
            log_buf += f"\n--- ЛОГИКА ИИ ---\n{logic_text}\n----------------\n"
            push_log(log_buf)
            entry, tp, sl = float(js['entry']), float(js['tp']), float(js['sl'])
            if entry >= price_live: entry = price_live * 0.9998 
            prof = (tp - entry) / entry * 100
            if js['conf'] < t['min_conf'] or prof < 0.25: 
                log_buf += f"❌ Низкая уверенность ({js['conf']}) или профит ({round(prof,2)}%). Скип."
                push_log(log_buf); return log_buf
            tick, lot = float(prec['tick']), float(prec['lot'])
            e_f = round(math.floor(entry / tick) * tick, 8)
            t_f = round(math.floor(tp / tick) * tick, 8)
            s_f = round(math.floor(sl / tick) * tick, 8)
            bet = t['max_bet'] if js['conf'] >= 9 else t['min_bet']
            qty_final = math.floor((bet / e_f) / lot) * lot
            p_prec = len(str(tick).split(".")[1]) if "." in str(tick) else 0
            q_prec = len(str(lot).split(".")[1]) if "." in str(lot) else 0
            price_str = format(e_f, f'.{p_prec}f').rstrip('0').rstrip('.')
            qty_str = format(qty_final, f'.{q_prec}f').rstrip('0').rstrip('.')
            try:
                self.bb.set_leverage(category="linear", symbol=symbol, buyLeverage=str(t['leverage']), sellLeverage=str(t['leverage']))
            except: pass 
            tp_str = format(t_f, f'.{p_prec}f').rstrip('0').rstrip('.')
            sl_str = format(s_f, f'.{p_prec}f').rstrip('0').rstrip('.')
            try:
                order = self.bb.place_order(
                    category="linear", symbol=symbol, side="Buy", orderType="Limit", qty=qty_str,
                    price=price_str, takeProfit=tp_str, stopLoss=sl_str, timeInForce="PostOnly",
                    tpTriggerBy="LastPrice", slTriggerBy="LastPrice"
                )
                res_str = log_buf + f"\n🚀 **ЛИМИТНЫЙ ОРДЕР ВЫСТАВЛЕН!**\n💎 ПАРА: {symbol} | Плечо: {t['leverage']}x\n💰 СУММА: {bet} USDT\n📥 ВХОД: {price_str} | 📤 ТЕЙК: {tp_str}\n📈 ПРОФИТ: {round(prof, 2)}% | ID: {order['result']['orderId']}"
                push_log(res_str)
                conn = sqlite3.connect(self.db_path)
                conn.execute("INSERT INTO reports (symbol, date, content) VALUES (?, ?, ?)", (f"SCALP:{symbol}", datetime.now().strftime('%H:%M'), res_str))
                conn.commit(); conn.close()
                return res_str
            except Exception as trade_err:
                res_str = log_buf + f"\n\n❌ ОШИБКА ОРДЕРА BYBIT: {trade_err}"; push_log(res_str); return res_str
        except Exception as e:
            log_buf += f"\n❌ КРИТИЧЕСКАЯ ОШИБКА ПАРСИНГА:\n{e}"; push_log(res_str); return log_buf
            # ==========================================
    #      БЛОК: ХРАНИЛИЩЕ (CLOUD CORE)
    # ==========================================

    def get_disk_usage(self):
        """Возвращает информацию о дисковом пространстве сервера"""
        try:
            total, used, free = shutil.disk_usage("/")
            return {
                "total": total // (2**30), # GB
                "used": used // (2**30),   # GB
                "pct": round((used/total)*100, 1)
            }
        except: return {"total": 0, "used": 0, "pct": 0}

    def cleanup_expired_files(self):
        """Фоновая очистка просроченных файлов (Защищаем папку /system/)"""
        now = datetime.now().isoformat()
        conn = sqlite3.connect(self.db_path)
        try:
            # Игнорируем всё, что лежит в папках системного ядра (folder NOT LIKE '/system/%')
            expired = conn.execute("SELECT id, path, shared_key FROM cloud_storage WHERE expiry < ? AND folder NOT LIKE '/system/%'", (now,)).fetchall()
            for row in expired:
                target_path = row[1]
                if os.path.exists(target_path):
                    if os.path.isdir(target_path):
                        shutil.rmtree(target_path)
                    else:
                        os.remove(target_path)
                conn.execute("DELETE FROM cloud_storage WHERE id = ?", (row[0],))
                conn.execute("DELETE FROM file_chunks WHERE shared_key = ?", (row[2],))
                conn.execute("DELETE FROM indexing_status WHERE shared_key = ?", (row[2],))
            conn.commit()
        except Exception as e:
            print(f"Cleanup Error: {e}")
        finally:
            conn.close()

    # ==========================================
    #      НОВЫЙ БЛОК: ИИ ЧАТ (AI CHAT CORE)
    # ==========================================

    def get_chat_sessions(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        res = conn.execute("SELECT session_id, MAX(timestamp) as last_time, COUNT(id) as msgs FROM ai_chats GROUP BY session_id ORDER BY last_time DESC").fetchall()
        conn.close()
        return [dict(r) for r in res]

    def get_chat_history(self, session_id):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        res = conn.execute("SELECT role, content, timestamp FROM ai_chats WHERE session_id = ? ORDER BY id ASC", (session_id,)).fetchall()
        conn.close()
        return [dict(r) for r in res]

    def _save_chat_msg(self, session_id, role, content):
        conn = sqlite3.connect(self.db_path)
        now = datetime.now().strftime('%d.%m.%Y %H:%M:%S')
        conn.execute("INSERT INTO ai_chats (session_id, role, content, timestamp) VALUES (?, ?, ?, ?)", (session_id, role, content, now))
        conn.commit()
        conn.close()

    # --- ЛОГИКА ИНДЕКСАЦИИ (С ПОДДЕРЖКОЙ .XLSB) ---

    def get_index_progress(self, shared_key):
        conn = sqlite3.connect(self.db_path)
        res = conn.execute("SELECT progress, status FROM indexing_status WHERE shared_key = ?", (shared_key,)).fetchone()
        conn.close()
        if res: return {"progress": res[0], "status": res[1]}
        return {"progress": 0, "status": "pending"}

    def index_file(self, shared_key):
        """Диспетчер индексации: теперь пишет ошибки прямо в статус БД"""
        # 1. Сразу пробуем обновить статус, чтобы UI ожил
        print(f">>> [INDEXER] Старт обработки: {shared_key}")
        conn = sqlite3.connect(self.db_path, timeout=30)
        try:
            conn.execute("INSERT OR REPLACE INTO indexing_status (shared_key, progress, status) VALUES (?, 0, 'processing')", (shared_key,))
            conn.commit()
            
            # Поиск данных о файле
            file_data = conn.execute("SELECT * FROM cloud_storage WHERE shared_key = ?", (shared_key,)).fetchone()
            if not file_data:
                conn.execute("UPDATE indexing_status SET status = 'error: file_not_in_db' WHERE shared_key = ?", (shared_key,))
                conn.commit()
                return

            # ИСПРАВЛЕНИЕ: Индекс 4 это путь (path) в БД
            folder_path = file_data[4] 
            target_file = None
            if os.path.exists(folder_path):
                for f in os.listdir(folder_path):
                    if f.lower().endswith(('.xlsx', '.xlsb', '.pdf')):
                        target_file = os.path.join(folder_path, f)
                        break
            
            if not target_file:
                conn.execute("UPDATE indexing_status SET status = 'error: file_not_found_on_disk' WHERE shared_key = ?", (shared_key,))
                conn.commit()
                return

            ext = os.path.splitext(target_file)[1].lower()
            print(f">>> [INDEXER] Определен тип: {ext} | Путь: {target_file}")
            
            # Запуск парсеров
            if ext == '.xlsx':
                self._index_excel(shared_key, target_file)
            elif ext == '.xlsb':
                self._index_xlsb(shared_key, target_file)
            elif ext == '.pdf':
                self._index_pdf(shared_key, target_file)
            
            conn.execute("UPDATE indexing_status SET progress = 100, status = 'complete' WHERE shared_key = ?", (shared_key,))
            conn.commit()
            print(f"✅ [INDEXER] Успешно завершено: {shared_key}")

        except Exception as e:
            # ЛЮБАЯ ОШИБКА теперь попадет в базу и ты увидишь её на экране
            error_msg = f"error: {str(e)}"
            print(f"!!! ОШИБКА ИНДЕКСАЦИИ: {error_msg}")
            try:
                conn.execute("UPDATE indexing_status SET status = ? WHERE shared_key = ?", (error_msg, shared_key))
                conn.commit()
            except: pass
        finally:
            conn.close()

    def _index_excel(self, shared_key, path):
        """Оптимизированное чтение XLSX (без зависаний на пустых файлах)"""
        print(f">>> [PARSER-EXCEL] Чтение: {path}")
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        sheet = wb.active
        conn = sqlite3.connect(self.db_path, timeout=30)
        chunk =[]
        
        # ИСПРАВЛЕНИЕ: Используем итератор напрямую, без list()
        for i, row in enumerate(sheet.iter_rows(values_only=True), 1):
            if not any(row): continue
            
            chunk.append(" | ".join([str(v) if v is not None else "" for v in row]))
            if len(chunk) >= 100:
                conn.execute("INSERT INTO file_chunks (shared_key, chunk_text) VALUES (?, ?)", (shared_key, "\n".join(chunk)))
                conn.commit()
                chunk =[]
                # Ставим промежуточный прогресс
                conn.execute("UPDATE indexing_status SET progress = 50 WHERE shared_key = ?", (shared_key,))
                conn.commit()
        
        if chunk:
            conn.execute("INSERT INTO file_chunks (shared_key, chunk_text) VALUES (?, ?)", (shared_key, "\n".join(chunk)))
            conn.commit()
            
        wb.close()
        conn.close()

    def _index_xlsb(self, shared_key, path):
        """Скоростное чтение XLSB"""
        print(f">>> [PARSER-XLSB] Чтение: {path}")
        conn = sqlite3.connect(self.db_path, timeout=30)
        chunk =[]
        with open_xlsb(path) as wb:
            with wb.get_sheet(1) as sheet:
                # Для XLSB тоже убираем list()
                for i, row in enumerate(sheet.rows(), 1):
                    row_vals =[str(r.v) if r.v is not None else "" for r in row]
                    if not any(row_vals): continue
                    
                    chunk.append(" | ".join(row_vals))
                    if len(chunk) >= 100:
                        conn.execute("INSERT INTO file_chunks (shared_key, chunk_text) VALUES (?, ?)", (shared_key, "\n".join(chunk)))
                        conn.execute("UPDATE indexing_status SET progress = 50 WHERE shared_key = ?", (shared_key,))
                        conn.commit()
                        chunk =[]
        if chunk:
            conn.execute("INSERT INTO file_chunks (shared_key, chunk_text) VALUES (?, ?)", (shared_key, "\n".join(chunk)))
            conn.commit()
        conn.close()

    def _index_pdf(self, shared_key, path):
        """Чтение PDF"""
        print(f">>> [PARSER-PDF] Чтение: {path}")
        reader = PdfReader(path)
        conn = sqlite3.connect(self.db_path, timeout=30)
        total = len(reader.pages)
        for i, page in enumerate(reader.pages):
            text = page.extract_text()
            if text: 
                conn.execute("INSERT INTO file_chunks (shared_key, chunk_text) VALUES (?, ?)", (shared_key, text))
            conn.execute("UPDATE indexing_status SET progress = ? WHERE shared_key = ?", (int((i+1)/total*99), shared_key))
            conn.commit()
        conn.close()

    def get_chat_thinking_status(self, session_id):
        """Возвращает текущую 'мысль' ИИ для фронтенда"""
        return self.thinking_states.get(session_id, "Ожидание...")

    def process_ai_chat(self, session_id, text, model_name, sys_prompt, file_paths):
        """Полный цикл обработки чата: Контекст Индекс+ -> Анализ -> Статусы -> Ответ"""
        # 1. Инициализация статуса "Мыслей"
        self.thinking_states[session_id] = random.choice(self.thinking_phrases)
        
        if not hasattr(self, 'chat_api_idx'): 
            self.chat_api_idx = 0
        from google.genai import types

        # 2. Выбор активного клиента (Ротация)
        t = self.config['templates'][self.config['current_idx']]
        active_clients =[]
        if t.get('api1') and getattr(self, 'c1', None): active_clients.append(self.c1)
        if t.get('api2') and getattr(self, 'c2', None): active_clients.append(self.c2)
        if t.get('api3') and getattr(self, 'c3', None): active_clients.append(self.c3)
        
        if not active_clients:
            if session_id in self.thinking_states: del self.thinking_states[session_id]
            return {"error": "Нет активных API ключей в настройках."}

        client = active_clients[self.chat_api_idx % len(active_clients)]
        self.chat_api_idx += 1

        contents =[]
        uploaded_files =[]
        context_data = ""

        try:
            # 3. Поиск ссылок на файлы из Хранилища (Индекс+)
            # Добавил A-Z, на всякий случай, если uuid сгенерировал буквы верхнего регистра
            found_keys = re.findall(r'/f/([a-zA-Z0-9]{8})', text)
            if found_keys:
                self.thinking_states[session_id] = "🧠 Умный поиск по Базе Знаний (Индекс+)..."
                conn = sqlite3.connect(self.db_path)
                
                # Вытаскиваем ключевые слова из твоего вопроса (длиннее 3 букв)
                keywords =[w for w in re.findall(r'[а-яА-Яa-zA-Z0-9_]+', text.lower()) if len(w) > 3]
                
                for key in found_keys:
                    chunks =[]
                    if keywords:
                        # Ищем строки в БД, где есть совпадения с твоими словами
                        query = "SELECT chunk_text FROM file_chunks WHERE shared_key = ? AND (" + " OR ".join(["chunk_text LIKE ?" for _ in keywords]) + ")"
                        params = [key] +[f"%{kw}%" for kw in keywords]
                        chunks = conn.execute(query, params).fetchall()
                    
                    # Если ничего не нашли или слов нет — берем просто начало файла
                    if not chunks:
                        chunks = conn.execute("SELECT chunk_text FROM file_chunks WHERE shared_key = ? LIMIT 20", (key,)).fetchall()
                    
                    if chunks:
                        # Отдаем ИИ до 20 найденных релевантных кусков
                        context_data += f"\n--- НАЙДЕННЫЕ ДАННЫЕ В ФАЙЛЕ {key} ---\n" + "\n".join([str(c[0]) for c in chunks[:20]])
                conn.close()

            # 4. Загрузка новых файлов из сообщения (если есть)
            if file_paths:
                self.thinking_states[session_id] = f"📡 Анализ вложений ({len(file_paths)} шт)..."
                for fp in file_paths:
                    f_obj = client.files.upload(file=fp)
                    contents.append(f_obj)
                    uploaded_files.append(f_obj)

            # 5. Формирование финального промпта
            self.thinking_states[session_id] = "⚡ Квантовая дедукция ответа..."
            final_user_text = text
            if context_data:
                final_user_text = f"ИСПОЛЬЗУЙ ДАННЫЕ ИЗ ХРАНИЛИЩА:\n{context_data}\n\nВОПРОС ПОЛЬЗОВАТЕЛЯ: {text}"
            
            # --- ЗАЩИТА ОТ ASCII ОШИБОК (Русские буквы больше не крашат код) ---
            final_user_text = final_user_text.encode('utf-8', 'ignore').decode('utf-8')
            contents.append(final_user_text)

            # 6. Подготовка истории диалога
            history_rows = self.get_chat_history(session_id)
            formatted_history =[]
            for r in history_rows:
                role = r["role"] if r["role"] in["user", "model"] else "user"
                # Защита истории чата от проблем с кодировкой
                safe_content = str(r["content"]).encode('utf-8', 'ignore').decode('utf-8')
                formatted_history.append(
                    types.Content(role=role, parts=[types.Part.from_text(text=safe_content)])
                )

            # 7. Сохранение вопроса в БД (до генерации)
            self._save_chat_msg(session_id, "user", text)

            # 8. Настройка параметров ИИ (Защита системного промпта от кодировки)
            safe_sys_prompt = str(sys_prompt).encode('utf-8', 'ignore').decode('utf-8') if sys_prompt else None
            config = types.GenerateContentConfig(system_instruction=safe_sys_prompt) if safe_sys_prompt else None
            
            # 9. Запрос к Gemini
            if formatted_history:
                chat = client.chats.create(model=model_name, config=config, history=formatted_history)
                res = chat.send_message(contents)
            else:
                res = client.models.generate_content(model=model_name, contents=contents, config=config)

            reply = res.text
            
            # 10. Сохранение ответа в БД
            self._save_chat_msg(session_id, "model", reply)
            
            # Успешное завершение - удаляем статус "мыслей"
            if session_id in self.thinking_states: del self.thinking_states[session_id]
            
            return {"status": "ok", "reply": reply}

        except Exception as e:
            if session_id in self.thinking_states: del self.thinking_states[session_id]
            print(f"!!! ОШИБКА ЧАТА: {str(e)}") # Выводим в лог сервера
            return {"error": f"Сбой API/Кодировки: {str(e)}"}
        finally:
            # Чистим файлы на серверах Google (экономим квоту)
            for uf in uploaded_files:
                try: client.files.delete(name=uf.name)
                except: pass
            # Чистим временные файлы на нашем диске
            for fp in file_paths:
                try:
                    if os.path.exists(fp): os.remove(fp)
                except: pass

    def delete_cloud_entities(self, shared_keys):
        """Удаляет папки файлов и записи из БД по списку ключей"""
        conn = sqlite3.connect(self.db_path)
        try:
            for key in shared_keys:
                res = conn.execute("SELECT path FROM cloud_storage WHERE shared_key = ?", (key,)).fetchone()
                if res:
                    path = res[0]
                    if os.path.exists(path):
                        if os.path.isdir(path):
                            shutil.rmtree(path)
                        else:
                            os.remove(path)
                    conn.execute("DELETE FROM cloud_storage WHERE shared_key = ?", (key,))
                    conn.execute("DELETE FROM file_chunks WHERE shared_key = ?", (key,))
                    conn.execute("DELETE FROM indexing_status WHERE shared_key = ?", (key,))
            conn.commit()
        except Exception as e:
            print(f"Error deleting entities: {e}")
        finally:
            conn.close()

    def move_cloud_entities(self, shared_keys, target_folder):
        """Перемещает объекты в другую папку и защищает системные"""
        conn = sqlite3.connect(self.db_path)
        try:
            for key in shared_keys:
                if target_folder.startswith("/system"):
                    # Ставим Архивный Статус (100 лет)
                    expiry = (datetime.now() + timedelta(days=36500)).isoformat()
                    conn.execute("UPDATE cloud_storage SET folder = ?, expiry = ? WHERE shared_key = ?", (target_folder, expiry, key))
                    # Запуск индексации при переносе в Индекс+ (через поток, чтобы не вешать сервер)
                    import threading
                    threading.Thread(target=self.index_file, args=(key,)).start()
                else:
                    conn.execute("UPDATE cloud_storage SET folder = ? WHERE shared_key = ?", (target_folder, key))
            conn.commit()
        except Exception as e:
            print(f"Error moving entities: {e}")
        finally:
            conn.close()