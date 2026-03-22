from flask import Flask, request, jsonify, send_from_directory
import requests, os, smtplib, re, sqlite3
from email.mime.text import MIMEText
from urllib.parse import quote

app = Flask(__name__)

# ---------------- CONFIG ----------------
API_KEY = "6ebda39f-1dc4-4343-8ce3-1fd58564eb35"
DEVICE_ID = "694a62d1eaf21e40b5e0a4bd"
UPLOAD_FOLDER = r"C:\Vscode\python\Python-file-upload-server-main\uploads"  # Adjust path if needed
BASE_DOWNLOAD_URL = "https://e7da0473a9a9.ngrok-free.app/download"
processed_sms_ids = set()

# Database setup (shared with app.py)
def get_db():
    conn = sqlite3.connect('users.db')  # Assumes users.db is in the same directory
    conn.row_factory = sqlite3.Row
    return conn

# ---------------- UTILITIES ----------------
def send_sms(to_number, text):
    url = f"https://api.textbee.dev/api/v1/gateway/devices/{DEVICE_ID}/send-sms"
    headers = {"x-api-key": API_KEY, "Content-Type": "application/json"}
    for i in range(0, len(text), 150):
        requests.post(url, json={
            "recipients": [to_number],
            "message": text[i:i+150]
        }, headers=headers)

def send_email(to_email, subject, body, user_email, user_app_pass):
    try:
        msg = MIMEText(body)
        msg["From"] = f"User <{user_email}>"
        msg["To"] = to_email
        msg["Subject"] = subject

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(user_email, user_app_pass)
            server.send_message(msg)
    except Exception as e:
        print("❌ Email error:", e)
        raise  # Re-raise to handle in webhook

def clean_filename(filename):
    return filename.split("_", 1)[1] if "_" in filename else filename

def build_file_map(user_dir):
    file_map = {}
    for f in os.listdir(user_dir):
        clean = os.path.splitext(clean_filename(f))[0].lower()
        file_map[clean] = f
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

    # Get user's email and app_password from DB
    with get_db() as conn:
        user = conn.execute('SELECT email, app_password FROM users WHERE mobile = ?', (sender[-10:],)).fetchone()
        user_email = user['email'] if user and user['email'] else None
        user_app_pass = user['app_password'] if user and user['app_password'] else None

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
        if not user_email or not user_app_pass:
            send_sms(recipient, "❌ Email not configured. Please register with email and app password.")
            return jsonify({"status": "error"}), 200
        m = re.search(r"send text (.+) to (.+@.+)", raw, re.I)
        if not m:
            send_sms(recipient, "❌ Format: send text <msg> to email")
            return jsonify({"status": "bad"}), 200
        text, email = m.groups()
        try:
            send_email(email, "SMS Text", text, user_email, user_app_pass)
            send_sms(recipient, "✅ Text sent")
        except:
            send_sms(recipient, "❌ Email send failed. Check credentials.")

    # -------- SEND FILES --------
    elif message.startswith("send files"):
        if not user_email or not user_app_pass:
            send_sms(recipient, "❌ Email not configured. Please register with email and app password.")
            return jsonify({"status": "error"}), 200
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

        try:
            send_email(email, "Your Files", body, user_email, user_app_pass)
            send_sms(recipient, "✅ File links sent")
        except:
            send_sms(recipient, "❌ Email send failed. Check credentials.")

    # -------- SEND TEXT + FILE --------
    elif message.startswith("send text/file"):
        if not user_email or not user_app_pass:
            send_sms(recipient, "❌ Email not configured. Please register with email and app password.")
            return jsonify({"status": "error"}), 200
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

        try:
            send_email(email, " ", body, user_email, user_app_pass)
            send_sms(recipient, "✅ Text & files sent ")
        except:
            send_sms(recipient, "❌ Email send failed. Check credentials.")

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
    app.run(port=5000)  # Or a different port if app.py is on 5000