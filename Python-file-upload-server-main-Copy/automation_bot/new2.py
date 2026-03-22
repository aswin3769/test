# webhook_test.py
from flask import Flask, request, jsonify
from android_sms_gateway import client, domain

app = Flask(__name__)

# --- CONFIG ---
LOGIN = "LBJQAK"
PASSWORD = "oky8vul0zf1rvu"

# --- SEND SMS ---
def send_sms(to, text):
    msg = domain.Message(
        phone_numbers=[to],
        text_message=domain.TextMessage(text=text),
    )
    with client.APIClient(LOGIN, PASSWORD) as c:
        c.send(msg)

# --- WEBHOOK ---
@app.route("/sms", methods=["POST"])
def sms_webhook():
    data = request.get_json(silent=True)
    print("📩 Webhook received:", data)

    if not data:
        return jsonify({"status": "no data"}), 200

    sender = data.get("from")
    message = data.get("message", "").strip()

    if not sender:
        return jsonify({"status": "ignored"}), 200

    # ---- TEST LOGIC ----
    if message.lower() == "hi":
        send_sms(sender, "👋 Hello! Webhook working.")
    else:
        send_sms(sender, f"📩 You said: {message}")

    return jsonify({"status": "ok"}), 200

if __name__ == "__main__":
    app.run(port=5000)
