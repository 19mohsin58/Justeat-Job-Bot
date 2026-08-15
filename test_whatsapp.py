import json
import urllib.request
import urllib.parse
import sys

def send_telegram_message(token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": text}).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=payload,
        headers={'Content-Type': 'application/json'},
        method='POST'
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            status = response.status
            return status == 200
    except Exception as e:
        print(f"[Telegram] Failed to send message: {e}")
        return False

def send_callmebot(phone, apikey, text, make_call=False):
    encoded_text = urllib.parse.quote(text)
    if not make_call:
        url = f"https://api.callmebot.com/whatsapp.php?phone={phone}&text={encoded_text}&apikey={apikey}"
    else:
        url = f"https://api.callmebot.com/start.php?user={phone}&text={encoded_text}&lang=en"
    
    print(f"[*] Sending request to: {url}")
    req = urllib.request.Request(url, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            status = response.status
            body = response.read().decode('utf-8')
            print(f"[CallMeBot] Status: {status}")
            if "not authorized" in body.lower():
                print(f"[CallMeBot] Warning from response: User not authorized.")
            return status == 200
    except Exception as e:
        print(f"[CallMeBot] Failed to send: {e}")
        return False

def main():
    try:
        with open("config.json", "r") as f:
            config = json.load(f)
    except Exception as e:
        print(f"[-] Could not load config.json: {e}")
        sys.exit(1)

    print("=== TESTING NOTIFICATIONS ===")

    # 1. Test Telegram
    tel_cfg = config.get("notifications", {}).get("telegram", {})
    if tel_cfg.get("enabled"):
        print(f"\n[*] Sending test Telegram message...")
        tel_success = send_telegram_message(
            tel_cfg.get("bot_token"),
            tel_cfg.get("chat_id"),
            "Hello! This is a test message from your Just Eat Monitor script on Telegram. It works instantly!"
        )
        if tel_success:
            print("[+] Telegram message sent successfully (check your bot chat)!")
        else:
            print("[-] Telegram message failed. Please check your bot token, chat ID, or make sure you have clicked '/start' on your bot first.")
    else:
        print("\n[-] Telegram is disabled in config.json.")

    # 2. Test WhatsApp / CallMeBot
    wa_cfg = config.get("notifications", {}).get("whatsapp_callmebot", {})
    if wa_cfg.get("enabled"):
        phone = wa_cfg.get("phone")
        apikey = wa_cfg.get("apikey")

        if not phone or "YOUR_CALLMEBOT_API_KEY" in apikey or not apikey:
            print(f"\n[-] Please configure your actual phone number and apikey in config.json first.")
            print(f"    Current phone in config: {phone}")
            print(f"    Current apikey in config: {apikey}")
        else:
            test_msg = "Hello! This is a test message from your Just Eat Monitor script. It works!"
            print(f"\n[*] Sending test WhatsApp message to {phone}...")
            success = send_callmebot(phone, apikey, test_msg, make_call=False)
            if success:
                print("[+] Test WhatsApp message sent successfully!")
            
            # Test voice call if enabled
            if wa_cfg.get("call_enabled"):
                print("[*] Waiting 5 seconds before testing the voice call...")
                import time
                time.sleep(5)
                call_text = "Test call from your Just Eat Monitor script."
                call_phone = wa_cfg.get("call_phone", phone)
                print(f"[*] Triggering test voice call to {call_phone} on Telegram...")
                send_callmebot(call_phone, apikey, call_text, make_call=True)
    else:
        print("\n[-] WhatsApp CallMeBot is disabled in config.json.")

if __name__ == "__main__":
    main()
