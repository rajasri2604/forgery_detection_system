from flask import Flask, render_template, request, redirect, url_for, session, flash
import os
import sqlite3
import hashlib
import smtplib
import shutil
import re
from datetime import datetime
from email.mime.text import MIMEText
import torch
from torchvision import transforms
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from models.siamese_model import SiameseNetwork, compute_distance

try:
    from PIL import Image
except ImportError:
    Image = None

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

try:
    from pdf2image import convert_from_path
except ImportError:
    convert_from_path = None

try:
    import pytesseract
except ImportError:
    pytesseract = None

try:
    from config import EMAIL_ADDRESS as CONFIG_EMAIL_ADDRESS, EMAIL_PASSWORD as CONFIG_EMAIL_PASSWORD
except ImportError:
    CONFIG_EMAIL_ADDRESS = ""
    CONFIG_EMAIL_PASSWORD = ""

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-change-me")

UPLOAD_FOLDER = "uploads"
DATABASE = "database.db"
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
EMAIL_ADDRESS = "rajasrirk2611@gmail.com"
EMAIL_PASSWORD = "avrqmauedeqzpifx"
ADMIN_EMAIL = "rajasrirk2611@gmail.com"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "pdf"}
SIAMESE_THRESHOLD = float(os.getenv("SIAMESE_THRESHOLD", "0.75"))
SIAMESE_WEIGHTS = os.getenv("SIAMESE_WEIGHTS", "")
SIAMESE_ENABLED = os.getenv("SIAMESE_ENABLED", "1") == "1"
OCR_ENABLED = os.getenv("OCR_ENABLED", "1") == "1"
DHASH_MAX_DISTANCE = int(os.getenv("DHASH_MAX_DISTANCE", "12"))

_siamese_model = None
_siamese_model_error = None
_ocr_error_logged = False

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)


