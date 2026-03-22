from flask import Flask, request, jsonify
import requests

app = Flask(__name__)
processed_sms_ids = set()

API_KEY = '6ebda39f-1dc4-4343-8ce3-1fd58564eb35'
DEVICE_ID = '694a62d1eaf21e40b5e0a4bd'

def send_sms(to_number, text):
    url = f"https://api.textbee.dev/api/v1/gateway/devices/{DEVICE_ID}/send-sms"
    payload = {
        "recipients": [to_number],
        "message": text
    }
    headers = {
        "x-api-key": API_KEY,
        "Content-Type": "application/json"
    }

    response = requests.post(url, json=payload, headers=headers)


    if response.status_code in [200, 201]:
        print(f"📤 Replied to {to_number}: {text}")
    else:
        print(f"❌ Failed to send SMS: {response.status_code}, {response.text}")

@app.route("/textbee", methods=["POST"])
def textbee_webhook():
    data = request.get_json(silent=True)

    if not data:
        return jsonify({"error": "No JSON"}), 400

    event = data.get("webhookEvent")

    if event != "MESSAGE_RECEIVED":
        return jsonify({"status": "ignored"}), 200

    sms_id = data.get("smsId")
    message = data.get("message", "")
    sender = data.get("sender")

    if not sms_id or not sender:
        return jsonify({"error": "smsId or sender missing"}), 400


    if sms_id in processed_sms_ids:
        return jsonify({"status": "duplicate"}), 200

    processed_sms_ids.add(sms_id)

    print("📩 New SMS received")
    print("From:", sender)
    print("Message:", message)

    if "send" in message.lower():
        print("✅ SUCCESS")
        recipient_number = sender[-10:]
        recipient_number = f"+91{recipient_number}"
        send_sms(recipient_number, "nandi")

    return jsonify({"status": "processed"}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)