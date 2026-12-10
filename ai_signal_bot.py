import ccxt
import pandas as pd
import time
import requests
import json
import os
from datetime import datetime

# --- ТВОИ ДАННЫЕ ---
TELEGRAM_BOT_TOKEN = "9037564804:AAGvd7XxsJ-I95XHlZF6QXWlV1K1WhzEMbM"
TELEGRAM_CHAT_ID = "-1005943986703"
VIP_INVITE_LINK = "https://t.me/+l0fLrP0uG9kzODgy" # ВСТАВЬ ССЫЛКУ!
CRYPTO_BOT_TOKEN = "696968:AAg5zDa0MEhauxupq3dxrobjabbS3O9odwf"
PRICE_USDT = 2
LIMIT = 40

exchange = ccxt.kucoin({'enableRateLimit': True, 'timeout': 10000})
recent_signals = {}
SYMBOLS = [] 

def get_users_count():
    if os.path.exists("users.json"):
        try:
            with open("users.json", 'r') as f: return json.load(f).get("count", 0)
        except: return 0
    return 0

def increment_users_count():
    count = get_users_count() + 1
    try:
        with open("users.json", 'w') as f: json.dump({"count": count}, f)
    except: pass

def send_telegram_message(chat_id, text):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    try:
        requests.post(url, json=payload, timeout=5)
    except: pass

def create_invoice(user_id, amount=PRICE_USDT):
    url = "https://pay.crypt.bot/api/createInvoice"
    headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
    payload = {"asset": "USDT", "amount": str(amount), "description": "VIP Access", "payload": f"user_{user_id}"}
    try:
        res = requests.post(url, headers=headers, data=payload, timeout=5)
        if res.json().get("ok"): return res.json()['result']['pay_url']
    except: pass
    return None

def check_payments(user_id, chat_id):
    url = "https://pay.crypt.bot/api/getInvoices"
    headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
    try:
        res = requests.get(url, headers=headers, params={"status": "paid"}, timeout=5).json()
        for invoice in res.get("result", []):
            if invoice.get("payload") == f"user_{user_id}" and invoice.get("status") == "paid":
                send_telegram_message(chat_id, f"✅ <b>Оплата прошла!</b>\nСсылка в канал: {VIP_INVITE_LINK}")
                return True
    except: pass
    return False

def check_updates(last_update_id):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    try:
        res = requests.get(url, params={"offset": last_update_id + 1, "timeout": 1}, timeout=3).json()
        if res.get("ok"):
            for update in res.get("result", []):
                last_update_id = update["update_id"]
                if "message" in update and "text" in update["message"]:
                    text = update["message"]["text"].lower()
                    user_id = update["message"]["from"]["id"]
                    chat_id = update["message"]["chat"]["id"]
                    
                    if text == "/start":
                        count = get_users_count()
                        if count < LIMIT:
                            increment_users_count()
                            send_telegram_message(chat_id, f"👋 Привет! Ты в числе первых 40.\nДоступ <b>БЕСПЛАТНО</b>:\n{VIP_INVITE_LINK}")
                        else:
                            send_telegram_message(chat_id, f"👋 Привет! Места закончились.\nДоступ стоит {PRICE_USDT} USDT. Напиши /buy.")
                    elif text == "/buy":
                        if not check_payments(user_id, chat_id):
                            pay_url = create_invoice(user_id)
                            if pay_url: send_telegram_message(chat_id, f"💳 <b>Счет:</b>\n{pay_url}\n\nПосле оплаты нажми /check.")
                    elif text == "/check":
                        if not check_payments(user_id, chat_id):
                            send_telegram_message(chat_id, "❌ Оплата не найдена.")
    except: pass
    return last_update_id
def update_top_symbols():
    global SYMBOLS
    try:
        tickers = exchange.fetch_tickers()
        usdt_tickers = [(s, t['quoteVolume']) for s, t in tickers.items() if s.endswith('/USDT') and t['quoteVolume']]
        usdt_tickers.sort(key=lambda x: x[1], reverse=True)
        SYMBOLS = [x[0] for x in usdt_tickers[:50]]
        print(f"[*] ТОП-50 монет загружено.")
    except Exception as e:
        print(f"[-] Ошибка получения списка: {e}")

# --- БЛОК АНАЛИТИКИ (RSI, MACD, ATR) ---
def calculate_indicators(ohlcv):
    df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    
    # RSI (14)
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    df['RSI'] = 100 - (100 / (1 + rs))
    
    # MACD (12, 26, 9)
    exp1 = df['close'].ewm(span=12, adjust=False).mean()
    exp2 = df['close'].ewm(span=26, adjust=False).mean()
    df['MACD'] = exp1 - exp2
    df['Signal_Line'] = df['MACD'].ewm(span=9, adjust=False).mean()
    
    # ATR (14) для TP/SL
    high_low = df['high'] - df['low']
    high_close = (df['high'] - df['close'].shift()).abs()
    low_close = (df['low'] - df['close'].shift()).abs()
    ranges = pd.concat([high_low, high_close, low_close], axis=1)
    true_range = ranges.max(axis=1)
    df['ATR'] = true_range.rolling(14).mean()
    
    return df

