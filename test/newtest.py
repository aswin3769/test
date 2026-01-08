from flask import Blueprint, request, jsonify, send_from_directory
import requests, os, smtplib, re, sqlite3
from email.mime.text import MIMEText
from urllib.parse import quote

bot_bp = Blueprint('bot', __name__)  # Create a Blueprint for the bot routes

# ---------------- CONFIG ----------------
API_KEY = "6ebda39f-1dc4-4343-8ce3-1fd58564eb35"
DEVICE_ID = "694a62d1eaf21e40b5e0a4bd"
UPLOAD_FOLDER = r"C:\Vscode\python\Python-file-upload-server-main-copy\uploads"  # Adjust path if needed
BASE_DOWNLOAD_URL = "https://e7da0473a9a9.ngrok-free.app/download"  # Update this to your ngrok URL for app.py (now the same app)

# Default Gmail credentials (used if user hasn't provided their own or if they're invalid)
GMAIL_USER = "flaskbot39@gmail.com"
GMAIL_PASS = "ulqpyfojvpyzyszy"


# Database setup (shared with app.py)
def get_db():
    conn = sqlite3.connect('users.db')  # Assumes users.db is in the same directory
    conn.row_factory = sqlite3.Row
    return conn


def init_processed_sms_table():
    with get_db() as conn:
        conn.execute("""
                     CREATE TABLE IF NOT EXISTS processed_sms
                     (
                         sms_id
                         TEXT
                         PRIMARY
                         KEY,
                         processed_at
                         TIMESTAMP
                         DEFAULT
                         CURRENT_TIMESTAMP
                     )
                     """)


init_processed_sms_table()  # Initialize the table on startup


# ---------------- UTILITIES ----------------
def send_sms(to_number, text):
    url = f"https://api.textbee.dev/api/v1/gateway/devices/{DEVICE_ID}/send-sms"
    headers = {"x-api-key": API_KEY, "Content-Type": "application/json"}
    for i in range(0, len(text), 150):
        requests.post(url, json={
            "recipients": [to_number],
            "message": text[i:i + 150]
        }, headers=headers)


def send_email(to_email, subject, body, user_email, user_app_pass, from_name="User"):
    # Basic email validation
    if not re.match(r"[^@]+@[^@]+\.[^@]+", to_email):
        raise ValueError("Invalid email format")

    try:
        msg = MIMEText(body)
        msg["From"] = f"{from_name} <{user_email}>"  # Updated to use dynamic from_name
        msg["To"] = to_email
        msg["Subject"] = subject

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(user_email, user_app_pass)
            server.send_message(msg)
    except Exception as e:
        print("❌ Email error:", e)
        raise ValueError(
            "Email does not exist or is invalid. Please check the address.")  # Re-raise with user-friendly message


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
@bot_bp.route("/textbee", methods=["POST"])
def textbee_webhook():
    data = request.get_json(silent=True)

    if not data or data.get("webhookEvent") != "MESSAGE_RECEIVED":
        return jsonify({"status": "ignored"}), 200

    sms_id = data.get("smsId")
    sender = data.get("sender")
    raw = data.get("message", "").strip()
    message = raw.lower()

    # Check if SMS is already processed (persistent in DB)
    with get_db() as conn:
        existing = conn.execute('SELECT 1 FROM processed_sms WHERE sms_id = ?', (sms_id,)).fetchone()
    if existing:
        print(f"DEBUG: Duplicate SMS ignored - ID: {sms_id}")
        return jsonify({"status": "duplicate"}), 200

    # Mark as processed immediately
    with get_db() as conn:
        conn.execute('INSERT INTO processed_sms (sms_id) VALUES (?)', (sms_id,))

    print(f"DEBUG: Processing new SMS - ID: {sms_id}, Sender: {sender}, Message: {raw}")

    recipient = f"+91{sender[-10:]}"
    user_dir = get_user_dir(sender)

    if not user_dir:
        send_sms(recipient, "❌ No folder found for your number")
        return jsonify({"status": "done"}), 200

    # Get user's email, app_password, and username from DB; use defaults if not set or empty
    mobile = sender[-10:]
    with get_db() as conn:
        user = conn.execute('SELECT email, app_password, username FROM users WHERE mobile = ?', (mobile,)).fetchone()

    # Debugging: Print what we fetched from DB
    print(f"DEBUG: Mobile: {mobile}, User from DB: {user}")

    # Use user's credentials only if they exist, are non-empty, and are strings
    user_email = user['email'] if user and user['email'] and isinstance(user['email'], str) and user[
        'email'].strip() else GMAIL_USER
    user_app_pass = user['app_password'] if user and user['app_password'] and isinstance(user['app_password'], str) and \
                                            user['app_password'].strip() else GMAIL_PASS
    from_name = user['username'] if user and user['username'] and isinstance(user['username'], str) and user[
        'username'].strip() and user_email != GMAIL_USER else ("Bot" if user_email == GMAIL_USER else "User")

    # Debugging: Print which credentials are selected
    print(
        f"DEBUG: Using email: {user_email}, app_pass: {'***' if user_app_pass != GMAIL_PASS else 'DEFAULT'}, from_name: {from_name}")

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
        try:
            send_email(email, "SMS Text", text, user_email, user_app_pass, from_name)
            send_sms(recipient, "✅ Text sent")
        except ValueError as e:
            send_sms(recipient, f"❌ {str(e)}")
        except Exception as e:
            print(f"DEBUG: Send text error for SMS {sms_id}: {e}")
            send_sms(recipient, "❌ Email send failed. Check credentials.")
        return jsonify({"status": "processed"}), 200

    # -------- SEND FILES --------
    elif message.startswith("send files"):
        m = re.search(r"send files (.+) to (.+@.+)", raw, re.I)
        if not m:
            send_sms(recipient, "❌ Format: send files file1,file2 to email")
            return jsonify({"status": "bad"}), 200

        names, email = m.groups()
        requested = [n.strip().lower().replace(".pdf", "") for n in names.split(",")]

        matched = [file_map[n] for n in requested if n in file_map]
        if not matched:
            send_sms(recipient, "❌ No matching files")
            return jsonify({"status": "done"}), 200

        body = "📂 Download link:\n\n"
        for f in matched:
            body += f"{clean_filename(f)}\n"
            body += f"{BASE_DOWNLOAD_URL}/{sender[-10:]}/{quote(f)}\n\n"

        try:
            send_email(email, "Your Files", body, user_email, user_app_pass, from_name)
            send_sms(recipient, "✅ File links sent")
        except ValueError as e:
            send_sms(recipient, f"❌ {str(e)}")
        except Exception as e:
            print(f"DEBUG: Send files error for SMS {sms_id}: {e}")
            send_sms(recipient, "❌ Email send failed. Check credentials.")
        return jsonify({"status": "processed"}), 200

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

        try:
            send_email(email, " ", body, user_email, user_app_pass, from_name)
            send_sms(recipient, "✅ Text & files sent ")
        except ValueError as e:
            send_sms(recipient, f"❌ {str(e)}")
        except Exception as e:
            print(f"DEBUG: Send text/file error for SMS {sms_id}: {e}")
            send_sms(recipient, "❌ Email send failed. Check credentials.")
        return jsonify({"status": "processed"}), 200

    else:
        send_sms(recipient, "❓ Unknown command")

    return jsonify({"status": "processed"}), 200


# ---------------- DOWNLOAD ----------------
@bot_bp.route("/download/<mobile>/<filename>")
def download(mobile, filename):
    return send_from_directory(
        os.path.join(UPLOAD_FOLDER, mobile),
        filename,
        as_attachment=True
    )