def get_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_column(conn, table_name, column_name, definition):
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = [row[1] for row in cursor.fetchall()]
    if column_name not in columns:
        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS certificates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_name TEXT NOT NULL,
            reg_no TEXT NOT NULL,
            email TEXT NOT NULL,
            file_hash TEXT NOT NULL,
            normalized_hash TEXT,
            uploaded_by INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'staff',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            actor_user_id INTEGER,
            target_email TEXT,
            details TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(actor_user_id) REFERENCES users(id)
        )
        """
    )

    ensure_column(conn, "users", "role", "TEXT NOT NULL DEFAULT 'staff'")
    ensure_column(conn, "users", "is_active", "INTEGER NOT NULL DEFAULT 1")
    ensure_column(conn, "users", "created_at", "TEXT")
    ensure_column(conn, "certificates", "normalized_hash", "TEXT")
    ensure_column(conn, "certificates", "uploaded_by", "INTEGER")
    ensure_column(conn, "certificates", "created_at", "TEXT")
    ensure_column(conn, "certificates", "file_path", "TEXT")
    ensure_column(conn, "certificates", "compare_image_path", "TEXT")
    ensure_column(conn, "certificates", "ocr_text", "TEXT")
    ensure_column(conn, "certificates", "dhash", "TEXT")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_cert_file_hash ON certificates(file_hash)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_cert_normalized_hash ON certificates(normalized_hash)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_logs(created_at)")

    conn.commit()
    conn.close()


init_db()


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def generate_hash(file_path):
    hasher = hashlib.sha256()
    with open(file_path, "rb") as file_obj:
        while chunk := file_obj.read(4096):
            hasher.update(chunk)
    return hasher.hexdigest()


def generate_normalized_hash(file_path):
    extension = file_path.rsplit(".", 1)[-1].lower()

    if Image and extension in {"png", "jpg", "jpeg"}:
        try:
            with Image.open(file_path) as image:
                resized = image.convert("L").resize((32, 32))
                return hashlib.sha256(resized.tobytes()).hexdigest()
        except Exception:
            pass

    with open(file_path, "rb") as file_obj:
        file_bytes = file_obj.read()

    if extension == "pdf":
        normalized = b"".join(file_bytes.split())
        return hashlib.sha256(normalized).hexdigest()

    return hashlib.sha256(file_bytes).hexdigest()


def is_image_path(file_path):
    return file_path.lower().endswith((".png", ".jpg", ".jpeg"))


def is_pdf_path(file_path):
    return file_path.lower().endswith(".pdf")


def render_pdf_to_image(pdf_path, output_path):
    if fitz:
        doc = fitz.open(pdf_path)
        try:
            if len(doc) == 0:
                return False
            page = doc.load_page(0)
            pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0))
            pix.save(output_path)
            return True
        finally:
            doc.close()

    if convert_from_path:
        pages = convert_from_path(pdf_path, first_page=1, last_page=1)
        if not pages:
            return False
        pages[0].save(output_path, "PNG")
        return True

    return False


def prepare_compare_image(file_path, keep_generated=False, prefix="cmp"):
    if is_image_path(file_path):
        return file_path, False

    if not is_pdf_path(file_path):
        return None, False

    output_name = f"{prefix}_{int(datetime.utcnow().timestamp())}_{os.path.basename(file_path)}.png"
    output_path = os.path.join(UPLOAD_FOLDER, secure_filename(output_name))

    if not render_pdf_to_image(file_path, output_path):
        return None, False

    return output_path, True


def extract_ocr_text(image_path):
    global _ocr_error_logged

    if not OCR_ENABLED or not pytesseract or not Image:
        return ""

    try:
        with Image.open(image_path) as image:
            text = pytesseract.image_to_string(image)
        return text.strip()
    except Exception as error:
        if not _ocr_error_logged:
            error_message = str(error).lower()
            if "tesseract is not installed" in error_message:
                print("OCR disabled: Tesseract is not installed or not in PATH.")
            else:
                print("OCR error:", error)
            _ocr_error_logged = True
        return ""


def normalize_text(value):
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def compute_dhash_hex(image_path, hash_size=16):
    if not Image:
        return ""

    try:
        with Image.open(image_path) as image:
            gray = image.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
            pixels = list(gray.getdata())

        bits = []
        row_width = hash_size + 1
        for row in range(hash_size):
            row_offset = row * row_width
            for col in range(hash_size):
                left = pixels[row_offset + col]
                right = pixels[row_offset + col + 1]
                bits.append(1 if left > right else 0)

        bit_string = "".join(str(bit) for bit in bits)
        return f"{int(bit_string, 2):0{hash_size * hash_size // 4}x}"
    except Exception as error:
        print("dHash error:", error)
        return ""


def dhash_distance(hash_a, hash_b):
    if not hash_a or not hash_b:
        return None

    try:
        xor_value = int(hash_a, 16) ^ int(hash_b, 16)
        return xor_value.bit_count()
    except Exception:
        return None


def ocr_record_score(ocr_text, student_name, reg_no):
    if not ocr_text:
        return 0.0

    ocr_norm = normalize_text(ocr_text)
    name_norm = normalize_text(student_name)
    reg_norm = normalize_text(reg_no)

    score = 0.0
    if reg_norm and reg_norm in ocr_norm:
        score += 0.7
    if name_norm and name_norm in ocr_norm:
        score += 0.3

    return min(score, 1.0)


def cleanup_file(file_path):
    if file_path and os.path.exists(file_path):
        os.remove(file_path)


def get_siamese_model():
    global _siamese_model, _siamese_model_error

    if not SIAMESE_ENABLED:
        return None

    if _siamese_model is not None:
        return _siamese_model

    if _siamese_model_error is not None:
        return None

    try:
        model = SiameseNetwork(pretrained=True)
        if SIAMESE_WEIGHTS and os.path.exists(SIAMESE_WEIGHTS):
            state = torch.load(SIAMESE_WEIGHTS, map_location="cpu")
            if isinstance(state, dict) and "state_dict" in state:
                state = state["state_dict"]
            model.load_state_dict(state, strict=False)

        model.eval()
        _siamese_model = model
        return _siamese_model
    except Exception as error:
        _siamese_model_error = str(error)
        print("Siamese model unavailable:", error)
        return None


def siamese_similarity_score(file_path_1, file_path_2):
    if not Image:
        return None

    if not is_image_path(file_path_1) or not is_image_path(file_path_2):
        return None

    model = get_siamese_model()
    if model is None:
        return None

    transform = transforms.Compose(
        [
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225],
            ),
        ]
    )

    try:
        with Image.open(file_path_1) as image_1, Image.open(file_path_2) as image_2:
            tensor_1 = transform(image_1.convert("RGB")).unsqueeze(0)
            tensor_2 = transform(image_2.convert("RGB")).unsqueeze(0)

        with torch.no_grad():
            out_1, out_2 = model(tensor_1, tensor_2)
            distance = compute_distance(out_1, out_2).item()

        return 1.0 / (1.0 + distance)
    except Exception as error:
        print("Siamese similarity error:", error)
        return None


def send_email(subject, body, receiver_email):
    if not EMAIL_ADDRESS or not EMAIL_PASSWORD:
        print("Email skipped: SMTP_EMAIL/SMTP_PASSWORD not configured.")
        return

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = EMAIL_ADDRESS
    msg["To"] = receiver_email

    try:
        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT)
        server.starttls()
        server.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
        server.sendmail(EMAIL_ADDRESS, receiver_email, msg.as_string())
        server.quit()
    except Exception as error:
        print("Email error:", error)


def send_email_alert(receiver_email, student_name, status):
    if status == "Genuine":
        send_email(
            "Certificate Verification Success",
            f"Hello {student_name}, your certificate was verified as genuine.",
            receiver_email,
        )
    elif status == "Duplicate":
        send_email(
            "Duplicate Certificate Upload Attempt",
            (
                f"Hello {student_name}, someone attempted to upload a certificate "
                "already registered to you. Contact administration if this was not you."
            ),
            receiver_email,
        )
    else:
        send_email(
            "Certificate Forgery Alert",
            f"Forgery or suspicious upload detected for {student_name}'s certificate.",
            receiver_email,
        )


def verify_password(stored_hash, incoming_password):
    # Backward compatibility for old SHA256-only accounts.
    if ":" not in stored_hash and len(stored_hash) == 64:
        return stored_hash == hashlib.sha256(incoming_password.encode("utf-8")).hexdigest()
    return check_password_hash(stored_hash, incoming_password)


def log_event(event_type, target_email="", details=""):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO audit_logs (event_type, actor_user_id, target_email, details, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            event_type,
            session.get("user_id"),
            target_email,
            details,
            datetime.utcnow().isoformat(timespec="seconds"),
        ),
    )
    conn.commit()
    conn.close()


def require_login():
    if "user_id" not in session:
        flash("Please log in to continue.", "error")
        return redirect(url_for("login"))
    return None


def require_roles(*roles):
    guard = require_login()
    if guard:
        return guard

    if session.get("role") not in roles:
        flash("You do not have permission for this page.", "error")
        return redirect(url_for("dashboard"))

    return None


def require_admin():
    guard = require_login()
    if guard:
        return guard

    if session.get("role") != "admin":
        flash("Admin access required.", "error")
        return redirect(url_for("dashboard"))

    return None


def require_student():
    guard = require_login()
    if guard:
        return guard

    if session.get("role") != "student":
        flash("This page is for student accounts only.", "error")
        return redirect(url_for("dashboard"))

    return None


@app.route("/")
def home():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    return render_template("home.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        full_name = request.form["full_name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]
        role = request.form.get("role", "staff")

        if role not in {"staff", "student"}:
            role = "staff"
        if ADMIN_EMAIL and email == ADMIN_EMAIL:
            role = "admin"

        if not full_name or not email or not password:
            flash("All fields are required.", "error")
            return render_template("signup.html")

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("signup.html")

        if len(password) < 8:
            flash("Password must be at least 8 characters.", "error")
            return render_template("signup.html")

        conn = get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (full_name, email, generate_password_hash(password), role, datetime.utcnow().isoformat(timespec="seconds")),
            )
            conn.commit()
            flash("Signup successful. Please log in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Email is already registered.", "error")
            return render_template("signup.html")
        finally:
            conn.close()

    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, full_name, password_hash, role, is_active FROM users WHERE email = ?",
            (email,),
        )
        user = cursor.fetchone()
        conn.close()

        if not user or not verify_password(user["password_hash"], password):
            flash("Invalid email or password.", "error")
            return render_template("login.html")
        if int(user["is_active"] or 0) != 1:
            flash("Your account is disabled. Contact admin.", "error")
            return render_template("login.html")

        if ":" not in user["password_hash"] and len(user["password_hash"]) == 64:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(password), user["id"]),
            )
            conn.commit()
            conn.close()

        session["user_id"] = user["id"]
        session["user_name"] = user["full_name"]
        session["user_email"] = email
        session["role"] = user["role"]

        log_event("LOGIN", target_email=email, details="User logged in")

        flash("Login successful.", "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    if session.get("user_id"):
        log_event("LOGOUT", target_email="", details="User logged out")
    session.clear()
    flash("Logged out successfully.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard")
def dashboard():
    guard = require_login()
    if guard:
        return guard

    conn = get_connection()
    cursor = conn.cursor()

    if session.get("role") == "student":
        cursor.execute(
            "SELECT COUNT(*) AS count FROM certificates WHERE email = ?",
            (session.get("user_email", ""),),
        )
        certificate_count = cursor.fetchone()["count"]
        user_count = 1
        cursor.execute(
            """
            SELECT COUNT(*) AS count
            FROM audit_logs
            WHERE actor_user_id = ?
            """,
            (session.get("user_id"),),
        )
        alert_count = cursor.fetchone()["count"]
    else:
        cursor.execute("SELECT COUNT(*) AS count FROM certificates")
        certificate_count = cursor.fetchone()["count"]
        cursor.execute("SELECT COUNT(*) AS count FROM users")
        user_count = cursor.fetchone()["count"]
        cursor.execute(
            """
            SELECT COUNT(*) AS count
            FROM audit_logs
            WHERE event_type IN ('DUPLICATE_UPLOAD', 'POSSIBLE_DUPLICATE_UPLOAD', 'FORGERY_VERIFICATION')
            """
        )
        alert_count = cursor.fetchone()["count"]

    if session.get("role") == "admin":
        cursor.execute(
            """
            SELECT a.event_type, a.details, a.created_at, COALESCE(u.full_name, 'System') AS actor
            FROM audit_logs a
            LEFT JOIN users u ON a.actor_user_id = u.id
            ORDER BY a.id DESC
            LIMIT 12
            """
        )
    else:
        cursor.execute(
            """
            SELECT a.event_type, a.details, a.created_at, COALESCE(u.full_name, 'System') AS actor
            FROM audit_logs a
            LEFT JOIN users u ON a.actor_user_id = u.id
            WHERE a.actor_user_id = ?
            ORDER BY a.id DESC
            LIMIT 12
            """,
            (session.get("user_id"),),
        )

    recent_logs = cursor.fetchall()
    conn.close()

    return render_template(
        "dashboard.html",
        certificate_count=certificate_count,
        user_count=user_count,
        alert_count=alert_count,
        recent_logs=recent_logs,
    )


@app.route("/admin/users", methods=["GET", "POST"])
def admin_users():
    guard = require_admin()
    if guard:
        return guard

    if request.method == "POST":
        action = request.form.get("action", "").strip()
        user_id = request.form.get("user_id", "").strip()

        if not user_id.isdigit():
            flash("Invalid user selection.", "error")
            return redirect(url_for("admin_users"))

        target_id = int(user_id)
        if target_id == session.get("user_id"):
            flash("You cannot modify your own admin account here.", "error")
            return redirect(url_for("admin_users"))

        conn = get_connection()
        cursor = conn.cursor()

        if action == "toggle_active":
            cursor.execute("SELECT is_active FROM users WHERE id = ?", (target_id,))
            row = cursor.fetchone()
            if row is None:
                conn.close()
                flash("User not found.", "error")
                return redirect(url_for("admin_users"))
            new_state = 0 if int(row["is_active"] or 0) == 1 else 1
            cursor.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_state, target_id))
            conn.commit()
            conn.close()
            state_label = "enabled" if new_state == 1 else "disabled"
            log_event("ADMIN_USER_STATUS_UPDATE", details=f"Admin set user {target_id} to {state_label}")
            flash(f"User {state_label} successfully.", "success")
            return redirect(url_for("admin_users"))

        if action == "set_role":
            new_role = request.form.get("new_role", "").strip()
            if new_role not in {"student", "staff", "admin"}:
                conn.close()
                flash("Invalid role.", "error")
                return redirect(url_for("admin_users"))
            cursor.execute("UPDATE users SET role = ? WHERE id = ?", (new_role, target_id))
            conn.commit()
            conn.close()
            log_event("ADMIN_ROLE_UPDATE", details=f"Admin set user {target_id} role to {new_role}")
            flash("User role updated.", "success")
            return redirect(url_for("admin_users"))

        conn.close()
        flash("Unsupported action.", "error")
        return redirect(url_for("admin_users"))

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, full_name, email, role, is_active, created_at
        FROM users
        ORDER BY id DESC
        """
    )
    rows = cursor.fetchall()
    conn.close()
    return render_template("admin_users.html", users=rows)


