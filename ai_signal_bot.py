import ccxt
import pandas as pd
import time
import requests
import json
import os
from datetime import datetime

# --- ТВОИ ДАННЫЕ ---
TELEGRAM_BOT_TOKEN = "9037564804:AAGvd7XxsJ-I95XHlZF6QXWLv1K1WhzEMbM"
TELEGRAM_CHAT_ID = "-1005943986703"
VIP_INVITE_LINK = "https://t.me/+l0fLrP0uG9kzODgy" # ВСТАВЬ ССЫЛКУ!
CRYPTO_BOT_TOKEN = "696968:AAg5zDa0MEhauxupq3dxrobjabbS3O9odwf"
PRICE_USDT = 2
LIMIT = 40

# Отключаем таймауты у ccxt, чтобы не зависал
exchange = ccxt.bybit({'enableRateLimit': True, 'timeout': 3000})
SYMBOLS = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT', 'XRP/USDT', 'ADA/USDT']

# Очередь сигналов для проверки (без потоков)
pending_signals = []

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
        # Строгий таймаут 5 секунд
        requests.post(url, json=payload, timeout=5)
    except Exception as e:
        print(f"[-] Ошибка отправки: {e}")

def create_invoice(user_id, amount=PRICE_USDT):
    url = "https://pay.crypt.bot/api/createInvoice"
    headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
    payload = {"asset": "USDT", "amount": str(amount), "description": "VIP Access", "payload": f"user_{user_id}"}
    try:
        res = requests.post(url, headers=headers, data=payload, timeout=5)
        if res.json().get("ok"): return res.json()['result']['pay_url']
    except Exception as e:
        print(f"[-] Ошибка CryptoBot: {e}")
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
    """Эта функция должна работать ВСЕГДА, даже если биржа лежит"""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    try:
        res = requests.get(url, params={"offset": last_update_id + 1, "timeout": 3}, timeout=5).json()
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
    except Exception as e:
        pass # Молча пропускаем ошибки сети, чтобы не спамить в логи
    return last_update_id

def main():
    print("[*] Бот запущен. Работаем!")
    last_update_id = 0
    last_prediction_time = 0

    while True:
        try:
            # 1. СНАЧАЛА слушаем команды (/start, /buy)
            last_update_id = check_updates(last_update_id)
            
            current_time = time.time()
            
            # 2. Проверяем, не пора ли выдать результат по старым сигналам
            for sig in pending_signals[:]: 
                if current_time >= sig["expire"]:
                    try:
                        # Пытаемся получить цену с жестким таймаутом
                        ohlcv = exchange.fetch_ohlcv(sig["symbol"], '1m', limit=1)
                        current_price = ohlcv[-1][4]
                        
                        if (sig["direction"] == "ВВЕРХ" and current_price > sig["entry"]) or (sig["direction"] == "ВНИЗ" and current_price < sig["entry"]):
                            msg = f"✅ <b>СИГНАЛ СРАБОТАЛ!</b>\n{sig['symbol']} {sig['direction']}!\nВход: {sig['entry']:.4f}\nСейчас: {current_price:.4f}\nПрофит взят! 💰"
                        else:
                            msg = f"❌ <b>Рынок пошел против нас.</b>\n{sig['symbol']} не оправдал прогноз."
                        
                        send_telegram_message(TELEGRAM_CHAT_ID, msg)
                    except Exception as e:
                        print(f"[-] Не смог проверить сигнал: {e}")
                    
                    pending_signals.remove(sig)
            
            # 3. Ищем новые сигналы раз в 2 минуты (5 сигналов за 10 минут)
            if current_time - last_prediction_time >= 120:
                print("[*] Сканирую рынок...")
                best_symbol = None
                best_change = 0
                best_price = 0
                best_dir = ""
                
                for symbol in SYMBOLS:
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
                        print(f"[-] Биржа не отвечает по {symbol}")
                        continue
                
                if best_symbol:
                    emoji = "🟢" if "ВВЕРХ" in best_dir else "🔴"
                    msg = (f"{emoji} <b>СИГНАЛ: {best_symbol} через 5 минут пойдет {best_dir}</b>\n\n"
                           f"💵 Текущая цена: {best_price:.4f}")
                    
                    send_telegram_message(TELEGRAM_CHAT_ID, msg)
                    print(f"[!] Отправлен сигнал: {best_symbol} {best_dir}")
                    
                    # Ставим в очередь на проверку через 5 минут
                    pending_signals.append({
                        "symbol": best_symbol,
                        "entry": best_price,
                        "direction": best_dir,
                        "expire": time.time() + 300
})
                        
                last_prediction_time = current_time
                
            time.sleep(2) # Небольшая пауза, чтобы не грузить сервер
            
        except Exception as e:
            print(f"Критическая ошибка: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
