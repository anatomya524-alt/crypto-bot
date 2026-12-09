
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

exchange = ccxt.kucoin({'enableRateLimit': True, 'timeout': 5000})

pending_signals = []
recent_signals = {}
SYMBOLS = [] # Список будет обновляться автоматически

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
        r = requests.post(url, json=payload, timeout=5)
        if r.status_code != 200:
            print(f"[!] ОШИБКА ТЕЛЕГРАМ: {r.text}")
    except Exception as e:
        print(f"[-] Ошибка сети: {e}")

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
        if not res.get("ok"):
            return last_update_id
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
# ФУНКЦИЯ АВТО-ОБНОВЛЕНИЯ СПИСКА МОНЕТ
def update_top_symbols():
    global SYMBOLS
    try:
        tickers = exchange.fetch_tickers()
        usdt_tickers = []
        for symbol, ticker in tickers.items():
            if symbol.endswith('/USDT') and ticker['quoteVolume'] is not None:
                usdt_tickers.append((symbol, ticker['quoteVolume']))
        
        # Сортируем по объему торгов и берем топ-50 (самые ликвидные)
        usdt_tickers.sort(key=lambda x: x[1], reverse=True)
        SYMBOLS = [x[0] for x in usdt_tickers[:50]]
        print(f"[*] Список монет обновлен. Загружено {len(SYMBOLS)} монет.")
    except Exception as e:
        print(f"[-] Ошибка получения списка монет: {e}")

def main():
    print("[*] Бот запущен. Работаем!")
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
            
            # Обновляем список топ-50 монет раз в час (3600 секунд)
            if current_time - last_symbol_update >= 3600:
                update_top_symbols()
                last_symbol_update = current_time
            
            for sig in pending_signals[:]: 
                if current_time >= sig["expire"]:
                    try:
                        ohlcv = exchange.fetch_ohlcv(sig["symbol"], '1m', limit=1)
                        current_price = ohlcv[-1][4]
                        if (sig["direction"] == "ВВЕРХ" and current_price > sig["entry"]) or (sig["direction"] == "ВНИЗ" and current_price < sig["entry"]):
                            msg = f"✅ <b>СИГНАЛ СРАБОТАЛ!</b>\n{sig['symbol']} {sig['direction']}!\nВход: {sig['entry']:.4f}\nСейчас: {current_price:.4f}\nПрофит взят! 💰"
                        else:
                            msg = f"❌ <b>Рынок пошел против нас.</b>\n{sig['symbol']} не оправдал прогноз."
                        send_telegram_message(TELEGRAM_CHAT_ID, msg)
                    except: pass
                    pending_signals.remove(sig)
            
            if current_time - last_prediction_time >= 120:
                if not SYMBOLS:
                    print("[-] Ждем загрузки списка монет...")
                else:
                    print("[*] Сканирую рынок...")
                    best_symbol = None
                    best_change = 0
                    best_price = 0
                    best_dir = ""
                    
                    for symbol in SYMBOLS:
                        if symbol in recent_signals and current_time - recent_signals[symbol] < 900:
                            continue 

                        try:
                            ohlcv = exchange.fetch_ohlcv(symbol, '1m', limit=5)
                            close_now = ohlcv[-1][4]
                            close_prev = ohlcv[-2][4]
                            change = abs((close_now - close_prev) / close_prev) * 100
                            
                            if change > best_change:
                                best_change = change
                                best_symbol = symbol
                                best_price = close_now
                                best_dir = "ВВЕРХ 📈" if close_now > close_prev else "ВНИЗ 📉"
                        except Exception as e:
                            continue
                    
                    if best_symbol and best_change > 0.1: # Шлем только если изменение больше 0.1%
                        emoji = "🟢" if "ВВЕРХ" in best_dir else "🔴"
                        msg = (f"{emoji} <b>СИГНАЛ: {best_symbol} через 5 минут пойдет {best_dir}</b>\n\n"
                               f"💵 Текущая цена: {best_price:.4f}\n"
                               f"📈 Изменение: {best_change:.2f}%")
                        
                        send_telegram_message(TELEGRAM_CHAT_ID, msg)
                        print(f"[!] Отправлен сигнал: {best_symbol} {best_dir}")
                        
                        recent_signals[best_symbol] = current_time 
                        
                        pending_signals.append({
                            "symbol": best_symbol,
                            "entry": best_price,
                            "direction": best_dir,
                            "expire": time.time() + 300
                        })
                            
                    last_prediction_time = current_time
                
            time.sleep(1) 
            
        except Exception as e:
            print(f"Критическая ошибка: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