@app.route("/admin/certificates", methods=["GET", "POST"])
def admin_certificates():
    guard = require_admin()
    if guard:
        return guard

    if request.method == "POST":
        cert_id = request.form.get("certificate_id", "").strip()
        if not cert_id.isdigit():
            flash("Invalid certificate selection.", "error")
            return redirect(url_for("admin_certificates"))

        target_id = int(cert_id)
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT file_path, compare_image_path FROM certificates WHERE id = ?",
            (target_id,),
        )
        row = cursor.fetchone()
        if row is None:
            conn.close()
            flash("Certificate not found.", "error")
            return redirect(url_for("admin_certificates"))

        file_path = row["file_path"]
        compare_image_path = row["compare_image_path"]
        cursor.execute("DELETE FROM certificates WHERE id = ?", (target_id,))
        conn.commit()
        conn.close()

        cleanup_file(file_path)
        if compare_image_path and compare_image_path != file_path:
            cleanup_file(compare_image_path)

        log_event("ADMIN_CERTIFICATE_DELETE", details=f"Admin deleted certificate {target_id}")
        flash("Certificate deleted.", "success")
        return redirect(url_for("admin_certificates"))

    query = request.args.get("q", "").strip()
    conn = get_connection()
    cursor = conn.cursor()
    if query:
        pattern = f"%{query}%"
        cursor.execute(
            """
            SELECT id, student_name, reg_no, email, created_at
            FROM certificates
            WHERE student_name LIKE ? OR reg_no LIKE ? OR email LIKE ?
            ORDER BY id DESC
            """,
            (pattern, pattern, pattern),
        )
    else:
        cursor.execute(
            """
            SELECT id, student_name, reg_no, email, created_at
            FROM certificates
            ORDER BY id DESC
            """
        )
    rows = cursor.fetchall()
    conn.close()
    return render_template("admin_certificates.html", certificates=rows, query=query)


