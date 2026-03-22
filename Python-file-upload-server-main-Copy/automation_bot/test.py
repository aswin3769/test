from flask import Flask, request, jsonify, send_from_directory
import requests, os, smtplib, re
from email.mime.text import MIMEText
from urllib.parse import quote

app = Flask(__name__)
processed_sms_ids = set()

# ---------------- CONFIG ----------------

API_KEY = "6ebda39f-1dc4-4343-8ce3-1fd58564eb35"
DEVICE_ID = "694a62d1eaf21e40b5e0a4bd"

UPLOAD_FOLDER = r"C:\Vscode\python\Python-file-upload-server-main\uploads"
BASE_DOWNLOAD_URL = ("https://4d0f-2401-4900-924b-4e8f-2c25-e27a-bd70-c826.ngrok-free.app/download"
                     )

GMAIL_USER = "flaskbot39@gmail.com"
GMAIL_PASS = "ulqpyfojvpyzyszy"

# ---------------- UTILITIES ----------------

def send_sms(to_number, text):
    url = f"https://api.textbee.dev/api/v1/gateway/devices/{DEVICE_ID}/send-sms"
    headers = {"x-api-key": API_KEY, "Content-Type": "application/json"}
    for i in range(0, len(text), 150):
        requests.post(url, json={
            "recipients": [to_number],
            "message": text[i:i+150]
        }, headers=headers)


def send_email(to_email, subject, body):
    try:
        msg = MIMEText(body)
        msg["From"] = f"Flask Bot <{GMAIL_USER}>"
        msg["To"] = to_email
        msg["Subject"] = subject

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_USER, GMAIL_PASS)
            server.send_message(msg)
    except Exception as e:
        print("❌ Email error:", e)


def clean_filename(filename):
    # 1766559371_Resume.pdf → Resume.pdf
    return filename.split("_", 1)[1] if "_" in filename else filename


def build_file_map(user_dir):
    """
    resume → 1766559371_Resume.pdf
    invoice → 1766559400_invoice.pdf
    """
    file_map = {}
    for f in os.listdir(user_dir):
        clean = clean_filename(f)
        key = os.path.splitext(clean)[0].lower()
        file_map[key] = f
    return file_map


def get_user_dir(sender):
    mobile = sender[-10:]
    path = os.path.join(UPLOAD_FOLDER, mobile)
    return path if os.path.exists(path) else None

# ---------------- WEBHOOK ----------------

@app.route("/textbee", methods=["POST"])
def textbee_webhook():
    data = request.get_json(silent=True)

    if not data or data.get("webhookEvent") != "MESSAGE_RECEIVED":
        return jsonify({"status": "ignored"}), 200

    sms_id = data.get("smsId")
    sender = data.get("sender")
    raw = data.get("message", "").strip()
    message = raw.lower()

    if sms_id in processed_sms_ids:
        return jsonify({"status": "duplicate"}), 200
    processed_sms_ids.add(sms_id)

    recipient = f"+91{sender[-10:]}"
    user_dir = get_user_dir(sender)

    if not user_dir:
        send_sms(recipient, "❌ No folder found for your number")
        return jsonify({"status": "done"}), 200

    file_map = build_file_map(user_dir)

    # -------- SHOW DIR --------
    if message == "show dir":
        if not file_map:
            send_sms(recipient, "📂 Your folder is empty")
        else:
            reply = "📁 Your files:\n\n"
            reply += "\n".join(clean_filename(f) for f in file_map.values())
            send_sms(recipient, reply)
        return jsonify({"status": "shown"}), 200

    # -------- SEND TEXT --------
    if message.startswith("send text") and not message.startswith("send text/file"):
        m = re.search(r"send text (.+) to (.+@.+)", raw, re.I)
        if not m:
            send_sms(recipient, "❌ Format: send text <msg> to email")
            return jsonify({"status": "bad"}), 200
        text, email = m.groups()
        send_email(email, "SMS Text", text)
        send_sms(recipient, "✅ Text sent")

    # -------- SEND FILES --------
    elif message.startswith("send files"):
        m = re.search(r"send files (.+) to (.+@.+)", raw, re.I)
        if not m:
            send_sms(recipient, "❌ Format: send files file1,file2 to email")
            return jsonify({"status": "bad"}), 200

        names, email = m.groups()
        requested = [n.strip().lower().replace(".pdf","") for n in names.split(",")]

        matched = [file_map[n] for n in requested if n in file_map]
        if not matched:
            send_sms(recipient, "❌ No matching files")
            return jsonify({"status": "done"}), 200

        body = "📂 Download link:\n\n"
        for f in matched:
            body += f"{clean_filename(f)}\n"
            body += f"{BASE_DOWNLOAD_URL}/{sender[-10:]}/{quote(f)}\n\n"

        send_email(email, "Your Files", body)
        send_sms(recipient, "✅ File links sent")

    # -------- SEND TEXT + FILE --------
    elif message.startswith("send text/file"):
        m = re.search(r"send text/file (.+?)\s*\|\s*(.+?)\s+to\s+(.+@.+)", raw, re.I)
        if not m:
            send_sms(recipient, "❌ Format: send text/file <msg> | files to email")
            return jsonify({"status": "bad"}), 200

        text, names, email = m.groups()
        requested = [n.strip().lower() for n in names.split(",")]

        matched = [file_map[n] for n in requested if n in file_map]
        if not matched:
            send_sms(recipient, "❌ No matching files")
            return jsonify({"status": "done"}), 200

        body = text + "\n\n📂 Files:\n"
        for f in matched:
            body += f"{clean_filename(f)}\n"
            body += f"{BASE_DOWNLOAD_URL}/{sender[-10:]}/{quote(f)}\n\n"

        send_email(email, " ", body)
        send_sms(recipient, "✅ Text & files sent ")

    else:
        send_sms(recipient, "❓ Unknown command")

    return jsonify({"status": "processed"}), 200

# ---------------- DOWNLOAD ----------------

@app.route("/download/<mobile>/<filename>")
def download(mobile, filename):
    return send_from_directory(
        os.path.join(UPLOAD_FOLDER, mobile),
        filename,
        as_attachment=True
    )

# ---------------- RUN ----------------

if __name__ == "__main__":
    app.run(port=5000)
