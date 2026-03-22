from flask import Flask, request, jsonify
import requests
import os

app = Flask(__name__)
processed_sms_ids = set()

API_KEY = '6ebda39f-1dc4-4343-8ce3-1fd58564eb35'
DEVICE_ID = '694a62d1eaf21e40b5e0a4bd'

UPLOAD_FOLDER = r"C:\Vscode\python\Python-file-upload-server-main\uploads"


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


def get_user_files(sender):
    mobile = sender[-10:]  # last 10 digits
    user_dir = os.path.join(UPLOAD_FOLDER, mobile)

    if not os.path.exists(user_dir):
        return None

    return [
        f for f in os.listdir(user_dir)
        if os.path.isfile(os.path.join(user_dir, f))
    ]


@app.route("/textbee", methods=["POST"])
def textbee_webhook():
    data = request.get_json(silent=True)

    if not data:
        return jsonify({"error": "No JSON"}), 400

    if data.get("webhookEvent") != "MESSAGE_RECEIVED":
        return jsonify({"status": "ignored"}), 200

    sms_id = data.get("smsId")
    message = data.get("message", "").strip().lower()
    sender = data.get("sender")

    if not sms_id or not sender:
        return jsonify({"error": "smsId or sender missing"}), 400

    if sms_id in processed_sms_ids:
        return jsonify({"status": "duplicate"}), 200

    processed_sms_ids.add(sms_id)

    print("📩 New SMS received")
    print("From:", sender)
    print("Message:", message)

    recipient_number = f"+91{sender[-10:]}"

    # 🔹 SEND COMMAND
    if message == "send":
        send_sms(recipient_number, "hellon")

    # 🔹 SHOW DIR COMMAND
    elif message == "show dir":
        files = get_user_files(sender)

        if files is None:
            send_sms(recipient_number, "❌ No folder found for your number")
        elif not files:
            send_sms(recipient_number, "📂 Your folder is empty")
        else:
            reply = "📂 Your files:\n"
            for i, f in enumerate(files, 1):
                reply += f"{i}. {f}\n"

            # SMS safety limit
            if len(reply) > 150:
                reply = reply[:150] + "..."

            send_sms(recipient_number, reply)

    return jsonify({"status": "processed"}), 200


if __name__ == "__main__":
    app.run(port=5000)