def analyze_market(symbol):
    try:
        # 1. Берем данные 1m, 15m, 1h
        ohlcv_1m = exchange.fetch_ohlcv(symbol, '1m', limit=50)
        ohlcv_15m = exchange.fetch_ohlcv(symbol, '15m', limit=50)
        ohlcv_1h = exchange.fetch_ohlcv(symbol, '1h', limit=50)
        
        df_1m = calculate_indicators(ohlcv_1m)
        df_15m = calculate_indicators(ohlcv_15m)
        df_1h = calculate_indicators(ohlcv_1h)
        
        last_1m = df_1m.iloc[-1]
        last_15m = df_15m.iloc[-1]
        last_1h = df_1h.iloc[-1]
        
        # Проверка объемов (текущий объем больше среднего за 20 минут в 1.5 раза)
        vol_avg = df_1m['volume'].rolling(20).mean().iloc[-2]
        vol_now = last_1m['volume']
        is_high_volume = vol_now > (vol_avg * 1.5) if vol_avg > 0 else False
        
        # Логика тренда (EMA на 15m и 1h)
        trend_15m = df_15m['close'].ewm(span=20, adjust=False).mean().iloc[-1]
        trend_1h = df_1h['close'].ewm(span=20, adjust=False).mean().iloc[-1]
        
        price = last_1m['close']
        atr = last_1m['ATR']
        
        # --- ЛОГИКА LONG ---
        if price > trend_15m and price > trend_1h:
            # Если RSI не перекуплен (меньше 70)
            if last_1m['RSI'] < 70 and last_15m['MACD'] > last_15m['Signal_Line']:
                if is_high_volume:
                    sl = price - (atr * 1.5)
                    tp1 = price + (atr * 2.0)
                    tp2 = price + (atr * 3.5)
                    return "ВВЕРХ", price, sl, tp1, tp2, last_1m['RSI'], "Высокий"
                    
        # --- ЛОГИКА SHORT ---
        elif price < trend_15m and price < trend_1h:
            # Если RSI не перепродан (больше 30)
            if last_1m['RSI'] > 30 and last_15m['MACD'] < last_15m['Signal_Line']:
                if is_high_volume:
                    sl = price + (atr * 1.5)
                    tp1 = price - (atr * 2.0)
                    tp2 = price - (atr * 3.5)
                    return "ВНИЗ", price, sl, tp1, tp2, last_1m['RSI'], "Высокий"
                    
        return None
    except Exception as e:
        return None

def main():
    print("[*] PRO-BOT запущен. Аналитика включена.")
    try:
        requests.get(f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/deleteWebhook")
    except: pass

    last_update_id = 0
    last_prediction_time = 0
    last_symbol_update = 0
    while True:
        try:
            last_update_id = check_updates(last_update_id)
            current_time = time.time()
            
            if current_time - last_symbol_update >= 3600:
                update_top_symbols()
                last_symbol_update = current_time
            
            # Сканируем раз в 5 минут (чтобы не спамить и дать рынку сформировать тренд)
            if current_time - last_prediction_time >= 300:
                if not SYMBOLS:
                    print("[-] Ждем загрузки списка монет...")
                else:
                    print("[*] Запуск PRO-анализа рынка...")
                    best_signal = None
                    best_volatility = 0
                    
                    for symbol in SYMBOLS:
                        # Кулдаун 30 минут на монету
                        if symbol in recent_signals and current_time - recent_signals[symbol] < 1800:
                            continue 

                        result = analyze_market(symbol)
                        if result:
                            direction, price, sl, tp1, tp2, rsi, vol_status = result
                            
                            # Считаем волатильность, чтобы выбрать лучшую монету из всех
                            volatility = abs((tp1 - price) / price) * 100
                            if volatility > best_volatility:
                                best_volatility = volatility
                                best_signal = (symbol, direction, price, sl, tp1, tp2, rsi, vol_status)
                        
                        time.sleep(0.1) # Пауза для API биржи
                    
                    if best_signal:
                        symbol, direction, price, sl, tp1, tp2, rsi, vol_status = best_signal
                        emoji = "🟢" if direction == "ВВЕРХ" else "🔴"
                        
                        msg = (
                            f"{emoji} <b>PRO-СИГНАЛ: {symbol}</b>\n"
                            f"Направление: <b>{direction}</b> ⚡️\n\n"
                            f"💵 <b>Вход:</b> {price:.4f}\n"
                            f"🎯 <b>TP1:</b> {tp1:.4f}\n"
                            f"🎯 <b>TP2:</b> {tp2:.4f}\n"
                            f"🛑 <b>SL:</b> {sl:.4f}\n\n"
                            f"📊 <b>Аналитика:</b>\n"
                            f"├ RSI (1m): {rsi:.1f}\n"
                            f"├ Объемы: <b>{vol_status}</b>\n"
                            f"└ Тренд: MTF (15m/1h) подтвержден\n\n"
                            f"⚠️ <i>Не является финансовым советом.</i>"
                        )
                        
                        send_telegram_message(TELEGRAM_CHAT_ID, msg)
                        print(f"[!] Отправлен PRO-сигнал: {symbol} {direction} (RSI: {rsi:.1f})")
                        
                        recent_signals[symbol] = current_time 
                            
                    last_prediction_time = current_time
                
            time.sleep(1) 
            
        except Exception as e:
            print(f"Критическая ошибка: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
