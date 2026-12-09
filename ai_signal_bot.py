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
VIP_INVITE_LINK = "https://t.me/+l0fLrP0uG9kzODgy" # ВСТАВЬ СВОЮ ССЫЛКУ!
CRYPTO_BOT_TOKEN = "696968:AAg5zDa0MEhauxupq3dxrobjabbS3O9odwf"
PRICE_USDT = 2
LIMIT = 40
DB_FILE = "users.json"

exchange = ccxt.bybit({'enableRateLimit': True})
SYMBOLS = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT', 'XRP/USDT', 'ADA/USDT']

def get_users_count():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, 'r') as f: return json.load(f).get("count", 0)
        except: return 0
    return 0

def increment_users_count():
    count = get_users_count() + 1
    with open(DB_FILE, 'w') as f: json.dump({"count": count}, f)

def send_telegram_message(chat_id, text):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    try:
        print(f"[*] Отправка в {chat_id}...")
        r = requests.post(url, json=payload, timeout=5) # Жесткий таймаут
        if r.status_code == 200:
            print("[+] Успешно отправлено!")
        else:
            print(f"[!] Ошибка ТГ: {r.text}")
    except Exception as e:
        print(f"[-] Ошибка сети при отправке: {e}")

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
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    try:
        res = requests.get(url, params={"offset": last_update_id + 1, "timeout": 5}, timeout=10).json()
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
    print("[*] Швейцарские часы запущены. Бот в сети.")
    send_telegram_message(TELEGRAM_CHAT_ID, "🚀 <b>ТЕСТ СВЯЗИ: Бот на сервере готов к работе.</b>")
    last_update_id = 0
    last_prediction_time = 0

    while True:
        try:
            last_update_id = check_updates(last_update_id)
            current_time = time.time()
            
            if current_time - last_prediction_time >= 120:
                print("[*] Сканирую рынок...")
                for symbol in SYMBOLS:
                    df = fetch_data(symbol)
                    if df is not None and len(df) >= 30:
                        prediction = predict_movement(df)
                        price = df['close'].iloc[-1]
                        
                        if prediction:
                            direction = "ВВЕРХ 📈" if prediction == "UP" else "ВНИЗ 📉"
                            emoji = "🟢" if prediction == "UP" else "🔴"
                            target = price * 1.005 if prediction == "UP" else price * 0.995
                            
                            msg = (f"{emoji} <b>СИГНАЛ НА {symbol}</b>\n\n"
                                   f"⏳ Тайминг: 5 минут\n"
                                   f"📊 Направление: {direction}\n"
                                   f"💵 Вход: {price:.4f}\n"
                                   f"🎯 Цель: {target:.4f}\n"
                                   f"🕒 {datetime.now().strftime('%H:%M')}")
                            
                            send_telegram_message(TELEGRAM_CHAT_ID, msg)
                            print(f"[!] Найден сигнал: {symbol} {prediction}")
                            time.sleep(2)
                            
                last_prediction_time = current_time
            time.sleep(3)
        except Exception as e:
            print(f"Ошибка в цикле: {e}")
            time.sleep(10)

if __name__ == "__main__":
    main()