@app.route("/student/certificates")
def student_certificates():
    guard = require_student()
    if guard:
        return guard

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT student_name, reg_no, created_at
        FROM certificates
        WHERE email = ?
        ORDER BY id DESC
        """,
        (session.get("user_email", ""),),
    )
    rows = cursor.fetchall()
    conn.close()

    return render_template("student_certificates.html", certificates=rows)


@app.route("/student/verify", methods=["GET", "POST"])
def student_verify():
    guard = require_student()
    if guard:
        return guard

    if request.method == "POST":
        file = request.files.get("certificate")

        if not file or not file.filename:
            flash("Please choose a certificate file.", "error")
            return redirect(url_for("student_verify"))

        if not allowed_file(file.filename):
            flash("Only PNG, JPG, JPEG, and PDF files are allowed.", "error")
            return redirect(url_for("student_verify"))

        safe_name = secure_filename(file.filename)
        temp_path = os.path.join(UPLOAD_FOLDER, f"student_{int(datetime.utcnow().timestamp())}_{safe_name}")
        file.save(temp_path)

        compare_image_path, generated_compare_image = prepare_compare_image(
            temp_path, keep_generated=False, prefix="cmp_student_verify"
        )
        if not compare_image_path:
            cleanup_file(temp_path)
            flash("Unable to process this file for verification. Install PDF image support.", "error")
            return redirect(url_for("student_verify"))

        file_hash = generate_hash(temp_path)
        normalized_hash = generate_normalized_hash(compare_image_path)
        dhash = compute_dhash_hex(compare_image_path)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT student_name, reg_no, file_hash
            FROM certificates
            WHERE email = ? AND (file_hash = ? OR normalized_hash = ?)
            LIMIT 1
            """,
            (session.get("user_email", ""), file_hash, normalized_hash),
        )
        result = cursor.fetchone()
        conn.close()
        cleanup_file(temp_path)
        if generated_compare_image:
            cleanup_file(compare_image_path)
        if result:
            match_type = "Exact" if result["file_hash"] == file_hash else "Normalized"
            log_event(
                "STUDENT_SELF_VERIFY_SUCCESS",
                target_email=session.get("user_email", ""),
                details=f"Student self verification passed ({match_type} match)",
            )
            return render_template(
                "result.html",
                status="Genuine",
                student_name=result["student_name"],
                reg_no=result["reg_no"],
                match_type=match_type,
            )

        if dhash:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT student_name, reg_no, dhash
                FROM certificates
                WHERE email = ? AND dhash IS NOT NULL AND dhash != ''
                """,
                (session.get("user_email", ""),),
            )
            candidates = cursor.fetchall()
            conn.close()

            best = None
            best_distance = None
            for candidate in candidates:
                distance = dhash_distance(dhash, candidate["dhash"])
                if distance is None:
                    continue
                if best_distance is None or distance < best_distance:
                    best_distance = distance
                    best = candidate

            if best and best_distance is not None and best_distance <= DHASH_MAX_DISTANCE:
                score = 1.0 - (best_distance / 256.0)
                log_event(
                    "STUDENT_SELF_VERIFY_SUCCESS",
                    target_email=session.get("user_email", ""),
                    details=f"Student self verification passed (dHash distance={best_distance})",
                )
                return render_template(
                    "result.html",
                    status="Genuine",
                    student_name=best["student_name"],
                    reg_no=best["reg_no"],
                    match_type="dHash",
                    similarity_score=round(score, 3),
                )

        log_event(
            "STUDENT_SELF_VERIFY_FAILED",
            target_email=session.get("user_email", ""),
            details="Student self verification failed (no match)",
        )
        flash("No matching certificate found under your account.", "error")
        return redirect(url_for("student_verify"))

    return render_template("student_verify.html")


@app.route("/upload", methods=["GET", "POST"])
def upload():
    guard = require_roles("admin", "staff")
    if guard:
        return guard

    if request.method == "POST":
        student_name = request.form["student_name"].strip()
        reg_no = request.form["reg_no"].strip()
        email = request.form["email"].strip().lower()
        file = request.files.get("certificate")

        if not file or not file.filename:
            flash("Please choose a certificate file.", "error")
            return redirect(url_for("upload"))

        if not allowed_file(file.filename):
            flash("Only PNG, JPG, JPEG, and PDF files are allowed.", "error")
            return redirect(url_for("upload"))

        original_filename = secure_filename(file.filename)
        storage_name = f"{int(datetime.utcnow().timestamp())}_{original_filename}"
        file_path = os.path.join(UPLOAD_FOLDER, storage_name)
        file.save(file_path)

        compare_image_path, generated_compare_image = prepare_compare_image(
            file_path, keep_generated=True, prefix="cmp_upload"
        )
        if not compare_image_path:
            cleanup_file(file_path)
            flash("Unable to process this file for comparison. Install PDF image support.", "error")
            return redirect(url_for("upload"))

        file_hash = generate_hash(file_path)
        normalized_hash = generate_normalized_hash(compare_image_path)
        dhash = compute_dhash_hex(compare_image_path)
        ocr_text = extract_ocr_text(compare_image_path)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT student_name, email, file_hash, normalized_hash
            FROM certificates
            WHERE file_hash = ? OR normalized_hash = ?
            LIMIT 1
            """,
            (file_hash, normalized_hash),
        )
        existing = cursor.fetchone()

        if existing:
            is_exact_duplicate = existing["file_hash"] == file_hash
            event_type = "DUPLICATE_UPLOAD" if is_exact_duplicate else "POSSIBLE_DUPLICATE_UPLOAD"
            details = (
                "Exact duplicate certificate upload blocked."
                if is_exact_duplicate
                else "Possible duplicate detected from normalized fingerprint match."
            )

            send_email_alert(existing["email"], existing["student_name"], "Duplicate")
            if ADMIN_EMAIL:
                send_email_alert(ADMIN_EMAIL, student_name, "Forged")

            log_event(event_type, target_email=email, details=details)

            conn.close()
            cleanup_file(file_path)
            if generated_compare_image:
                cleanup_file(compare_image_path)

            flash("Duplicate or suspiciously similar certificate detected. Alerts sent.", "error")
            return redirect(url_for("upload"))

        cursor.execute(
            """
            INSERT INTO certificates (
                student_name, reg_no, email, file_hash, normalized_hash,
                uploaded_by, created_at, file_path, compare_image_path, ocr_text, dhash
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                student_name,
                reg_no,
                email,
                file_hash,
                normalized_hash,
                session.get("user_id"),
                datetime.utcnow().isoformat(timespec="seconds"),
                file_path,
                compare_image_path,
                ocr_text,
                dhash,
            ),
        )
        conn.commit()
        conn.close()

        log_event("CERTIFICATE_UPLOAD", target_email=email, details="Certificate uploaded successfully")
        flash("Certificate uploaded successfully.", "success")
        return redirect(url_for("upload"))

    return render_template("upload.html")


@app.route("/verify", methods=["GET", "POST"])
def verify():
    guard = require_roles("admin", "staff")
    if guard:
        return guard

    if request.method == "POST":
        file = request.files.get("certificate")

        if not file or not file.filename:
            flash("Please choose a certificate file.", "error")
            return redirect(url_for("verify"))

        if not allowed_file(file.filename):
            flash("Only PNG, JPG, JPEG, and PDF files are allowed.", "error")
            return redirect(url_for("verify"))

        safe_name = secure_filename(file.filename)
        temp_path = os.path.join(UPLOAD_FOLDER, f"temp_{int(datetime.utcnow().timestamp())}_{safe_name}")
        file.save(temp_path)

        compare_image_path, generated_compare_image = prepare_compare_image(
            temp_path, keep_generated=False, prefix="cmp_verify"
        )
        if not compare_image_path:
            cleanup_file(temp_path)
            flash("Unable to process this file for verification. Install PDF image support.", "error")
            return redirect(url_for("verify"))

        file_hash = generate_hash(temp_path)
        normalized_hash = generate_normalized_hash(compare_image_path)
        dhash = compute_dhash_hex(compare_image_path)
        ocr_text = extract_ocr_text(compare_image_path)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT student_name, reg_no, email, file_hash, normalized_hash
            FROM certificates
            WHERE file_hash = ? OR normalized_hash = ?
            LIMIT 1
            """,
            (file_hash, normalized_hash),
        )
        result = cursor.fetchone()
        conn.close()

        if result:
            student_name = result["student_name"]
            reg_no = result["reg_no"]
            email = result["email"]
            match_type = "Exact" if result["file_hash"] == file_hash else "Normalized"

            send_email_alert(email, student_name, "Genuine")
            log_event(
                "GENUINE_VERIFICATION",
                target_email=email,
                details=f"Certificate verified as genuine ({match_type} match)",
            )
            cleanup_file(temp_path)
            if generated_compare_image:
                cleanup_file(compare_image_path)

            return render_template(
                "result.html",
                status="Genuine",
                student_name=student_name,
                reg_no=reg_no,
                match_type=match_type,
                similarity_score=None,
            )

        dhash_best_match = None
        dhash_best_distance = None
        if dhash:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT student_name, reg_no, email, dhash
                FROM certificates
                WHERE dhash IS NOT NULL AND dhash != ''
                """
            )
            dhash_candidates = cursor.fetchall()
            conn.close()

            for candidate in dhash_candidates:
                distance = dhash_distance(dhash, candidate["dhash"])
                if distance is None:
                    continue
                if dhash_best_distance is None or distance < dhash_best_distance:
                    dhash_best_distance = distance
                    dhash_best_match = candidate

        if dhash_best_match and dhash_best_distance is not None and dhash_best_distance <= DHASH_MAX_DISTANCE:
            student_name = dhash_best_match["student_name"]
            reg_no = dhash_best_match["reg_no"]
            email = dhash_best_match["email"]
            score = 1.0 - (dhash_best_distance / 256.0)

            send_email_alert(email, student_name, "Genuine")
            log_event(
                "GENUINE_VERIFICATION",
                target_email=email,
                details=f"Certificate verified via dHash match (distance={dhash_best_distance})",
            )
            cleanup_file(temp_path)
            if generated_compare_image:
                cleanup_file(compare_image_path)

            return render_template(
                "result.html",
                status="Genuine",
                student_name=student_name,
                reg_no=reg_no,
                match_type="dHash",
                similarity_score=round(score, 3),
            )

        ocr_best_match = None
        ocr_best_score = 0.0
        if ocr_text:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT student_name, reg_no, email
                FROM certificates
                """
            )
            ocr_candidates = cursor.fetchall()
            conn.close()

            for candidate in ocr_candidates:
                score = ocr_record_score(
                    ocr_text,
                    candidate["student_name"],
                    candidate["reg_no"],
                )
                if score > ocr_best_score:
                    ocr_best_score = score
                    ocr_best_match = candidate

        if ocr_best_match and ocr_best_score >= 0.8:
            student_name = ocr_best_match["student_name"]
            reg_no = ocr_best_match["reg_no"]
            email = ocr_best_match["email"]

            send_email_alert(email, student_name, "Genuine")
            log_event(
                "GENUINE_VERIFICATION",
                target_email=email,
                details=f"Certificate verified via OCR field match (score={ocr_best_score:.2f})",
            )
            cleanup_file(temp_path)
            if generated_compare_image:
                cleanup_file(compare_image_path)

            return render_template(
                "result.html",
                status="Genuine",
                student_name=student_name,
                reg_no=reg_no,
                match_type="OCR",
                similarity_score=round(ocr_best_score, 3),
            )

        siamese_best_match = None
        siamese_best_score = -1.0
        if is_image_path(compare_image_path):
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT student_name, reg_no, email, compare_image_path, file_path
                FROM certificates
                WHERE compare_image_path IS NOT NULL OR file_path IS NOT NULL
                """
            )
            candidates = cursor.fetchall()
            conn.close()

            for candidate in candidates:
                candidate_path = candidate["compare_image_path"] or candidate["file_path"]
                if not candidate_path or not os.path.exists(candidate_path):
                    continue

                score = siamese_similarity_score(compare_image_path, candidate_path)
                if score is None:
                    continue

                if score > siamese_best_score:
                    siamese_best_score = score
                    siamese_best_match = candidate

        if siamese_best_match and siamese_best_score >= SIAMESE_THRESHOLD:
            student_name = siamese_best_match["student_name"]
            reg_no = siamese_best_match["reg_no"]
            email = siamese_best_match["email"]

            send_email_alert(email, student_name, "Genuine")
            log_event(
                "GENUINE_VERIFICATION",
                target_email=email,
                details=(
                    f"Certificate verified as genuine via Siamese match "
                    f"(score={siamese_best_score:.3f})"
                ),
            )
            cleanup_file(temp_path)
            if generated_compare_image:
                cleanup_file(compare_image_path)

            return render_template(
                "result.html",
                status="Genuine",
                student_name=student_name,
                reg_no=reg_no,
                match_type="Siamese",
                similarity_score=round(siamese_best_score, 3),
            )

        if ADMIN_EMAIL:
            send_email_alert(ADMIN_EMAIL, "Unknown Student", "Forged")

        log_event(
            "FORGERY_VERIFICATION",
            target_email="",
            details=(
                "Uploaded certificate failed verification"
                + (
                    f" (best Siamese score={siamese_best_score:.3f})"
                    if siamese_best_score >= 0
                    else ""
                )
            ),
        )
        cleanup_file(temp_path)
        if generated_compare_image:
            cleanup_file(compare_image_path)

        return render_template(
            "result.html",
            status="Forged",
            student_name="Unknown",
            reg_no="Unknown",
            match_type="No match",
            similarity_score=(round(siamese_best_score, 3) if siamese_best_score >= 0 else None),
        )

    return render_template("verify.html")


if __name__ == "__main__":
    app.run(debug=False, use_reloader=False)

def create_default_admin():
    conn = get_connection()
    cursor = conn.cursor()

    admin_email = "rajasrirk2611@gmail.com"
    admin_password = "raju123"

    cursor.execute("SELECT * FROM users WHERE email = ?", (admin_email,))
    admin = cursor.fetchone()

    if not admin:
        cursor.execute(
            """
           INSERT INTO users (full_name,email,password_hash,role)
VALUES ('rajasri','rajasrirk2611@gmail.com','test','admin');
            """,
            (
                "rajasri",
                admin_email,
                generate_password_hash(admin_password),
                "admin",
                datetime.utcnow().isoformat(timespec="seconds"),
            ),
        )
        conn.commit()
        print("✅ Default admin created")

    conn.close()
init_db()
create_default_admin()
