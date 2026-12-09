import ccxt
import pandas as pd
import time
import requests
import json
import os
from datetime import datetime

# --- ТВОИ ДАННЫЕ ---
TELEGRAM_BOT_TOKEN = "9037564804:AAGvd7XxsJ-I95XHlZF6QXWlV1K1WhzEMbM"
TELEGRAM_CHAT_ID = "-1005943986703" # Твой канал
# Ссылка-приглашение в твой канал (сгенерируй в настройках канала)
VIP_INVITE_LINK = "https://t.me/+l0fLrP0uG9kzODgy" 
# Токен CryptoBot (вставь свой, если он другой)
CRYPTO_BOT_TOKEN = "696968:AAg5zDa0MEhauxupq3dxrobjabbS3O9odwf" 
PRICE_USDT = 2
LIMIT = 40

exchange = ccxt.binance({'enableRateLimit': True})
SYMBOLS = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT', 'XRP/USDT', 'ADA/USDT']

DB_FILE = "users.json"

def get_users_count():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, 'r') as f: 
                return json.load(f).get("count", 0)
        except: return 0
    return 0

def increment_users_count():
    count = get_users_count() + 1
    with open(DB_FILE, 'w') as f: 
        json.dump({"count": count}, f)
    return count

def send_telegram_message(chat_id, text):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"[-] Ошибка сети: {e}")

def create_invoice(user_id, amount=PRICE_USDT):
    url = "https://pay.crypt.bot/api/createInvoice"
    headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
    payload = {"asset": "USDT", "amount": str(amount), "description": "Доступ в AI Crypto Premium", "payload": f"user_{user_id}"}
    try:
        res = requests.post(url, headers=headers, data=payload)
        if res.json().get("ok"): 
            return res.json()['result']['pay_url']
        else:
            print(f"[!] ОШИБКА CRYPTOBOT: {res.json()}")
            return None
    except Exception as e:
        print(f"[-] Ошибка CryptoBot: {e}")
        return None

def check_payments(user_id, chat_id):
    url = "https://pay.crypt.bot/api/getInvoices"
    headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
    try:
        res = requests.get(url, headers=headers, params={"status": "paid"}).json()
        for invoice in res.get("result", []):
            if invoice.get("payload") == f"user_{user_id}" and invoice.get("status") == "paid":
                send_telegram_message(chat_id, f"✅ <b>Оплата прошла!</b>\nТвоя ссылка в канал: {VIP_INVITE_LINK}")
                return True
    except: pass
    return False

def check_updates(last_update_id):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    try:
        res = requests.get(url, params={"offset": last_update_id + 1, "timeout": 5}).json()
        for update in res.get("result", []):
            last_update_id = update["update_id"]
            if "message" in update and "text" in update["message"]:
                text = update["message"]["text"]
                user_id = update["message"]["from"]["id"]
                chat_id = update["message"]["chat"]["id"]
                
                if text == "/start":
                    count = get_users_count()
                    if count < LIMIT:
                        increment_users_count()
                        send_telegram_message(chat_id, f"👋 Привет! Ты в числе первых 40 участников.\nТвой доступ в канал <b>БЕСПЛАТНО</b>:\n{VIP_INVITE_LINK}")
                    else:
                        send_telegram_message(chat_id, f"👋 Привет! Бесплатные места закончились.\nДля входа в канал нужно оплатить {PRICE_USDT} USDT. Напиши /buy чтобы получить счет.")
                elif text == "/buy":
                    if not check_payments(user_id, chat_id):
                        pay_url = create_invoice(user_id)
                        if pay_url:
                            send_telegram_message(chat_id, f"💳 <b>Счет на оплату:</b>\n{pay_url}\n\nПосле оплаты нажми /check.")
                elif text == "/check":
                    if not check_payments(user_id, chat_id):
                        send_telegram_message(chat_id, "❌ Оплата пока не найдена. Попробуй позже.")
    except Exception as e: pass
    return last_update_id

def fetch_data(symbol):
    try:
        ohlcv = exchange.fetch_ohlcv(symbol, '1m', limit=30)
        return pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    except: return None

def predict_movement(df):
    last_3 = df.tail(3)
    closes = last_3['close'].values
    volumes = last_3['volume'].values
    if closes[2] > closes[1] > closes[0] and volumes[2] > volumes[1]: return "UP"
    elif closes[2] < closes[1] < closes[0] and volumes[2] > volumes[1]: return "DOWN"
    return None

def main():
    print("[*] Бот запущен. Слежка за рынком...")
    print("[*] Отправляю тест в канал...")
    send_telegram_message(TELEGRAM_CHAT_ID, "ТЕСТ: Связь с каналом установлена.")
    last_update_id = 0
    last_prediction_time = 0

    while True:
        try:
            last_update_id = check_updates(last_update_id)
            current_time = time.time()
            
            if current_time - last_prediction_time >= 120:
                for symbol in SYMBOLS:
                    df = fetch_data(symbol)
                    if df is not None and len(df) >= 30:
                        prediction = predict_movement(df)
                        price = df['close'].iloc[-1]
                        
                        if prediction:
                            direction_ru = "ВВЕРХ 📈" if prediction == "UP" else "ВНИЗ 📉"
                            emoji = "🟢" if prediction == "UP" else "🔴"
                            
                            target_price = price * 1.005 if prediction == "UP" else price * 0.995
                            msg = (
                                f"{emoji} <b>СИГНАЛ НА {symbol}</b>\n\n"
                                f"⏳ <b>Тайминг:</b> 5 минут\n"
                                f"📊 <b>Направление:</b> {direction_ru}\n"
                                f"💵 <b>Вход:</b> {price:.4f}\n"
                                f"🎯 <b>Цель:</b> {target_price:.4f}\n"
                                f"🕒 {datetime.now().strftime('%H:%M')}"
                            )
                            send_telegram_message(TELEGRAM_CHAT_ID, msg)
                            print(f"[!] Прогноз: {symbol} {prediction}")
                            time.sleep(2)
                            
                last_prediction_time = current_time
            time.sleep(3)
        except Exception as e:
            print(f"Ошибка: {e}")
            time.sleep(10)

if __name__ == "__main__":
    main()
