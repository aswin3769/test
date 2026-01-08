from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
import os
import sqlite3
import bcrypt
import random
from werkzeug.utils import secure_filename
from sms_sender import send_otp_sms
from newtest import bot_bp  # Import the blueprint from bot.py

app = Flask(__name__)
app.secret_key = "supersecretkey"
app.register_blueprint(bot_bp)  # Register it to merge routes

# ... (rest of your original app.py code remains unchanged)
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "users.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ---------------- DATABASE ---------------- #

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            mobile TEXT UNIQUE NOT NULL,
            email TEXT,
            app_password TEXT,
            is_verified INTEGER DEFAULT 0
        )
        """)

init_db()

# ---------------- LANDING ---------------- #

@app.route('/')
def landing():
    return render_template('landing.html')

# ---------------- REGISTER ---------------- #

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        mobile = request.form['mobile']
        email = request.form.get('email')
        app_password = request.form.get('app_password')

        if len(username) < 4:
            flash("Username must be at least 4 characters", "danger")
            return redirect(url_for('register'))

        if len(password) < 4:
            flash("Password must be at least 4 characters", "danger")
            return redirect(url_for('register'))

        if len(mobile) != 10 or not mobile.isdigit():
            flash("Mobile number must be exactly 10 digits", "danger")
            return redirect(url_for('register'))

        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        otp = str(random.randint(1000, 9999))
        send_otp_sms(mobile, otp)
        try:
            with get_db() as conn:
                conn.execute("""
                    INSERT INTO users (username, password, mobile, email, app_password)
                    VALUES (?, ?, ?, ?, ?)
                """, (username, hashed, mobile, email, app_password))

                user_id = conn.execute(
                    "SELECT id FROM users WHERE username=?",
                    (username,)
                ).fetchone()['id']

            session['register_otp'] = otp
            session['verify_user_id'] = user_id

            # TESTING ONLY
            print("REGISTER OTP:", otp)

            flash("OTP sent for verification", "success")
            return redirect(url_for('verify_register_otp'))

        except sqlite3.IntegrityError:
            flash("Username or mobile already exists", "danger")

    return render_template('register.html')

# ---------------- VERIFY OTP (REGISTER ONLY) ---------------- #

@app.route('/verify-register-otp', methods=['GET', 'POST'])
def verify_register_otp():
    if 'register_otp' not in session:
        return redirect(url_for('register'))

    if request.method == 'POST':
        if request.form['otp'] == session['register_otp']:
            with get_db() as conn:
                conn.execute(
                    "UPDATE users SET is_verified=1 WHERE id=?",
                    (session['verify_user_id'],)
                )

            session.pop('register_otp')
            session.pop('verify_user_id')

            session.clear()
            flash("Registration verified. Please login.", "success")
            return redirect(url_for('login'))

        flash("Invalid OTP", "danger")

    return render_template('verify_otp.html')

# ---------------- LOGIN ---------------- #

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        with get_db() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE username=?",
                (username,)
            ).fetchone()

        if not user:
            flash("Invalid username or password", "danger")
            return redirect(url_for('login'))

        if user['is_verified'] == 0:
            flash("Please verify OTP before login", "warning")
            return redirect(url_for('login'))

        if bcrypt.checkpw(password.encode(), user['password'].encode()):
            session['user_id'] = user['id']
            session['mobile'] = user['mobile']
            session['logged_in'] = True
            return redirect(url_for('upload'))

        flash("Invalid username or password", "danger")

    return render_template('login.html')

# ---------------- LOGOUT ---------------- #

@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully", "info")
    return redirect(url_for('login'))

# ---------------- UPLOAD ---------------- #

import zipfile
import shutil
import uuid

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    mobile = session['mobile']
    user_folder = os.path.join(UPLOAD_FOLDER, mobile)
    os.makedirs(user_folder, exist_ok=True)

    if request.method == 'POST':
        upload_type = request.form.get('upload_type')

        # ---------------- FILE UPLOAD ---------------- #
        if upload_type == 'files':
            files = request.files.getlist('files')

            if not files or files[0].filename == '':
                flash("No file selected", "danger")
                return redirect(url_for('upload'))

            for file in files:
                filename = secure_filename(file.filename)
                file.save(os.path.join(user_folder, filename))

            flash("Files uploaded successfully", "success")
            return redirect(url_for('files'))

        # ---------------- FOLDER UPLOAD ---------------- #
        if upload_type == 'folder':
            files = request.files.getlist('folder_files')

            if not files:
                flash("No folder selected", "danger")
                return redirect(url_for('upload'))

            temp_dir = os.path.join(user_folder, f"temp_{uuid.uuid4().hex}")
            os.makedirs(temp_dir, exist_ok=True)

            # Save folder structure
            for file in files:
                relative_path = file.filename
                full_path = os.path.join(temp_dir, relative_path)
                os.makedirs(os.path.dirname(full_path), exist_ok=True)
                file.save(full_path)

            folder_name = os.path.basename(files[0].filename.split('/')[0])
            zip_path = os.path.join(user_folder, f"{folder_name}.zip")

            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for root, _, filenames in os.walk(temp_dir):
                    for f in filenames:
                        abs_path = os.path.join(root, f)
                        arcname = os.path.relpath(abs_path, temp_dir)
                        zipf.write(abs_path, arcname)

            shutil.rmtree(temp_dir)

            flash("Folder uploaded & zipped successfully", "success")
            return redirect(url_for('files'))

    return render_template('upload.html')



# ---------------- FILES ---------------- #

@app.route('/files')
def files():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    mobile = session['mobile']
    user_folder = os.path.join(UPLOAD_FOLDER, mobile)
    files = os.listdir(user_folder) if os.path.exists(user_folder) else []

    return render_template('files.html', files=files)

# ---------------- DOWNLOAD ---------------- #

@app.route('/download/<filename>')
def download(filename):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    mobile = session['mobile']
    return send_from_directory(
        os.path.join(UPLOAD_FOLDER, mobile),
        filename,
        as_attachment=True
    )

# ---------------- DELETE ---------------- #

@app.route('/delete/<filename>')
def delete(filename):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    mobile = session['mobile']
    path = os.path.join(UPLOAD_FOLDER, mobile, filename)

    if os.path.exists(path):
        os.remove(path)
        flash("File deleted", "success")
    else:
        flash("File not found", "danger")

    return redirect(url_for('files'))

# ---------------- RUN ---------------- #

if __name__ == '__main__':
    app.run(debug=True)
