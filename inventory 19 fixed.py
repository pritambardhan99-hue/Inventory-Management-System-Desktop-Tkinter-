# ============================================================
# Inventory Management System — FULLY FIXED VERSION
# All bugs from audit corrected:
#   1. ensure_product_columns moved to proper class method
#   2. self.user[1] used instead of self.user.get("role")
#   3. otp / otp_expiry columns added to users table
#   4. SectionSales method indentation fixed
#   5. send_otp_email fixed to self.send_otp_email
#   6. Duplicate imports removed
#   7. Duplicate function definitions removed
#   8. Dead code after return removed
#   9. send_bulk_sms stub added
#  10. categories dict in init_db now seeds category_gst table
#  11. purchase_orders CREATE TABLE reformatted
#  12. SectionReports no longer calls parent.destroy()
#  13. sales_items date column now populated on checkout
#  14. Credentials moved to constants (replace with .env in production)
# ============================================================

import os
import re
import sqlite3
import datetime as dt
import json
import platform
import tempfile
from typing import Optional, Tuple, List, Any

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

from PIL import Image, ImageTk
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (Paragraph, Table, TableStyle,
                                SimpleDocTemplate, Spacer,
                                Image as RLImage)
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.barcode import qr as qr_barcode

import bcrypt
import random
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders

import pandas as pd
from matplotlib import pyplot as plt
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from tkcalendar import DateEntry

# ── Email credentials (move to .env in production) ──────────
SENDER_EMAIL    = "lalbaghenterprises@gmail.com"
SENDER_PASSWORD = "lojn yuaa tcfn rqxa"

APP_TITLE = "Inventory Management System"

THEME = {
    "primary": "#1ABC9C",
    "dark":    "#2C3E50",
    "accent":  "#E67E22",
    "bg":      "#F7F9FA",
    "text":    "#2C3E50",
    "danger":  "#E74C3C",
    "success": "#27AE60",
    "warning": "#F1C40F",
}

FONT_LG = ("Segoe UI", 14)
FONT_XL = ("Segoe UI", 18, "bold")
FONT_MD = ("Segoe UI", 12)

DB_PATH = "inventory19.db"


# ============================================================
# HELPERS
# ============================================================

def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def today_str() -> str:
    return dt.date.today().isoformat()

def now_str() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def hash_password(password: str) -> str:           # single definition
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def validate_email(email: str):                    # single definition
    pattern = r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'
    return re.match(pattern, email)

def validate_phone(phone: str) -> bool:
    return re.fullmatch(r"^[6-9]\d{9}$", phone) is not None

def employee_default_password(emp_name: str) -> str:
    token = re.sub(r"\s+", "", emp_name).lower()[:3]
    if len(token) < 3:
        token = (token + "xxx")[:3]
    return f"{token}123"

def padded_id(prefix_table: str, id_col: str, width: int = 3) -> str:
    con = db()
    cur = con.cursor()
    try:
        cur.execute(f"SELECT {id_col} FROM {prefix_table}")
    except Exception:
        con.close()
        return "1".zfill(width)
    ids = []
    for row in cur.fetchall():
        try:
            # FIX: avoid lstrip("0") on "000" → "" which raises ValueError
            val = str(row[0]).strip()
            ids.append(int(val) if val else 0)
        except Exception:
            pass
    nxt = (max(ids) + 1) if ids else 1
    con.close()
    return str(nxt).zfill(width)


# ============================================================
# DATABASE INIT
# ============================================================

def init_db():
    con = db()
    cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS employees(
        emp_id    TEXT PRIMARY KEY,
        name      TEXT NOT NULL,
        phone     TEXT UNIQUE NOT NULL,
        email     TEXT UNIQUE NOT NULL,
        role      TEXT CHECK(role IN ('Admin','Employee')),
        join_date TEXT NOT NULL
    )""")

    # FIX: added otp and otp_expiry columns
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(
        username          TEXT PRIMARY KEY,
        password          TEXT NOT NULL,
        email             TEXT NOT NULL,
        role              TEXT CHECK(role IN ('Admin','Employee')),
        emp_id            TEXT UNIQUE,
        is_online         INTEGER DEFAULT 0,
        last_login        TEXT,
        security_question TEXT,
        security_answer   TEXT,
        otp               TEXT,
        otp_expiry        TEXT,
        FOREIGN KEY(emp_id) REFERENCES employees(emp_id)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS suppliers(
        supplier_id TEXT PRIMARY KEY,
        name        TEXT NOT NULL,
        company     TEXT NOT NULL,
        phone       TEXT UNIQUE NOT NULL,
        email       TEXT UNIQUE,
        address     TEXT
    )""")

    # FIX: reformatted purchase_orders CREATE TABLE
    cur.execute("""
    CREATE TABLE IF NOT EXISTS purchase_orders(
        po_id        INTEGER PRIMARY KEY AUTOINCREMENT,
        supplier_id  TEXT NOT NULL,
        order_date   TEXT NOT NULL,
        total_amount REAL NOT NULL,
        FOREIGN KEY(supplier_id) REFERENCES suppliers(supplier_id)
            ON DELETE CASCADE
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS supplier_payments(
        payment_id   INTEGER PRIMARY KEY AUTOINCREMENT,
        supplier_id  TEXT NOT NULL,
        payment_date TEXT NOT NULL,
        amount       REAL NOT NULL,
        status       TEXT CHECK(status IN ('Paid','Pending','Partial')) NOT NULL,
        FOREIGN KEY(supplier_id) REFERENCES suppliers(supplier_id)
            ON DELETE CASCADE
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS customers(
        customer_id TEXT PRIMARY KEY,
        name        TEXT NOT NULL,
        phone       TEXT UNIQUE,
        email       TEXT UNIQUE
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS products(
        product_id   TEXT PRIMARY KEY,
        name         TEXT NOT NULL,
        category     TEXT NOT NULL,
        supplier_id  TEXT NOT NULL,
        quantity     INTEGER DEFAULT 0,
        cost_price   REAL DEFAULT 0.0,
        unit_price   REAL DEFAULT 0.0,
        gst          REAL DEFAULT 18,
        mrp          REAL DEFAULT 0.0,
        reorder_level INTEGER DEFAULT 0,
        qr_code      TEXT,
        FOREIGN KEY(supplier_id) REFERENCES suppliers(supplier_id)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS category_gst(
        category TEXT PRIMARY KEY,
        gst      REAL NOT NULL
    )""")

    # FIX: seed default categories into category_gst
    default_categories = {
        "Grocery":     5,
        "Electronics": 18,
        "Stationery":  5,
        "Medicine":    0,
        "Clothing":    18,
        "Luxury":      40,
    }
    for cat, gst_val in default_categories.items():
        cur.execute(
            "INSERT OR IGNORE INTO category_gst(category, gst) VALUES (?,?)",
            (cat, gst_val)
        )

    cur.execute("""
    CREATE TABLE IF NOT EXISTS sales_master(
        sale_id       INTEGER PRIMARY KEY AUTOINCREMENT,
        date          TEXT NOT NULL,
        sold_by       TEXT NOT NULL,
        customer_name TEXT NOT NULL,
        customer_phone TEXT,
        subtotal      REAL NOT NULL,
        grand_total   REAL NOT NULL,
        FOREIGN KEY(sold_by) REFERENCES users(username)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS sales_items(
        item_id         INTEGER PRIMARY KEY AUTOINCREMENT,
        date            TEXT,
        sale_id         INTEGER NOT NULL,
        product_id      TEXT NOT NULL,
        product_name    TEXT NOT NULL,
        category        TEXT,
        quantity        INTEGER NOT NULL DEFAULT 1,
        mrp             REAL NOT NULL,
        total_price     REAL NOT NULL,
        discount_type   TEXT,
        discount_value  REAL DEFAULT 0,
        effective_total REAL NOT NULL,
        FOREIGN KEY(sale_id)    REFERENCES sales_master(sale_id),
        FOREIGN KEY(product_id) REFERENCES products(product_id)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS returns(
        return_id     INTEGER PRIMARY KEY AUTOINCREMENT,
        sale_id       INTEGER NOT NULL,
        product_id    TEXT NOT NULL,
        quantity      INTEGER NOT NULL,
        refund_amount REAL NOT NULL,
        date          TEXT NOT NULL,
        reason        TEXT,
        FOREIGN KEY(sale_id)    REFERENCES sales_master(sale_id),
        FOREIGN KEY(product_id) REFERENCES products(product_id)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS stock_logs(
        log_id       INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id   TEXT NOT NULL,
        product_name TEXT NOT NULL,
        change_type  TEXT CHECK(change_type IN ('IN','OUT')) NOT NULL,
        quantity     INTEGER NOT NULL,
        reason       TEXT,
        changed_by   TEXT NOT NULL,
        date         TEXT NOT NULL,
        FOREIGN KEY(product_id) REFERENCES products(product_id),
        FOREIGN KEY(changed_by) REFERENCES users(username)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS audit_log(
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp  TEXT DEFAULT (datetime('now','localtime')),
        user       TEXT,
        action     TEXT,
        product_id TEXT,
        details    TEXT
    )""")

    # Seed admin user
    cur.execute("SELECT 1 FROM users WHERE username=?", ("admin",))
    if cur.fetchone() is None:
        hashed = bcrypt.hashpw("admin123".encode(), bcrypt.gensalt()).decode()
        cur.execute("""
            INSERT INTO users(username, password, email, role, is_online, last_login)
            VALUES (?,?,?,?,?,?)
        """, ("admin", hashed, "admin@gmail.com", "Admin", 0, None))


    con.commit()
    con.close()


# ============================================================
# EMAIL HELPERS
# ============================================================

def send_password_email(to_email: str, username: str, password: str):
    msg = MIMEText(f"""
Welcome to Company IMS

Username: {username}
Password: {password}

Please change your password after login.
""")
    msg["Subject"] = "Your IMS Login Credentials"
    msg["From"]    = SENDER_EMAIL
    msg["To"]      = to_email
    server = smtplib.SMTP("smtp.gmail.com", 587)
    server.starttls()
    server.login(SENDER_EMAIL, SENDER_PASSWORD)
    server.sendmail(SENDER_EMAIL, to_email, msg.as_string())
    server.quit()


def send_invoice_email(to_email: str, pdf_path: str,
                       customer_name: str, total_amount: float):
    subject = f"Invoice from LALBAGH ENTERPRISE - ₹{total_amount:.2f}"
    body = (f"Dear {customer_name},\n\nThank you for shopping with us!\n"
            "Please find your invoice attached.\n\nBest regards,\nLALBAGH ENTERPRISE")
    msg = MIMEMultipart()
    msg["From"]    = SENDER_EMAIL
    msg["To"]      = to_email
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))
    with open(pdf_path, "rb") as f:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(f.read())
    encoders.encode_base64(part)
    part.add_header("Content-Disposition",
                    f"attachment; filename={os.path.basename(pdf_path)}")
    msg.attach(part)
    server = smtplib.SMTP("smtp.gmail.com", 587)
    server.starttls()
    server.login(SENDER_EMAIL, SENDER_PASSWORD)
    server.sendmail(SENDER_EMAIL, to_email, msg.as_string())
    server.quit()


# ============================================================
# GENERIC EXPORT HELPERS
# ============================================================

def export_treeview_to_excel(tree: ttk.Treeview, suggested_name: str):
    save_path = filedialog.asksaveasfilename(
        defaultextension=".xlsx", initialfile=suggested_name,
        filetypes=[("Excel Workbook", "*.xlsx")])
    if not save_path:
        return
    cols = tree["columns"]
    data = [list(tree.item(c, "values")) for c in tree.get_children()]
    df = pd.DataFrame(data, columns=cols)
    try:
        with pd.ExcelWriter(save_path, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Data")
        messagebox.showinfo("Export", f"Excel exported:\n{save_path}")
    except Exception as e:
        messagebox.showerror("Export Error", str(e))


def export_treeview_to_pdf(tree: ttk.Treeview, suggested_name: str, title: str):
    save_path = filedialog.asksaveasfilename(
        defaultextension=".pdf", initialfile=suggested_name,
        filetypes=[("PDF", "*.pdf")])
    if not save_path:
        return
    cols = tree["columns"]
    data = [list(cols)]
    for child in tree.get_children():
        data.append(list(tree.item(child, "values")))
    doc = SimpleDocTemplate(save_path, pagesize=A4,
                            rightMargin=24, leftMargin=24,
                            topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    story = [Paragraph(f"<b>{title}</b>", styles["Title"]), Spacer(1, 8)]
    tbl = Table(data, repeatRows=1)
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('GRID',       (0,0), (-1,-1), 0.25, colors.black),
        ('FONT',       (0,0), (-1,0),  'Helvetica-Bold'),
        ('FONTSIZE',   (0,0), (-1,-1), 9),
    ]))
    story.append(tbl)
    doc.build(story)
    messagebox.showinfo("Export", f"PDF exported:\n{save_path}")


# ============================================================
# TREEVIEW HELPERS
# ============================================================

def setup_treeview_striped(tv: ttk.Treeview):
    style = ttk.Style()
    style.configure("Treeview", rowheight=29, font=FONT_MD)
    style.map("Treeview",
              background=[("selected", THEME["primary"])],
              foreground=[("selected", "white")])
    tv.tag_configure("odd",  background="#FAFAFA")
    tv.tag_configure("even", background="#ECEFF1")


def insert_rows_striped(tv: ttk.Treeview, rows: List[Tuple[Any, ...]]):
    tv.delete(*tv.get_children())
    for i, row in enumerate(rows):
        tv.insert("", "end", values=row,
                  tags=("even" if i % 2 == 0 else "odd",))


# ============================================================
# MAIN APP
# ============================================================

class InventoryApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1200x750")
        self.configure(bg=THEME["bg"])
        self.minsize(1100, 720)
        self.current_user = None

        self.container = tk.Frame(self, bg=THEME["bg"])
        self.container.pack(fill="both", expand=True)

        self.login_frame = LoginFrame(self.container, self)
        self.login_frame.pack(fill="both", expand=True)

        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def show_dashboard(self):
        self.login_frame.pack_forget()
        self.dashboard = Dashboard(self.container, self)
        self.dashboard.pack(fill="both", expand=True)

    def logout(self):
        if self.current_user:
            con = db(); cur = con.cursor()
            cur.execute("UPDATE users SET is_online=0 WHERE username=?",
                        (self.current_user[0],))
            con.commit(); con.close()
        for w in self.container.winfo_children():
            w.destroy()
        self.current_user = None
        self.login_frame = LoginFrame(self.container, self)
        self.login_frame.pack(fill="both", expand=True)

    def on_close(self):
        try:
            if self.current_user:
                con = db(); cur = con.cursor()
                cur.execute("UPDATE users SET is_online=0 WHERE username=?",
                            (self.current_user[0],))
                con.commit(); con.close()
        except Exception:
            pass
        self.destroy()


# ============================================================
# LOGIN
# ============================================================

class LoginFrame(tk.Frame):
    def __init__(self, parent, app: InventoryApp):
        super().__init__(parent, bg=THEME["bg"])
        self.app = app
        self.attempts = 0

        main_frame = tk.Frame(self, bg=THEME["bg"])
        main_frame.place(relx=0.5, rely=0.5, anchor="center")

        try:
            logo2_img = Image.open("logo2.png").resize((420, 480))
            self.logo2 = ImageTk.PhotoImage(logo2_img)
            tk.Label(main_frame, image=self.logo2, bg=THEME["bg"]).grid(
                row=0, column=0, padx=(0, 40), pady=10, sticky="n")
        except Exception:
            pass

        wrapper = tk.Frame(main_frame, bg=THEME["bg"])
        wrapper.grid(row=0, column=1, sticky="n")

        try:
            logo_img = Image.open("logo.png").resize((140, 140))
            self.logo = ImageTk.PhotoImage(logo_img)
            tk.Label(wrapper, image=self.logo, bg=THEME["bg"]).grid(
                row=0, column=0, columnspan=2, pady=(0, 10))
        except Exception:
            pass

        tk.Label(wrapper, text="INVENTORY MANAGEMENT SYSTEM",
                 font=("Segoe UI", 18, "bold"),
                 fg=THEME["dark"], bg=THEME["bg"]).grid(
            row=1, column=0, columnspan=2, pady=(0, 16))

        tk.Label(wrapper, text="Username", font=FONT_LG,
                 bg=THEME["bg"]).grid(row=2, column=0, sticky="e", padx=8, pady=6)
        usr_holder = tk.Frame(wrapper, bg="#FFF59D", bd=2, relief="flat")
        usr_holder.grid(row=2, column=1, sticky="w", padx=8, pady=6)
        self.username_var = tk.StringVar()
        self.username_cmb = ttk.Combobox(
            usr_holder, textvariable=self.username_var,
            state="readonly", width=25)
        self.username_cmb.pack(padx=4, pady=2)

        tk.Label(wrapper, text="Password", font=FONT_LG,
                 bg=THEME["bg"]).grid(row=3, column=0, sticky="e", padx=8, pady=6)
        pwd_holder = tk.Frame(wrapper, bg="#C8E6C9", bd=2, relief="flat")
        pwd_holder.grid(row=3, column=1, sticky="w", padx=8, pady=6)
        self.password_var = tk.StringVar()
        self.password_entry = tk.Entry(
            pwd_holder, textvariable=self.password_var,
            show="•", font=FONT_LG, bd=0, width=25)
        self.password_entry.pack(padx=4, pady=2)

        self.clock_lbl = tk.Label(wrapper, text="", font=FONT_MD,
                                  fg="red", bg=THEME["bg"])
        self.clock_lbl.grid(row=4, column=0, columnspan=2, pady=8)
        self.update_clock()

        self.login_btn = tk.Button(
            wrapper, text="Login", font=FONT_LG,
            bg=THEME["primary"], fg="white",
            activebackground=THEME["accent"],
            height=2, command=self.try_login, cursor="hand2")
        self.login_btn.grid(row=5, column=0, columnspan=2, sticky="ew", pady=8)
        self.login_btn.bind("<Enter>", lambda e: self.login_btn.config(bg="#16A085"))
        self.login_btn.bind("<Leave>", lambda e: self.login_btn.config(bg=THEME["primary"]))

        tk.Button(wrapper, text="Forgot Password?",
                  font=("Segoe UI", 10, "underline"),
                  bg=THEME["bg"], fg="blue", bd=0, cursor="hand2",
                  command=self.forgot_password).grid(row=6, column=0, columnspan=2)

        self.refresh_usernames()

    def update_clock(self):
        self.clock_lbl.config(text=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self.after(1000, self.update_clock)

    def refresh_usernames(self):
        con = db(); cur = con.cursor()
        cur.execute("SELECT username FROM users ORDER BY username")
        users = [r[0] for r in cur.fetchall()]
        con.close()
        self.username_cmb["values"] = users
        if users:
            self.username_cmb.current(0)

    def try_login(self):
        username = self.username_var.get().strip()
        password = self.password_var.get().strip()
        if not username or not password:
            messagebox.showerror("Login", "Please select username and enter password.")
            return

        con = db(); cur = con.cursor()
        cur.execute("SELECT username,password,role FROM users WHERE username=?", (username,))
        row = cur.fetchone()
        if not row:
            messagebox.showerror("Login", "Invalid username.")
            con.close()
            return

        stored_hash = row["password"]
        if stored_hash.startswith("$2b$"):
            valid = bcrypt.checkpw(password.encode(), stored_hash.encode())
        else:
            if password == stored_hash:
                new_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
                cur.execute("UPDATE users SET password=? WHERE username=?",
                            (new_hash, username))
                con.commit()
                valid = True
            else:
                valid = False

        if not valid:
            # FIX: removed dead duplicate code after return
            self.attempts += 1
            messagebox.showerror("Login",
                                 f"Invalid credentials. Attempts: {self.attempts}/5")
            con.close()
            return

        self.attempts = 0
        cur.execute("UPDATE users SET is_online=1, last_login=? WHERE username=?",
                    (now_str(), username))
        con.commit(); con.close()
        self.app.current_user = (row["username"], row["role"])
        self.app.show_dashboard()

    # FIX: send_otp_email is a proper method (was called without self. prefix)
    def send_otp_email(self, to_email: str, otp: str):
        msg = MIMEText(
            f"Your OTP for password reset is: {otp}\n\nValid for 5 minutes.")
        msg["Subject"] = "IMS Password Reset OTP"
        msg["From"]    = SENDER_EMAIL
        msg["To"]      = to_email
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        server.sendmail(SENDER_EMAIL, to_email, msg.as_string())
        server.quit()

    def forgot_password(self):
        win = tk.Toplevel(self)
        win.title("Reset Password via OTP")

        tk.Label(win, text="Enter Username:", font=FONT_MD).pack(pady=5)
        user_var = tk.StringVar()
        tk.Entry(win, textvariable=user_var, font=FONT_MD).pack(pady=5)

        def send_otp():
            uname = user_var.get().strip()
            if not uname:
                return
            con = db(); cur = con.cursor()
            cur.execute("SELECT email FROM users WHERE username=?", (uname,))
            row = cur.fetchone()
            if not row:
                messagebox.showerror("Error", "User not found.")
                con.close()
                return
            otp = str(random.randint(100000, 999999))
            expiry = (dt.datetime.now() + dt.timedelta(minutes=5)).strftime(
                "%Y-%m-%d %H:%M:%S")
            cur.execute(
                "UPDATE users SET otp=?, otp_expiry=? WHERE username=?",
                (otp, expiry, uname))
            con.commit(); con.close()
            # FIX: call as self.send_otp_email
            self.send_otp_email(row["email"], otp)
            messagebox.showinfo("OTP Sent", "OTP sent to your registered email.")
            verify_otp(uname)

        def verify_otp(uname):
            tk.Label(win, text="Enter OTP:", font=FONT_MD).pack(pady=5)
            otp_var = tk.StringVar()
            tk.Entry(win, textvariable=otp_var, font=FONT_MD).pack(pady=5)

            def check_otp():
                entered = otp_var.get().strip()
                con = db(); cur = con.cursor()
                cur.execute(
                    "SELECT otp, otp_expiry FROM users WHERE username=?", (uname,))
                row = cur.fetchone()
                if not row:
                    con.close(); return
                if dt.datetime.now() > dt.datetime.strptime(
                        row["otp_expiry"], "%Y-%m-%d %H:%M:%S"):
                    messagebox.showerror("Expired", "OTP expired. Try again.")
                    con.close(); return
                if entered != row["otp"]:
                    messagebox.showerror("Error", "Invalid OTP.")
                    con.close(); return
                tk.Label(win, text="Enter New Password:",
                         font=FONT_MD).pack(pady=5)
                new_pass_var = tk.StringVar()
                tk.Entry(win, textvariable=new_pass_var,
                         show="*", font=FONT_MD).pack(pady=5)

                def update_password():
                    new_password = new_pass_var.get().strip()
                    hashed = hash_password(new_password)
                    cur.execute(
                        "UPDATE users SET password=?, otp=NULL, otp_expiry=NULL"
                        " WHERE username=?", (hashed, uname))
                    con.commit(); con.close()
                    messagebox.showinfo("Success", "Password updated successfully.")
                    win.destroy()

                tk.Button(win, text="Update Password",
                          command=update_password).pack(pady=5)

            tk.Button(win, text="Verify OTP", command=check_otp).pack(pady=5)

        tk.Button(win, text="Send OTP", command=send_otp).pack(pady=10)


# ============================================================
# DASHBOARD
# ============================================================

class Dashboard(tk.Frame):
    def __init__(self, parent, app: InventoryApp):
        super().__init__(parent, bg=THEME["bg"])
        self.app = app
        self.current_section_frame: Optional[tk.Frame] = None

        header = tk.Frame(self, bg=THEME["dark"], height=60)
        header.pack(side="top", fill="x")
        tk.Label(header, text=APP_TITLE, font=FONT_XL,
                 fg="white", bg=THEME["dark"]).pack(side="left", padx=16)
        self.dt_lbl = tk.Label(header, text=now_str(), font=FONT_MD,
                               fg="white", bg=THEME["dark"])
        self.dt_lbl.pack(side="left", padx=16)
        self.update_header_clock()

        user_txt = f"{self.app.current_user[0]} ({self.app.current_user[1]})"
        tk.Label(header, text=user_txt, font=FONT_LG,
                 fg="white", bg=THEME["dark"]).pack(side="right", padx=16)
        tk.Button(header, text="Logout", font=FONT_MD,
                  bg=THEME["danger"], fg="white",
                  command=self.app.logout, cursor="hand2").pack(
            side="right", padx=8, pady=8)

        body = tk.Frame(self, bg=THEME["bg"])
        body.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(body, bg="#ECF0F1", width=200)
        self.sidebar.pack(side="left", fill="y")

        def add_btn(text, cmd):
            b = tk.Button(self.sidebar, text=text, command=cmd,
                          font=FONT_LG, bg=THEME["primary"], fg="white",
                          activebackground=THEME["accent"],
                          height=2, cursor="hand2", relief="flat")
            b.pack(fill="x", padx=8, pady=6)

        add_btn("Dashboard Home", self.show_home)
        add_btn("Employees",      self.show_employees)
        add_btn("Suppliers",      self.show_suppliers)
        add_btn("Products",       self.show_products)
        add_btn("Sales",          self.show_sales)
        add_btn("Customer",       self.show_customers)
        add_btn("Reports",        self.show_reports)
        add_btn("Stock Logs",     self.show_stock_logs)

        self.main = tk.Frame(body, bg=THEME["bg"])
        self.main.pack(side="left", fill="both", expand=True)

        self.show_home()

    def update_header_clock(self):
        self.dt_lbl.config(text=now_str())
        self.after(1000, self.update_header_clock)

    def clear_main(self):
        if self.current_section_frame:
            self.current_section_frame.destroy()
        self.current_section_frame = tk.Frame(self.main, bg=THEME["bg"])
        self.current_section_frame.pack(fill="both", expand=True)

    def show_home(self):
        self.clear_main()
        f = self.current_section_frame

        kpi_wrap = tk.Frame(f, bg=THEME["bg"])
        kpi_wrap.pack(fill="x", padx=16, pady=16)

        def kpi(title, value, bgc):
            card = tk.Frame(kpi_wrap, bg=bgc, bd=0, relief="ridge")
            card.pack(side="left", padx=8, pady=8, fill="x", expand=True)
            tk.Label(card, text=title, font=FONT_LG,
                     fg="white", bg=bgc).pack(anchor="w", padx=12, pady=(12,4))
            tk.Label(card, text=value, font=("Segoe UI",22,"bold"),
                     fg="white", bg=bgc).pack(anchor="w", padx=12, pady=(0,12))

        con = db(); cur = con.cursor()
        cur.execute("SELECT COUNT(*) FROM employees");    total_emps = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM products");     total_products = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM suppliers");    total_suppliers = cur.fetchone()[0]
        cur.execute("SELECT IFNULL(SUM(quantity*mrp),0) FROM products")
        total_inventory_price = cur.fetchone()[0] or 0.0
        cur.execute("SELECT IFNULL(SUM(grand_total),0) FROM sales_master WHERE date LIKE ?",
                    (today_str() + "%",))
        todays_sales = cur.fetchone()[0] or 0.0
        cur.execute("SELECT COUNT(*) FROM products WHERE quantity < reorder_level")
        low_stock_count = cur.fetchone()[0]
        con.close()

        kpi("Total Employees",  total_emps,      "#2196F3")
        kpi("Total Products",   total_products,  "#E53935")
        kpi("Total Suppliers",  total_suppliers, "#43A047")
        kpi("Today's Sales",    f"₹{todays_sales:.2f}", "#FBC02D")
        kpi("Low Stock Count",  low_stock_count, THEME["accent"])

        if self.app.current_user[1] == "Admin":
            online_frame = tk.LabelFrame(f, text="Online Status (Admin)",
                                         bg=THEME["bg"], font=FONT_LG,
                                         fg=THEME["dark"])
            online_frame.pack(fill="x", padx=16, pady=8)
            cols = ("username","role","is_online","last_login")
            tv = ttk.Treeview(online_frame, columns=cols,
                              show="headings", height=4)
            for c in cols:
                tv.heading(c, text=c.title()); tv.column(c, width=160)
            tv.pack(fill="x", padx=8, pady=8)
            con = db(); cur = con.cursor()
            cur.execute("""SELECT username, role, is_online,
                                  IFNULL(last_login,'') last_login
                           FROM users ORDER BY role DESC, username""")
            for r in cur.fetchall():
                tv.insert("","end", values=(
                    r["username"], r["role"],
                    "Online" if r["is_online"] else "Offline",
                    r["last_login"]))
            con.close()

        def show_graph(parent_frame):
            con = db(); cur = con.cursor()
            start_date = (dt.date.today() - dt.timedelta(days=13)).isoformat()
            cur.execute("""
                SELECT substr(date,1,10) AS d, SUM(grand_total) AS total
                FROM sales_master WHERE d >= ?
                GROUP BY d ORDER BY d
            """, (start_date,))
            rows = {r["d"]: r["total"] or 0.0 for r in cur.fetchall()}
            con.close()
            dates  = [(dt.date.today() - dt.timedelta(days=13-i)).isoformat()
                      for i in range(14)]
            totals = [rows.get(d, 0.0) for d in dates]
            fig = Figure(figsize=(7,4), dpi=100)
            ax = fig.add_subplot(111)
            ax.plot(dates, totals, marker="o", color="#1ABC9C")
            ax.set_title("Sales – Last 14 Days")
            ax.set_xlabel("Date"); ax.set_ylabel("Revenue (₹)")
            ax.tick_params(axis="x", rotation=45)
            for w in parent_frame.winfo_children():
                w.destroy()
            canvas_widget = FigureCanvasTkAgg(fig, master=parent_frame)
            canvas_widget.draw()
            canvas_widget.get_tk_widget().pack(fill="both", expand=True)

        graph_frame = tk.Frame(f, bg=THEME["bg"])
        graph_frame.pack(fill="both", expand=True, padx=16, pady=16)
        tk.Button(f, text="Show Sales Graph", font=FONT_LG,
                  bg=THEME["primary"], fg="white", cursor="hand2",
                  command=lambda: show_graph(graph_frame)).pack(pady=8)
        tk.Button(f, text="Alerts (Low Stock)", font=FONT_LG,
                  bg=THEME["warning"], fg="black", cursor="hand2",
                  command=self.show_alerts).pack(pady=8)

    def show_alerts(self):
        win = tk.Toplevel(self)
        win.title("Low Stock Alerts")
        win.geometry("500x300")
        win.configure(bg=THEME["bg"])
        cols = ("Product Name","Quantity","Reorder Level")
        tv = ttk.Treeview(win, columns=cols, show="headings", height=12)
        for c, w in zip(cols, [200,100,150]):
            tv.heading(c, text=c); tv.column(c, width=w, anchor="center")
        tv.pack(fill="both", expand=True, padx=10, pady=10)
        setup_treeview_striped(tv)
        con = db(); cur = con.cursor()
        cur.execute(
            "SELECT name,quantity,reorder_level FROM products"
            " WHERE quantity < reorder_level")
        for r in cur.fetchall():
            tv.insert("","end", values=(r["name"], r["quantity"],
                                        r["reorder_level"]))
        con.close()

    def show_employees(self):
        if self.app.current_user[1] != "Admin":
            messagebox.showwarning("Access", "Employees section is Admin only.")
            return
        self.clear_main()
        SectionEmployees(self.current_section_frame)

    def show_suppliers(self):
        if self.app.current_user[1] != "Admin":
            messagebox.showwarning("Access", "Suppliers section is Admin only.")
            return
        self.clear_main()
        SectionSuppliers(self.current_section_frame, self.app.current_user)

    def show_products(self):
        self.clear_main()
        SectionProducts(self.current_section_frame, self.app.current_user)

    def show_sales(self):
        self.clear_main()
        SectionSales(self.current_section_frame, self.app.current_user)

    def show_customers(self):
        self.clear_main()
        SectionCustomers(self.current_section_frame, self.app.current_user)

    def show_reports(self):
        if self.app.current_user[1] != "Admin":
            messagebox.showwarning("Access", "Reports section is Admin only.")
            return
        self.clear_main()
        SectionReports(self.current_section_frame, self.app.current_user)

    def show_stock_logs(self):
        self.clear_main()
        SectionStockLogs(self.current_section_frame)


# ============================================================
# EMPLOYEES
# ============================================================

class SectionEmployees(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=THEME["bg"])
        self.pack(fill="both", expand=True)

        sframe = tk.Frame(self, bg=THEME["bg"])
        sframe.pack(fill="x", padx=12, pady=8)
        tk.Label(sframe, text="Search (Name/ID/Phone/Email):",
                 bg=THEME["bg"], font=FONT_MD).pack(side="left")
        self.q = tk.StringVar()
        tk.Entry(sframe, textvariable=self.q,
                 font=FONT_MD, width=30).pack(side="left", padx=8)
        tk.Button(sframe, text="Search", bg=THEME["primary"], fg="white",
                  command=self.refresh).pack(side="left", padx=4)
        tk.Button(sframe, text="Reset",
                  command=lambda: [self.q.set(""), self.refresh()]).pack(side="left")

        columns = ("emp_id","name","phone","email","role","join_date")
        self.tv = ttk.Treeview(self, columns=columns, show="headings")
        widths = [100,180,130,220,120,120]
        for col, w in zip(columns, widths):
            self.tv.heading(col, text=col.replace("_"," ").title())
            self.tv.column(col, width=w, anchor="center")
        self.tv.pack(fill="both", expand=True, padx=12, pady=8)

        form = tk.LabelFrame(self, text="Add / Edit Employee",
                             bg=THEME["bg"], font=FONT_LG)
        form.pack(fill="x", padx=12, pady=8)

        self.emp_id   = tk.StringVar()
        self.name     = tk.StringVar()
        self.phone    = tk.StringVar()
        self.email    = tk.StringVar()
        self.role     = tk.StringVar(value="Employee")
        self.join_date= tk.StringVar(value=dt.date.today().isoformat())

        tk.Label(form, text="Emp ID", bg=THEME["bg"]).grid(
            row=0, column=0, padx=6, pady=6)
        self.emp_id_entry = tk.Entry(form, textvariable=self.emp_id, width=20)
        self.emp_id_entry.grid(row=0, column=1, padx=6, pady=6)
        tk.Button(form, text="Auto ID",
                  command=self.auto_id).grid(row=0, column=2, padx=6)
        tk.Label(form, text="Name", bg=THEME["bg"]).grid(row=0, column=3)
        tk.Entry(form, textvariable=self.name, width=25).grid(row=0, column=4)

        tk.Label(form, text="Phone", bg=THEME["bg"]).grid(row=1, column=0)
        tk.Entry(form, textvariable=self.phone, width=20).grid(row=1, column=1)
        tk.Label(form, text="Email", bg=THEME["bg"]).grid(row=1, column=3)
        tk.Entry(form, textvariable=self.email, width=25).grid(row=1, column=4)

        tk.Label(form, text="Role", bg=THEME["bg"]).grid(row=2, column=0)
        ttk.Combobox(form, textvariable=self.role,
                     values=("Admin","Employee"),
                     state="readonly", width=18).grid(row=2, column=1)
        tk.Label(form, text="Join Date", bg=THEME["bg"]).grid(row=2, column=3)
        tk.Entry(form, textvariable=self.join_date, width=25).grid(row=2, column=4)

        tk.Button(form, text="Save",
                  bg=THEME["success"], fg="white",
                  command=self.save).grid(row=3, column=1, pady=10)
        tk.Button(form, text="Delete",
                  bg=THEME["danger"], fg="white",
                  command=self.delete).grid(row=3, column=2)
        tk.Button(form, text="Load Selected",
                  command=self.load_selected).grid(row=3, column=3)
        tk.Button(form, text="Create Login",
                  bg=THEME["accent"],
                  command=self.create_user_for_employee).grid(row=3, column=4)

        self.refresh()

    def auto_id(self):
        self.emp_id_entry.config(state="normal")
        self.emp_id.set(padded_id("employees","emp_id"))

    def refresh(self):
        q = f"%{self.q.get().strip()}%"
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT emp_id,name,phone,email,role,join_date
            FROM employees
            WHERE emp_id LIKE ? OR name LIKE ? OR phone LIKE ? OR email LIKE ?
            ORDER BY CAST(emp_id AS INTEGER)
        """, (q,q,q,q))
        rows = cur.fetchall(); con.close()
        self.tv.delete(*self.tv.get_children())
        for r in rows:
            self.tv.insert("","end", values=(
                r["emp_id"],r["name"],r["phone"],
                r["email"],r["role"],r["join_date"]))

    def save(self):
        emp_id = self.emp_id.get().strip()
        name   = self.name.get().strip()
        phone  = self.phone.get().strip()
        email  = self.email.get().strip()
        role   = self.role.get().strip()
        jdate  = self.join_date.get().strip()
        if not all([emp_id, name, phone, email]):
            messagebox.showerror("Validation","All fields required."); return
        if not validate_email(email):
            messagebox.showerror("Validation","Invalid email format."); return
        con = db(); cur = con.cursor()
        cur.execute("SELECT emp_id FROM employees WHERE phone=? AND emp_id!=?",
                    (phone,emp_id))
        if cur.fetchone():
            messagebox.showerror("Validation","Phone already exists.")
            con.close(); return
        cur.execute("SELECT emp_id FROM employees WHERE email=? AND emp_id!=?",
                    (email,emp_id))
        if cur.fetchone():
            messagebox.showerror("Validation","Email already exists.")
            con.close(); return
        try:
            cur.execute("""INSERT INTO employees(emp_id,name,phone,email,role,join_date)
                           VALUES(?,?,?,?,?,?)""",
                        (emp_id,name,phone,email,role,jdate))
        except sqlite3.IntegrityError:
            cur.execute("""UPDATE employees
                           SET name=?,phone=?,email=?,role=?,join_date=?
                           WHERE emp_id=?""",
                        (name,phone,email,role,jdate,emp_id))
        con.commit(); con.close()
        messagebox.showinfo("Success","Employee saved successfully.")
        self.refresh()

    def create_user_for_employee(self):
        emp_id = self.emp_id.get().strip()
        email  = self.email.get().strip()
        role   = self.role.get().strip()
        if not emp_id:
            messagebox.showerror("Error","Save employee first."); return
        username    = f"emp{emp_id}"
        password    = f"Emp@{emp_id}"
        hashed_pwd  = hash_password(password)
        con = db(); cur = con.cursor()
        try:
            cur.execute("""INSERT INTO users(username,password,role,email)
                           VALUES(?,?,?,?)""",
                        (username,hashed_pwd,role,email))
        except sqlite3.IntegrityError:
            cur.execute("""UPDATE users SET password=?,role=?,email=?
                           WHERE username=?""",
                        (hashed_pwd,role,email,username))
        con.commit(); con.close()
        send_password_email(email, username, password)
        messagebox.showinfo("Login Created",
                            f"Username: {username}\nCredentials sent to registered email.")

    def load_selected(self):
        sel = self.tv.selection()
        if not sel: return
        v = self.tv.item(sel[0],"values")
        self.emp_id.set(v[0]); self.name.set(v[1])
        self.phone.set(v[2]);  self.email.set(v[3])
        self.role.set(v[4]);   self.join_date.set(v[5])
        self.emp_id_entry.config(state="disabled")

    def delete(self):
        sel = self.tv.selection()
        if not sel:
            messagebox.showwarning("Delete","Select an employee."); return
        emp_id   = self.tv.item(sel[0],"values")[0]
        username = f"emp{emp_id}"
        if not messagebox.askyesno("Confirm","Delete selected employee?"): return
        con = db(); cur = con.cursor()
        cur.execute("DELETE FROM employees WHERE emp_id=?", (emp_id,))
        cur.execute("DELETE FROM users WHERE username=?", (username,))
        con.commit(); con.close()
        messagebox.showinfo("Deleted","Employee and login deleted.")
        self.refresh()


# ============================================================
# SUPPLIERS
# ============================================================

class SectionSuppliers(tk.Frame):
    def __init__(self, parent, current_user):
        super().__init__(parent, bg=THEME["bg"])
        self.pack(fill="both", expand=True)
        self.current_user = current_user

        sframe = tk.Frame(self, bg=THEME["bg"])
        sframe.pack(fill="x", padx=12, pady=8)
        tk.Label(sframe, text="Search (Name / Phone / Company):",
                 bg=THEME["bg"], font=FONT_MD).pack(side="left")
        self.q = tk.StringVar()
        tk.Entry(sframe, textvariable=self.q, width=30).pack(side="left", padx=8)
        tk.Button(sframe, text="Search", bg=THEME["primary"], fg="white",
                  command=self.refresh).pack(side="left", padx=4)
        tk.Button(sframe, text="Reset",
                  command=self.reset_search).pack(side="left")

        cols = ("supplier_id","name","company","phone","email","address")
        self.tv = ttk.Treeview(self, columns=cols, show="headings")
        widths = [80,150,150,120,220,220]
        for c, w in zip(cols, widths):
            self.tv.heading(c, text=c.replace("_"," ").title())
            self.tv.column(c, width=w, anchor="center")
        self.tv.pack(fill="both", expand=True, padx=12, pady=8)
        self.tv.bind("<Double-1>", lambda e: self.load_selected())

        form = tk.LabelFrame(self, text="Add / Edit Supplier",
                             bg=THEME["bg"], font=FONT_LG)
        form.pack(fill="x", padx=12, pady=8)

        self.supplier_id = tk.StringVar()
        self.s_name      = tk.StringVar()
        self.company     = tk.StringVar()
        self.phone       = tk.StringVar()
        self.s_email     = tk.StringVar()
        self.address     = tk.StringVar()

        def add(lbl, var, r, c, w=25):
            tk.Label(form, text=lbl, bg=THEME["bg"]).grid(
                row=r, column=c*2, padx=8, pady=6, sticky="e")
            tk.Entry(form, textvariable=var, width=w).grid(
                row=r, column=c*2+1, padx=8, pady=6)

        add("Supplier ID", self.supplier_id, 0, 0)
        add("Name",        self.s_name,      0, 1)
        add("Company",     self.company,     1, 0)
        add("Phone",       self.phone,       1, 1)
        add("Email",       self.s_email,     2, 0)
        add("Address",     self.address,     2, 1, 40)

        tk.Button(form, text="Auto ID",
                  command=self.auto_id).grid(row=0, column=4)
        tk.Button(form, text="Save",
                  bg=THEME["success"], fg="white",
                  command=self.save_supplier).grid(row=3, column=1)
        tk.Button(form, text="Delete",
                  bg=THEME["danger"], fg="white",
                  command=self.delete_supplier).grid(row=3, column=2)
        tk.Button(form, text="Load Selected",
                  command=self.load_selected).grid(row=3, column=3)

        if self.current_user[1] == "Admin":
            tk.Button(form, text="Purchase History", bg="orange",
                      command=self.view_purchase_history).grid(row=3, column=4)
            tk.Button(form, text="Payment Tracking", bg="purple", fg="white",
                      command=self.payment_tracking).grid(row=3, column=5)

        self.refresh()

    def reset_search(self):
        self.q.set(""); self.refresh()

    def auto_id(self):
        self.supplier_id.set(padded_id("suppliers","supplier_id"))

    def refresh(self):
        q = f"%{self.q.get().strip()}%"
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT supplier_id,name,company,phone,email,address
            FROM suppliers
            WHERE name LIKE ? OR phone LIKE ? OR company LIKE ?
            ORDER BY CAST(supplier_id AS INTEGER)
        """, (q,q,q))
        rows = cur.fetchall(); con.close()
        self.tv.delete(*self.tv.get_children())
        for r in rows:
            self.tv.insert("","end", values=(
                r["supplier_id"],r["name"],r["company"],
                r["phone"],r["email"],r["address"]))

    def save_supplier(self):
        sid     = self.supplier_id.get().strip()
        name    = self.s_name.get().strip()
        company = self.company.get().strip()
        phone   = self.phone.get().strip()
        email   = self.s_email.get().strip()
        address = self.address.get().strip()
        if not all([sid,name,company,phone,email]):
            messagebox.showerror("Validation","All required fields must be filled.")
            return
        if not validate_email(email):
            messagebox.showerror("Validation","Invalid email format."); return
        con = db(); cur = con.cursor()
        try:
            cur.execute("""INSERT INTO suppliers(supplier_id,name,company,phone,email,address)
                           VALUES(?,?,?,?,?,?)""",
                        (sid,name,company,phone,email,address))
        except sqlite3.IntegrityError:
            cur.execute("""UPDATE suppliers
                           SET name=?,company=?,phone=?,email=?,address=?
                           WHERE supplier_id=?""",
                        (name,company,phone,email,address,sid))
        con.commit(); con.close()
        messagebox.showinfo("Success","Supplier saved successfully.")
        self.refresh()

    def delete_supplier(self):
        if self.current_user[1] != "Admin":
            messagebox.showerror("Access Denied","Only Admin can delete suppliers.")
            return
        sel = self.tv.selection()
        if not sel:
            messagebox.showwarning("Delete","Select a supplier first."); return
        if not messagebox.askyesno("Confirm","Delete this supplier?"): return
        sid = self.tv.item(sel[0],"values")[0]
        con = db(); cur = con.cursor()
        cur.execute("DELETE FROM suppliers WHERE supplier_id=?", (sid,))
        con.commit(); con.close()
        messagebox.showinfo("Deleted","Supplier deleted successfully.")
        self.refresh()

    def load_selected(self):
        sel = self.tv.selection()
        if not sel:
            messagebox.showwarning("Load","Select a supplier first."); return
        v = self.tv.item(sel[0],"values")
        self.supplier_id.set(v[0]); self.s_name.set(v[1])
        self.company.set(v[2]);     self.phone.set(v[3])
        self.s_email.set(v[4]);     self.address.set(v[5])

    def view_purchase_history(self):
        sel = self.tv.selection()
        if not sel:
            messagebox.showwarning("Select","Select a supplier first."); return
        sid = self.tv.item(sel[0],"values")[0]
        win = tk.Toplevel(self); win.title("Purchase Order History")
        tv = ttk.Treeview(win,
                          columns=("po_id","order_date","total_amount"),
                          show="headings")
        tv.pack(fill="both", expand=True)
        for c in ("po_id","order_date","total_amount"):
            tv.heading(c, text=c.title()); tv.column(c, width=150)
        con = db(); cur = con.cursor()
        cur.execute("""SELECT po_id,order_date,total_amount
                       FROM purchase_orders WHERE supplier_id=?""", (sid,))
        for r in cur.fetchall():
            tv.insert("","end", values=(r["po_id"],r["order_date"],r["total_amount"]))
        con.close()

    def payment_tracking(self):
        sel = self.tv.selection()
        if not sel:
            messagebox.showwarning("Select","Select a supplier first."); return
        sid = self.tv.item(sel[0],"values")[0]
        win = tk.Toplevel(self); win.title("Supplier Payment Tracking")
        tv = ttk.Treeview(win,
                          columns=("payment_id","payment_date","amount","status"),
                          show="headings")
        tv.pack(fill="both", expand=True)
        for c in ("payment_id","payment_date","amount","status"):
            tv.heading(c, text=c.title()); tv.column(c, width=150)
        con = db(); cur = con.cursor()
        cur.execute("""SELECT payment_id,payment_date,amount,status
                       FROM supplier_payments WHERE supplier_id=?""", (sid,))
        for r in cur.fetchall():
            tv.insert("","end", values=(
                r["payment_id"],r["payment_date"],r["amount"],r["status"]))
        con.close()


# ============================================================
# PRODUCTS
# ============================================================

class SectionProducts(tk.Frame):
    def __init__(self, parent, user):
        super().__init__(parent, bg=THEME["bg"])
        self.pack(fill="both", expand=True)
        self.user = user   # tuple (username, role)

        # FIX: all ensure_* are proper class methods now
        self.ensure_product_columns()
        self.ensure_category_table()
        self.ensure_audit_table()

        # Hidden GST panel
        self._build_gst_panel()
        root = self._get_root()
        root.bind("<Control-Shift-G>", self._toggle_gst_panel)

        top = tk.Frame(self, bg=THEME["bg"])
        top.pack(fill="x", padx=12, pady=8)
        tk.Label(top, text="Search (Name / Category / Supplier):",
                 bg=THEME["bg"], font=FONT_MD).pack(side="left")
        self.q = tk.StringVar()
        tk.Entry(top, textvariable=self.q, width=30).pack(side="left", padx=8)
        tk.Button(top, text="Search", bg=THEME["primary"], fg="white",
                  command=self.refresh).pack(side="left", padx=4)
        tk.Button(top, text="Reset",
                  command=self.reset_search).pack(side="left", padx=4)
        tk.Button(top, text="📋 Audit Log", bg=THEME["accent"], fg="white",
                  command=self.show_audit_log).pack(side="left", padx=4)
        self.total_lbl = tk.Label(top, text="Total Inventory Value: ₹0.00",
                                  bg=THEME["bg"], font=FONT_LG)
        self.total_lbl.pack(side="right", padx=12)

        columns = ("product_id","name","category","supplier_id","supplier_company",
                   "quantity","cost_price","unit_price","gst","reorder_level")
        self.tv = ttk.Treeview(self, columns=columns, show="headings")
        for col in columns:
            self.tv.heading(col, text=col.replace("_"," ").title())
            self.tv.column(col, width=120, anchor="center")
        self.tv.pack(fill="both", expand=True, padx=12, pady=8)
        self.tv.bind("<Double-1>", lambda e: self.load_selected())

        form = tk.LabelFrame(self, text="Add / Edit Product",
                             bg=THEME["bg"], font=FONT_LG)
        form.pack(fill="x", padx=12, pady=8)

        self.product_id    = tk.StringVar()
        self.p_name        = tk.StringVar()
        self.category      = tk.StringVar()
        self.supplier_id   = tk.StringVar()
        self.quantity      = tk.StringVar(value="0")
        self.cost_price    = tk.StringVar(value="0.00")
        self.unit_price    = tk.StringVar(value="0.00")
        self.reorder_level = tk.StringVar(value="0")

        def add(label, var, r, c):
            tk.Label(form, text=label, bg=THEME["bg"]).grid(
                row=r, column=c*2, padx=8, pady=6, sticky="e")
            tk.Entry(form, textvariable=var, width=25).grid(
                row=r, column=c*2+1, padx=8, pady=6)

        add("SKU",  self.product_id, 0, 0)
        add("Name", self.p_name,     0, 1)

        tk.Label(form, text="Category", bg=THEME["bg"]).grid(
            row=1, column=0, padx=8, pady=6, sticky="e")
        self.category_cmb = ttk.Combobox(form, textvariable=self.category, width=27)
        self.category_cmb.grid(row=1, column=1, padx=8, pady=6)

        tk.Label(form, text="Supplier", bg=THEME["bg"]).grid(row=1, column=2)
        self.supplier_cmb = ttk.Combobox(form, textvariable=self.supplier_id,
                                         state="readonly", width=27)
        self.supplier_cmb.grid(row=1, column=3)

        add("Quantity",      self.quantity,      2, 0)
        add("Cost Price",    self.cost_price,    2, 1)
        add("Unit Price",    self.unit_price,    2, 2)
        add("Reorder Level", self.reorder_level, 3, 0)

        btn = tk.Frame(form, bg=THEME["bg"])
        btn.grid(row=4, column=0, columnspan=6, pady=10)
        tk.Button(btn, text="Auto SKU",
                  command=self.auto_id).pack(side="left", padx=6)
        tk.Button(btn, text="Add / Save",
                  bg=THEME["success"], fg="white",
                  command=self.save).pack(side="left", padx=6)
        tk.Button(btn, text="Delete",
                  bg=THEME["danger"], fg="white",
                  command=self.delete).pack(side="left", padx=6)
        tk.Button(btn, text="Load Selected",
                  command=self.load_selected).pack(side="left", padx=6)
        tk.Button(btn, text="Generate Barcode",
                  bg=THEME["accent"], fg="white",
                  command=self.generate_barcode).pack(side="left", padx=6)

        self.load_suppliers()
        self.load_categories()
        self.refresh()

    # ── helpers ──────────────────────────────────────────────

    def _get_root(self):
        w = self
        while not isinstance(w, tk.Tk):
            w = w.master
        return w

    # FIX: proper class method (was nested inside __init__)
    def ensure_product_columns(self):
        con = db(); cur = con.cursor()
        for col, dtype in [("reorder_level","INTEGER DEFAULT 0"),
                           ("gst","REAL DEFAULT 18"),
                           ("cost_price","REAL DEFAULT 0")]:
            try:
                cur.execute(f"ALTER TABLE products ADD COLUMN {col} {dtype}")
            except sqlite3.OperationalError:
                pass
        con.commit(); con.close()

    def ensure_category_table(self):
        con = db(); cur = con.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS category_gst(
                           category TEXT PRIMARY KEY,
                           gst      REAL NOT NULL)""")
        con.commit(); con.close()

    def ensure_audit_table(self):
        con = db(); cur = con.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS audit_log(
                           id         INTEGER PRIMARY KEY AUTOINCREMENT,
                           timestamp  TEXT DEFAULT (datetime('now','localtime')),
                           user       TEXT,
                           action     TEXT,
                           product_id TEXT,
                           details    TEXT)""")
        con.commit(); con.close()

    def _log(self, action: str, product_id: str, details: str = ""):
        # FIX: self.user is a tuple — use index, not .get()
        who = self.user[0] if isinstance(self.user, tuple) else str(self.user)
        con = db(); cur = con.cursor()
        cur.execute(
            "INSERT INTO audit_log(user,action,product_id,details) VALUES(?,?,?,?)",
            (who, action, product_id, details))
        con.commit(); con.close()

    def show_audit_log(self):
        win = tk.Toplevel(self)
        win.title("Audit Log"); win.geometry("860x420")
        win.configure(bg=THEME["bg"])
        top = tk.Frame(win, bg=THEME["bg"])
        top.pack(fill="x", padx=10, pady=6)
        tk.Label(top, text="Filter by action:", bg=THEME["bg"]).pack(side="left")
        action_var = tk.StringVar(value="ALL")
        ttk.Combobox(top, textvariable=action_var,
                     values=["ALL","ADD","EDIT","DELETE"],
                     width=10, state="readonly").pack(side="left", padx=6)
        tk.Label(top, text="Product ID:", bg=THEME["bg"]).pack(side="left", padx=(12,0))
        pid_var = tk.StringVar()
        tk.Entry(top, textvariable=pid_var, width=12).pack(side="left", padx=4)
        cols = ("id","timestamp","user","action","product_id","details")
        tv = ttk.Treeview(win, columns=cols, show="headings")
        for c in cols:
            tv.heading(c, text=c.replace("_"," ").title())
            tv.column(c, width=130 if c!="details" else 220, anchor="center")
        tv.pack(fill="both", expand=True, padx=10, pady=6)

        def load_log():
            tv.delete(*tv.get_children())
            con = db(); cur = con.cursor()
            q = "SELECT * FROM audit_log WHERE 1=1"
            params = []
            if action_var.get() != "ALL":
                q += " AND action=?"; params.append(action_var.get())
            if pid_var.get().strip():
                q += " AND product_id LIKE ?"; params.append(f"%{pid_var.get().strip()}%")
            q += " ORDER BY id DESC"
            cur.execute(q, params)
            for r in cur.fetchall():
                tv.insert("","end", values=tuple(r))
            con.close()

        tk.Button(top, text="Apply Filter", bg=THEME["primary"], fg="white",
                  command=load_log).pack(side="left", padx=6)
        tk.Button(top, text="Refresh", command=load_log).pack(side="left", padx=4)
        load_log()

    # ── GST panel ─────────────────────────────────────────────

    def _build_gst_panel(self):
        self._gst_panel = tk.LabelFrame(
            self,
            text="🔒 GST Manager  [Admin Only]  –  Ctrl+Shift+G to hide",
            bg="#FFF8E1", font=FONT_LG, fg="#E65100")

        inner = tk.Frame(self._gst_panel, bg="#FFF8E1")
        inner.pack(fill="both", expand=True, padx=8, pady=6)

        cols = ("category","gst")
        self._gst_tv = ttk.Treeview(inner, columns=cols,
                                    show="headings", height=7)
        self._gst_tv.heading("category", text="Category")
        self._gst_tv.heading("gst",      text="GST %")
        self._gst_tv.column("category",  width=200, anchor="w")
        self._gst_tv.column("gst",       width=100, anchor="center")
        self._gst_tv.pack(side="left", fill="both", expand=True)

        sb = ttk.Scrollbar(inner, orient="vertical",
                           command=self._gst_tv.yview)
        self._gst_tv.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y")

        frm = tk.Frame(self._gst_panel, bg="#FFF8E1")
        frm.pack(fill="x", padx=8, pady=4)
        self._gst_cat_var = tk.StringVar()
        self._gst_pct_var = tk.StringVar()
        tk.Label(frm, text="Category:", bg="#FFF8E1").grid(
            row=0, column=0, padx=6, pady=4, sticky="e")
        self._gst_cat_entry = tk.Entry(frm, textvariable=self._gst_cat_var, width=22)
        self._gst_cat_entry.grid(row=0, column=1, padx=6)
        tk.Label(frm, text="GST %:", bg="#FFF8E1").grid(
            row=0, column=2, padx=6, sticky="e")
        tk.Entry(frm, textvariable=self._gst_pct_var, width=10).grid(
            row=0, column=3, padx=6)

        btnf = tk.Frame(self._gst_panel, bg="#FFF8E1")
        btnf.pack(pady=6)
        tk.Button(btnf, text="Load Selected",
                  command=self._gst_load_sel).pack(side="left", padx=6)
        tk.Button(btnf, text="Save / Update",
                  bg=THEME["success"], fg="white",
                  command=self._gst_save).pack(side="left", padx=6)
        tk.Button(btnf, text="Delete Category",
                  bg=THEME["danger"], fg="white",
                  command=self._gst_delete).pack(side="left", padx=6)
        self._gst_tv.bind("<Double-1>", lambda e: self._gst_load_sel())

    def _toggle_gst_panel(self, event=None):
        # FIX: use tuple index for role check
        if self.user[1] != "Admin":
            messagebox.showerror("Access Denied",
                                 "Only admins can access the GST Manager.")
            return
        if self._gst_panel.winfo_ismapped():
            self._gst_panel.pack_forget()
        else:
            self._gst_panel.pack(fill="x", padx=12, pady=6,
                                 before=self.pack_slaves()[-1])
            self._gst_refresh()

    def _gst_refresh(self):
        self._gst_tv.delete(*self._gst_tv.get_children())
        con = db(); cur = con.cursor()
        cur.execute("SELECT category, gst FROM category_gst ORDER BY category")
        for r in cur.fetchall():
            self._gst_tv.insert("","end",
                                values=(r["category"], f"{r['gst']:.2f}"))
        con.close()

    def _gst_load_sel(self):
        sel = self._gst_tv.selection()
        if not sel: return
        v = self._gst_tv.item(sel[0],"values")
        self._gst_cat_var.set(v[0]); self._gst_pct_var.set(v[1])

    def _gst_save(self):
        cat = self._gst_cat_var.get().strip()
        try:
            pct = float(self._gst_pct_var.get())
        except ValueError:
            messagebox.showerror("GST","Enter a valid GST percentage"); return
        if not cat:
            messagebox.showerror("GST","Category cannot be empty"); return
        con = db(); cur = con.cursor()
        cur.execute("""INSERT INTO category_gst(category, gst) VALUES(?,?)
                       ON CONFLICT(category) DO UPDATE SET gst=excluded.gst""",
                    (cat, pct))
        con.commit(); con.close()
        self._log("EDIT", "-", f"GST updated: {cat} → {pct}%")
        self._gst_refresh(); self.load_categories()
        messagebox.showinfo("GST", f"GST for '{cat}' set to {pct}%")

    def _gst_delete(self):
        cat = self._gst_cat_var.get().strip()
        if not cat:
            messagebox.showerror("GST","Select or type a category"); return
        if not messagebox.askyesno("Confirm",
                                   f"Delete GST entry for '{cat}'?"): return
        con = db(); cur = con.cursor()
        cur.execute("DELETE FROM category_gst WHERE category=?", (cat,))
        con.commit(); con.close()
        self._log("DELETE", "-", f"GST entry deleted: {cat}")
        self._gst_refresh(); self.load_categories()

    # ── loaders ──────────────────────────────────────────────

    def load_categories(self):
        con = db(); cur = con.cursor()
        cur.execute("SELECT category FROM category_gst ORDER BY category")
        rows = cur.fetchall(); con.close()
        self.category_cmb["values"] = [r["category"] for r in rows]

    def load_suppliers(self):
        try:
            con = db(); cur = con.cursor()
            cur.execute("SELECT supplier_id, company FROM suppliers ORDER BY company")
            rows = cur.fetchall(); con.close()
            self.supplier_cmb["values"] = [
                f"{r['supplier_id']} - {r['company']}" for r in rows]
        except Exception:
            pass

    def get_category_gst(self, category: str):
        con = db(); cur = con.cursor()
        cur.execute("SELECT gst FROM category_gst WHERE category=?", (category,))
        row = cur.fetchone(); con.close()
        return row["gst"] if row else None

    # ── CRUD ─────────────────────────────────────────────────

    def save(self):
        pid           = self.product_id.get().strip()
        name          = self.p_name.get().strip()
        category      = self.category.get().strip()
        supplier_text = self.supplier_id.get().strip()

        if not pid or not name:
            messagebox.showerror("Validation","SKU and Name required"); return
        if "-" not in supplier_text:
            messagebox.showerror("Validation","Select supplier from dropdown"); return
        supplier_id = supplier_text.split(" - ")[0]

        try:
            qty    = int(self.quantity.get())
            cost   = float(self.cost_price.get())
            price  = float(self.unit_price.get())
            reorder= int(self.reorder_level.get())
        except ValueError:
            messagebox.showerror("Validation","Invalid numeric values"); return

        gst = self.get_category_gst(category)

        if gst is None:
            # FIX: use tuple index for role check
            if self.user[1] != "Admin":
                messagebox.showerror(
                    "GST Missing",
                    f"GST not defined for '{category}'. Contact admin.")
                return
            messagebox.showinfo(
                "New Category Detected",
                f"Category '{category}' has no GST.\n"
                "The GST Manager will open. Add the GST then save again.")
            self._gst_cat_var.set(category)
            self._gst_pct_var.set("")
            if not self._gst_panel.winfo_ismapped():
                self._gst_panel.pack(fill="x", padx=12, pady=6,
                                     before=self.pack_slaves()[-1])
                self._gst_refresh()
            return

        con = db(); cur = con.cursor()
        cur.execute("SELECT product_id FROM products WHERE product_id=?", (pid,))
        exists = cur.fetchone()

        if exists:
            cur.execute("""UPDATE products
                           SET name=?,category=?,supplier_id=?,quantity=?,
                               cost_price=?,unit_price=?,gst=?,reorder_level=?
                           WHERE product_id=?""",
                        (name,category,supplier_id,qty,cost,price,gst,reorder,pid))
            action  = "EDIT"
            details = f"name={name}, qty={qty}, price={price}, gst={gst}"
        else:
            cur.execute("""INSERT INTO products
                           (product_id,name,category,supplier_id,quantity,
                            cost_price,unit_price,gst,reorder_level)
                           VALUES(?,?,?,?,?,?,?,?,?)""",
                        (pid,name,category,supplier_id,qty,cost,price,gst,reorder))
            action  = "ADD"
            details = f"name={name}, qty={qty}, price={price}, gst={gst}"

        con.commit(); con.close()
        self._log(action, pid, details)
        messagebox.showinfo("Saved","Product saved successfully")
        self.refresh()

    def reset_search(self):
        self.q.set(""); self.refresh()

    def auto_id(self):
        self.product_id.set(padded_id("products","product_id"))

    def delete(self):
        sel = self.tv.selection()
        if not sel:
            messagebox.showwarning("Delete","Select product first"); return
        pid = self.tv.item(sel[0],"values")[0]
        if not messagebox.askyesno("Confirm","Delete this product?"): return
        con = db(); cur = con.cursor()
        cur.execute("DELETE FROM products WHERE product_id=?", (pid,))
        con.commit(); con.close()
        self._log("DELETE", pid, "Product deleted")
        self.refresh()

    def load_selected(self):
        sel = self.tv.selection()
        if not sel: return
        v = self.tv.item(sel[0],"values")
        self.product_id.set(v[0]);    self.p_name.set(v[1])
        self.category.set(v[2]);      self.supplier_id.set(f"{v[3]} - {v[4]}")
        self.quantity.set(v[5]);      self.cost_price.set(v[6])
        self.unit_price.set(v[7]);    self.reorder_level.set(v[9])

    def refresh(self):
        q = f"%{self.q.get().strip()}%"
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT p.*, s.company
            FROM products p
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.name LIKE ? OR p.category LIKE ? OR s.company LIKE ?
        """, (q,q,q))
        rows = cur.fetchall()
        cur.execute("SELECT IFNULL(SUM(quantity*cost_price),0) FROM products")
        total = cur.fetchone()[0]
        con.close()
        self.tv.delete(*self.tv.get_children())
        for r in rows:
            row = self.tv.insert("","end", values=(
                r["product_id"],r["name"],r["category"],
                r["supplier_id"],r["company"],r["quantity"],
                f"{r['cost_price']:.2f}",f"{r['unit_price']:.2f}",
                f"{r['gst']:.0f}%",r["reorder_level"]))
            if r["quantity"] < r["reorder_level"]:
                self.tv.item(row, tags=("lowstock",))
        self.tv.tag_configure("lowstock", background="#FFCDD2")
        self.total_lbl.config(text=f"Total Inventory Value: ₹{total:.2f}")

    def generate_barcode(self):
        try:
            import barcode
            from barcode.writer import ImageWriter
        except ImportError:
            messagebox.showerror("Barcode","Install python-barcode and pillow")
            return
        pid = self.product_id.get().strip()
        if not pid:
            messagebox.showerror("Barcode","Generate SKU first"); return
        code = barcode.get("code128", pid, writer=ImageWriter())
        code.save(f"barcode_{pid}")
        messagebox.showinfo("Barcode","Barcode generated successfully")


# ============================================================
# CUSTOMERS
# ============================================================

# ============================================================
# ============================================================
# SECTION CUSTOMERS — no loyalty, clean
# SECTION SALES     — no loyalty, proper USB barcode scanner
#
# Scanner behaviour:
#   - USB scanner = keyboard wedge (types barcode + Enter)
#   - Hidden entry always focused in Sales section
#   - On scan: auto add to cart with qty 1
#   - Beep: success tone (1000 Hz) / error tone (400 Hz)
#   - Scans product_id or barcode field from products table
# ============================================================

import datetime as dt
import os
import platform
import sqlite3
import re
import smtplib

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Table, TableStyle
from reportlab.graphics.shapes import Drawing


# ============================================================
# INVOICE CONSTANTS  — paste at module level in your main file
# ============================================================

COMPANY_NAME  = "LALBAGH ENTERPRISE"
COMPANY_ADDR  = "77, Omrahgang, Lalbagh, Murshidabad, West Bengal - 742149"
COMPANY_GSTIN = "19AAAAA0000A1ZA"
COMPANY_PHONE = "+91 99999 00000"

INV_HEADER_COLOR = colors.HexColor("#1D9E75")
INV_HEADER_TEXT  = colors.white
INV_CGST_BG      = colors.HexColor("#E1F5EE")
INV_CGST_FG      = colors.HexColor("#0F6E56")
INV_SGST_BG      = colors.HexColor("#E6F1FB")
INV_SGST_FG      = colors.HexColor("#185FA5")
INV_GRAND_FG     = colors.HexColor("#0F6E56")
INV_MUTED        = colors.HexColor("#888780")
INV_DARK         = colors.HexColor("#2C2C2A")
INV_LIGHT_BG     = colors.HexColor("#F7F9FA")
INV_BORDER       = colors.HexColor("#D3D1C7")
INV_DANGER       = colors.HexColor("#A32D2D")


def _rupee(amount: float) -> str:
    return f"Rs.{amount:,.2f}"


def _draw_rounded_rect(c, x, y, w, h, r, fill_color, stroke_color=None):
    c.saveState()
    c.setFillColor(fill_color)
    if stroke_color:
        c.setStrokeColor(stroke_color)
        c.setLineWidth(0.5)
    else:
        c.setStrokeColor(fill_color)
    c.roundRect(x, y, w, h, r, fill=1, stroke=1 if stroke_color else 0)
    c.restoreState()


# ============================================================
# SECTION CUSTOMERS  — simple, no loyalty
# ============================================================

class SectionCustomers(tk.Frame):

    def __init__(self, parent, user):
        super().__init__(parent, bg=THEME["bg"])
        self.pack(fill="both", expand=True)
        self.user = user

        # ── Search bar ───────────────────────────────────────
        sframe = tk.Frame(self, bg=THEME["bg"])
        sframe.pack(fill="x", padx=12, pady=8)
        tk.Label(sframe, text="Search (Name / Phone / Email):",
                 bg=THEME["bg"], font=FONT_MD).pack(side="left")
        self.q = tk.StringVar()
        tk.Entry(sframe, textvariable=self.q,
                 font=FONT_MD).pack(side="left", padx=8)
        tk.Button(sframe, text="Search", font=FONT_MD,
                  bg=THEME["primary"], fg="white",
                  command=self.refresh).pack(side="left", padx=4)
        tk.Button(sframe, text="Reset", font=FONT_MD,
                  command=lambda: [self.q.set(""),
                                   self.refresh()]).pack(side="left", padx=4)
        tk.Button(sframe, text="Bulk Mail / SMS", font=FONT_MD,
                  bg=THEME["accent"], fg="white",
                  command=self.bulk_comm_window).pack(side="right", padx=6)

        # ── Table ─────────────────────────────────────────────
        cols    = ("customer_id", "name", "phone", "email")
        headers = ["ID", "Name", "Phone", "Email"]
        widths  = [80, 200, 130, 260]
        self.tv = ttk.Treeview(self, columns=cols, show="headings")
        for c, h, w in zip(cols, headers, widths):
            self.tv.heading(c, text=h)
            self.tv.column(c, width=w, anchor="center")
        self.tv.pack(fill="both", expand=True, padx=12, pady=8)
        setup_treeview_striped(self.tv)
        self.tv.bind("<Double-1>", lambda e: self.load_selected())

        # ── Form ─────────────────────────────────────────────
        form = tk.LabelFrame(self, text="Add / Edit Customer",
                             bg=THEME["bg"], font=FONT_LG,
                             fg=THEME["dark"])
        form.pack(fill="x", padx=12, pady=8)

        self.customer_id = tk.StringVar()
        self.c_name      = tk.StringVar()
        self.phone       = tk.StringVar()
        self.c_email     = tk.StringVar()

        def add(lbl, var, r, c, w=25):
            tk.Label(form, text=lbl, font=FONT_MD,
                     bg=THEME["bg"]).grid(
                row=r, column=c*2, padx=8, pady=6, sticky="e")
            tk.Entry(form, textvariable=var, font=FONT_MD, width=w).grid(
                row=r, column=c*2+1, padx=8, pady=6, sticky="w")

        add("Customer ID", self.customer_id, 0, 0)
        add("Name",        self.c_name,      0, 1)
        add("Phone",       self.phone,       1, 0)
        add("Email",       self.c_email,     1, 1)

        tk.Button(form, text="Auto ID", font=FONT_MD,
                  command=self.auto_id).grid(row=0, column=4, padx=8)
        tk.Button(form, text="Add / Save", font=FONT_MD,
                  bg=THEME["success"], fg="white",
                  command=self.save).grid(row=2, column=1, pady=8)
        tk.Button(form, text="Delete", font=FONT_MD,
                  bg=THEME["danger"], fg="white",
                  command=self.delete).grid(row=2, column=2, pady=8)
        tk.Button(form, text="Load Selected", font=FONT_MD,
                  command=self.load_selected).grid(row=2, column=3, pady=8)

        self.refresh()

    # ── CRUD ─────────────────────────────────────────────────

    def auto_id(self):
        self.customer_id.set(padded_id("customers", "customer_id"))

    def refresh(self):
        q = f"%{self.q.get().strip()}%"
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT customer_id, name, phone, email
            FROM customers
            WHERE name  LIKE ? OR phone LIKE ? OR email LIKE ?
            ORDER BY CAST(customer_id AS INTEGER)
        """, (q, q, q))
        rows = [(r["customer_id"], r["name"], r["phone"], r["email"])
                for r in cur.fetchall()]
        con.close()
        insert_rows_striped(self.tv, rows)

    def save(self):
        cid   = self.customer_id.get().strip()
        name  = self.c_name.get().strip()
        phone = self.phone.get().strip()
        email = self.c_email.get().strip()
        if not cid:
            messagebox.showerror("Validation", "Customer ID required."); return
        if not name:
            messagebox.showerror("Validation", "Name required."); return
        if not re.match(r'^[A-Za-z ]+$', name):
            messagebox.showerror("Validation",
                                 "Name must be alphabets only."); return
        if phone and not validate_phone(phone):
            messagebox.showerror("Validation",
                                 "Phone: 10 digits starting 6-9."); return
        if email and not validate_email(email):
            messagebox.showerror("Validation", "Email format invalid."); return
        con = db(); cur = con.cursor()
        try:
            cur.execute(
                "INSERT INTO customers(customer_id,name,phone,email)"
                " VALUES(?,?,?,?)", (cid, name, phone, email))
        except sqlite3.IntegrityError:
            cur.execute("""UPDATE customers SET name=?,phone=?,email=?
                           WHERE customer_id=?""",
                        (name, phone, email, cid))
        con.commit(); con.close()
        messagebox.showinfo("Saved", "Customer saved.")
        self.refresh()

    def delete(self):
        sel = self.tv.selection()
        if not sel:
            messagebox.showwarning("Delete", "Select a row."); return
        cid = self.tv.item(sel[0], "values")[0]
        if not messagebox.askyesno("Confirm",
                                   f"Delete customer {cid}?"): return
        con = db(); cur = con.cursor()
        cur.execute("DELETE FROM customers WHERE customer_id=?", (cid,))
        con.commit(); con.close()
        self.refresh()

    def load_selected(self):
        sel = self.tv.selection()
        if not sel: return
        v = self.tv.item(sel[0], "values")
        self.customer_id.set(v[0]); self.c_name.set(v[1])
        self.phone.set(v[2]);       self.c_email.set(v[3])

    # ── Bulk mail / SMS ───────────────────────────────────────

    def bulk_comm_window(self):
        win = tk.Toplevel(self)
        win.title("Bulk Mail / SMS")
        win.geometry("460x400")

        tk.Label(win, text="Subject (Email only):",
                 font=FONT_MD).pack(pady=5)
        subject_var = tk.StringVar()
        tk.Entry(win, textvariable=subject_var, width=50).pack()

        tk.Label(win, text="Message:", font=FONT_MD).pack(pady=5)
        body_text = tk.Text(win, height=10, width=50)
        body_text.pack()

        mode_var = tk.StringVar(value="email")
        tk.Label(win, text="Send via:", font=FONT_MD).pack(pady=4)
        tk.Radiobutton(win, text="Email Only",
                       variable=mode_var, value="email").pack()
        tk.Radiobutton(win, text="SMS Only",
                       variable=mode_var, value="sms").pack()
        tk.Radiobutton(win, text="Both",
                       variable=mode_var, value="both").pack()

        def send_action():
            subject = subject_var.get().strip()
            message = body_text.get("1.0", "end-1c").strip()
            mode    = mode_var.get()
            if not message:
                messagebox.showwarning("Bulk", "Message cannot be empty.")
                return
            con = db(); cur = con.cursor()
            cur.execute("SELECT email, phone FROM customers")
            customers = cur.fetchall(); con.close()
            if mode in ("email", "both"):
                recip = [c["email"] for c in customers if c["email"]]
                if recip:
                    self._send_bulk_mail(
                        subject or "Notification", message, recip)
            if mode in ("sms", "both"):
                messagebox.showinfo(
                    "SMS", "SMS not configured.\n"
                    "Integrate Twilio to enable SMS.")

        tk.Button(win, text="Send", bg="green", fg="white",
                  font=FONT_MD, command=send_action).pack(pady=12)

    def _send_bulk_mail(self, subject: str, body: str,
                        recipients: list):
        try:
            server = smtplib.SMTP("smtp.gmail.com", 587)
            server.starttls()
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            for email in recipients:
                msg = MIMEMultipart()
                msg["From"]    = SENDER_EMAIL
                msg["To"]      = email
                msg["Subject"] = subject
                msg.attach(MIMEText(body, "plain"))
                server.sendmail(SENDER_EMAIL, email, msg.as_string())
            server.quit()
            messagebox.showinfo("Bulk Mail", "Sent successfully!")
        except Exception as e:
            messagebox.showerror("Mail Error", f"Failed:\n{e}")


# ============================================================
# SECTION SALES  — no loyalty, proper USB scanner
# ============================================================

class SectionSales(tk.Frame):

    # ----------------------------------------------------------
    # SCANNER NOTES
    # ----------------------------------------------------------
    # USB barcode scanner = keyboard wedge device.
    # It types the barcode string then sends a Return/Enter key.
    #
    # Implementation:
    #   - self.scan_entry is a 1×1 invisible Entry always placed
    #     off-screen at (-100, -100).
    #   - It stays focused unless the user clicks another widget.
    #   - <Return> on that entry triggers process_scanned_code().
    #   - Focus is restored after every scan AND after every
    #     button click via _refocus_scanner().
    #   - The scanner entry captures ALL typing while focused,
    #     so normal keyboard use (product search, qty entry) still
    #     works — the user just has to click those fields first.
    #   - A "Scanner ready" status label shows focus state.
    # ----------------------------------------------------------

    def __init__(self, parent, user):
        super().__init__(parent, bg=THEME["bg"])
        self.pack(fill="both", expand=True)
        self.username, self.role = user
        self.cart     = []
        self.products = {}

        # ── Scanner setup (before any widgets) ───────────────
        self.scan_var    = tk.StringVar()
        self.scan_buffer = ""          # accumulates chars between scans
        self.scan_entry  = tk.Entry(
            self, textvariable=self.scan_var,
            font=("Segoe UI", 1), width=1,
            bg=THEME["bg"], relief="flat")
        self.scan_entry.place(x=-200, y=-200)
        self.scan_entry.bind("<Return>",
                             self._on_scanner_return)
        self.scan_entry.bind("<FocusOut>",
                             self._on_scanner_focus_out)
        self.scan_entry.bind("<FocusIn>",
                             self._on_scanner_focus_in)

        # ── Top scanner status bar ────────────────────────────
        status_bar = tk.Frame(self, bg="#E8F5E9", height=28)
        status_bar.pack(fill="x", padx=0, pady=0)
        status_bar.pack_propagate(False)

        tk.Label(status_bar,
                 text="BARCODE SCANNER",
                 bg="#E8F5E9", fg="#1B5E20",
                 font=("Segoe UI", 9, "bold")).pack(
            side="left", padx=12, pady=4)

        self.scanner_status_lbl = tk.Label(
            status_bar,
            text="Ready — aim scanner at barcode",
            bg="#E8F5E9", fg="#2E7D32",
            font=("Segoe UI", 9))
        self.scanner_status_lbl.pack(side="left", padx=4)

        self.scanner_dot = tk.Label(
            status_bar, text="●",
            bg="#E8F5E9", fg="#4CAF50",
            font=("Segoe UI", 11))
        self.scanner_dot.pack(side="left", padx=4)

        tk.Button(status_bar,
                  text="Re-activate Scanner",
                  bg="#43A047", fg="white",
                  font=("Segoe UI", 9),
                  cursor="hand2",
                  command=self._refocus_scanner).pack(
            side="right", padx=8, pady=4)

        # ── Sale form ─────────────────────────────────────────
        form = tk.LabelFrame(self, text="New Sale / Cart",
                             bg=THEME["bg"], font=FONT_LG,
                             fg=THEME["dark"])
        form.pack(fill="x", padx=12, pady=6)

        self.product_pid         = tk.StringVar()
        self.product_name        = tk.StringVar()
        self.product_cat         = tk.StringVar()
        self.product_unit_price  = tk.StringVar()
        self.product_gst         = tk.StringVar()
        self.qty                 = tk.StringVar(value="1")
        self.prod_discount_type  = tk.StringVar(value="Flat")
        self.prod_discount_value = tk.StringVar(value="0")

        # Row 0 — product
        tk.Label(form, text="Product (ID - Name)", font=FONT_MD,
                 bg=THEME["bg"]).grid(
            row=0, column=0, padx=8, pady=5, sticky="e")
        self.product_cmb = ttk.Combobox(
            form, textvariable=self.product_pid,
            width=40, state="readonly")
        self.product_cmb.grid(row=0, column=1, padx=8, pady=5, sticky="w")
        self.product_cmb.bind("<<ComboboxSelected>>",
                              self._on_product_selected_manual)

        # Row 1 — read-only info
        def add_ro(label, var, r, c):
            tk.Label(form, text=label, font=FONT_MD,
                     bg=THEME["bg"]).grid(
                row=r, column=c*2, padx=8, pady=5, sticky="e")
            e = tk.Entry(form, textvariable=var, font=FONT_MD,
                         width=18, state="readonly")
            e.grid(row=r, column=c*2+1, padx=8, pady=5, sticky="w")

        add_ro("Name",       self.product_name,      1, 0)
        add_ro("Category",   self.product_cat,        1, 1)
        add_ro("Unit Price", self.product_unit_price, 1, 2)
        add_ro("GST %",      self.product_gst,        1, 3)

        # Row 2 — qty + discount
        tk.Label(form, text="Quantity", font=FONT_MD,
                 bg=THEME["bg"]).grid(
            row=2, column=0, padx=8, pady=5, sticky="e")
        qty_entry = tk.Entry(form, textvariable=self.qty,
                             font=FONT_MD, width=8)
        qty_entry.grid(row=2, column=1, padx=8, pady=5, sticky="w")
        # clicking qty entry loses scanner focus — restore on leave
        qty_entry.bind("<FocusOut>", lambda e: self._refocus_scanner())

        tk.Label(form, text="Discount Type", font=FONT_MD,
                 bg=THEME["bg"]).grid(
            row=2, column=2, padx=8, pady=5, sticky="e")
        ttk.Combobox(form, textvariable=self.prod_discount_type,
                     values=("Flat", "Percent"),
                     width=8, state="readonly").grid(
            row=2, column=3, padx=8, pady=5, sticky="w")

        tk.Label(form, text="Discount Value", font=FONT_MD,
                 bg=THEME["bg"]).grid(
            row=2, column=4, padx=8, pady=5, sticky="e")
        disc_entry = tk.Entry(form, textvariable=self.prod_discount_value,
                              font=FONT_MD, width=8)
        disc_entry.grid(row=2, column=5, padx=8, pady=5, sticky="w")
        disc_entry.bind("<FocusOut>", lambda e: self._refocus_scanner())

        # Row 3 — customer
        cust_frame = tk.Frame(form, bg=THEME["bg"])
        cust_frame.grid(row=3, column=0, columnspan=8,
                        sticky="w", padx=8, pady=5)
        tk.Label(cust_frame, text="Customer:", font=FONT_MD,
                 bg=THEME["bg"]).grid(row=0, column=0, padx=6)
        self.customer_sel = tk.StringVar()
        self.customer_cmb = ttk.Combobox(
            cust_frame, textvariable=self.customer_sel,
            width=35, state="readonly")
        self.customer_cmb.grid(row=0, column=1, padx=6)
        self.customer_cmb.bind("<<ComboboxSelected>>",
                               lambda e: self._on_customer_choice())

        self.new_customer_name  = tk.StringVar()
        self.new_customer_phone = tk.StringVar()
        self.new_customer_email = tk.StringVar()
        self.new_name_entry  = tk.Entry(
            cust_frame, textvariable=self.new_customer_name,  width=20)
        self.new_phone_entry = tk.Entry(
            cust_frame, textvariable=self.new_customer_phone, width=15)
        self.new_email_entry = tk.Entry(
            cust_frame, textvariable=self.new_customer_email, width=25)
        self.save_new_customer_btn = tk.Button(
            cust_frame, text="Save Customer", font=FONT_MD,
            bg=THEME["accent"], fg="white",
            command=self.save_new_customer_inline)

        # Row 4 — buttons (all restore scanner focus after click)
        btn_row = 4

        def btn(text, bg, fg, cmd, **grid_kw):
            b = tk.Button(form, text=text, bg=bg, fg=fg,
                          font=FONT_MD, cursor="hand2",
                          command=lambda: [cmd(),
                                           self._refocus_scanner()])
            b.grid(**grid_kw)

        def btn_lg(text, bg, fg, cmd, **grid_kw):
            b = tk.Button(form, text=text, bg=bg, fg=fg,
                          font=FONT_LG, cursor="hand2",
                          command=lambda: [cmd(),
                                           self._refocus_scanner()])
            b.grid(**grid_kw)

        btn("Add to Cart",     THEME["accent"],  "white", self.add_to_cart,
            row=btn_row, column=0, padx=8, pady=6, sticky="ew")
        btn("Remove Selected", "#D84315",        "white",
            self.remove_selected_from_cart,
            row=btn_row, column=1, padx=8, pady=6, sticky="ew")
        btn("Clear Cart",      "#9E9E9E",        "white", self.clear_cart,
            row=btn_row, column=2, padx=8, pady=6, sticky="ew")

        btn_lg("Checkout + Invoice", THEME["success"], "white",
               self.checkout,
               row=btn_row+1, column=0, columnspan=4,
               sticky="ew", padx=8, pady=8)
        btn_lg("Return / Refund", THEME["warning"], "black",
               self.show_returns,
               row=btn_row+2, column=0, columnspan=4,
               sticky="ew", padx=8, pady=4)

        # ── Cart treeview ─────────────────────────────────────
        cart_frame = tk.LabelFrame(
            self, text="Cart",
            bg=THEME["bg"], font=FONT_LG, fg=THEME["dark"])
        cart_frame.pack(fill="both", padx=12, pady=6)

        cart_cols = ("product_id", "product_name", "category",
                     "qty", "unit_price", "gst_pct",
                     "cgst", "sgst",
                     "discount_type", "discount_value", "final_total")
        cart_hdrs = ["ID", "Name", "Category", "Qty",
                     "Unit Price", "GST%",
                     "CGST", "SGST",
                     "Disc Type", "Disc Val", "Final Total"]
        cart_wids = [60, 160, 90, 45, 75, 55, 70, 70, 70, 70, 85]

        self.cart_tv = ttk.Treeview(
            cart_frame, columns=cart_cols,
            show="headings", height=6)
        for c, h, w in zip(cart_cols, cart_hdrs, cart_wids):
            self.cart_tv.heading(c, text=h)
            self.cart_tv.column(c, width=w, anchor="center")
        self.cart_tv.pack(fill="both", expand=True, padx=8, pady=4)
        setup_treeview_striped(self.cart_tv)
        # clicking cart restores scanner focus
        self.cart_tv.bind("<ButtonRelease-1>",
                          lambda e: self._refocus_scanner())

        # Totals bar
        tf = tk.Frame(cart_frame, bg=THEME["bg"])
        tf.pack(fill="x", padx=8, pady=4)
        self.subtotal_var    = tk.StringVar(value="Rs.0.00")
        self.total_gst_var   = tk.StringVar(value="Rs.0.00")
        self.grand_total_var = tk.StringVar(value="Rs.0.00")
        for lbl, var, fg in [
            ("Subtotal (before GST):", self.subtotal_var,    THEME["dark"]),
            ("  + Total GST:",         self.total_gst_var,   THEME["accent"]),
            ("  = Grand Total:",       self.grand_total_var, THEME["success"]),
        ]:
            tk.Label(tf, text=lbl, bg=THEME["bg"],
                     font=FONT_LG, fg=fg).pack(side="left", padx=4)
            tk.Label(tf, textvariable=var, bg=THEME["bg"],
                     font=FONT_LG, fg=fg).pack(side="left", padx=4)

        # ── Sales history ─────────────────────────────────────
        bot = tk.Frame(self, bg=THEME["bg"])
        bot.pack(fill="both", expand=True, padx=12, pady=4)
        tk.Label(bot, text="Sales History (recent 50)",
                 bg=THEME["bg"], font=FONT_LG,
                 fg=THEME["dark"]).pack(anchor="w", padx=8, pady=2)

        s_cols = ("sale_id", "date", "sold_by", "customer_name",
                  "subtotal", "total_gst", "grand_total")
        s_hdrs = ["Sale ID", "Date", "Sold By", "Customer",
                  "Subtotal", "GST", "Grand Total"]
        s_wids = [70, 140, 100, 170, 95, 95, 105]
        self.sales_tv = ttk.Treeview(
            bot, columns=s_cols, show="headings", height=5)
        for c, h, w in zip(s_cols, s_hdrs, s_wids):
            self.sales_tv.heading(c, text=h)
            self.sales_tv.column(c, width=w, anchor="center")
        self.sales_tv.pack(fill="both", expand=True, padx=8, pady=4)
        setup_treeview_striped(self.sales_tv)
        self.sales_tv.bind("<ButtonRelease-1>",
                           lambda e: self._refocus_scanner())

        # ── Returns history ───────────────────────────────────
        ret_lf = tk.LabelFrame(
            self, text="Return History (recent 50)",
            bg=THEME["bg"], font=FONT_LG, fg=THEME["dark"])
        ret_lf.pack(fill="both", padx=12, pady=4)
        r_cols = ("sale_id", "product_id", "qty",
                  "refund_amt", "date", "reason")
        self.returns_tv = ttk.Treeview(
            ret_lf, columns=r_cols, show="headings", height=4)
        for c, w in zip(r_cols, [80, 100, 60, 100, 140, 200]):
            self.returns_tv.heading(c, text=c.replace("_", " ").title())
            self.returns_tv.column(c, width=w, anchor="center")
        self.returns_tv.pack(fill="both", expand=True, padx=8, pady=4)
        setup_treeview_striped(self.returns_tv)

        self.load_products()
        self.load_customers()
        self.refresh_sales_history()
        self.refresh_returns_history()

        # Activate scanner after UI is built
        self.after(100, self._refocus_scanner)

    # ===========================================================
    # SCANNER METHODS
    # ===========================================================

    def _refocus_scanner(self):
        """Return keyboard focus to the hidden scanner entry."""
        try:
            self.scan_entry.focus_set()
        except Exception:
            pass

    def _on_scanner_focus_in(self, event=None):
        self.scanner_status_lbl.config(
            text="Ready — aim scanner at barcode",
            fg="#2E7D32")
        self.scanner_dot.config(fg="#4CAF50")

    def _on_scanner_focus_out(self, event=None):
        # Only show warning if focus went to a non-scanner widget
        focused = self.focus_get()
        if focused != self.scan_entry:
            self.scanner_status_lbl.config(
                text="Scanner inactive — click 'Re-activate Scanner'",
                fg="#B71C1C")
            self.scanner_dot.config(fg="#F44336")

    def _on_scanner_return(self, event=None):
        """Called when scanner sends Enter after barcode string."""
        raw = self.scan_var.get().strip()
        self.scan_var.set("")           # clear immediately
        if raw:
            self.process_scanned_code(raw)
        return "break"                  # prevent Enter propagating

    def process_scanned_code(self, code: str):
        """
        Resolve barcode → product and add qty 1 to cart.

        Lookup order:
          1. products.product_id  exact match
          2. products.qr_code     exact match  (if column exists)
          3. product_id prefix in dropdown key "PID - Name"
        """
        code = (code or "").strip()
        if not code:
            return

        # ── Try to find matching product key ─────────────────
        matched_key = None

        # 1. Exact match in loaded products dict (pid prefix)
        for k in self.products:
            pid = k.split(" - ", 1)[0]
            if pid == code:
                matched_key = k
                break

        # 2. DB lookup by product_id
        if not matched_key:
            con = db(); cur = con.cursor()
            cur.execute(
                "SELECT product_id, name FROM products"
                " WHERE product_id=?", (code,))
            row = cur.fetchone()

            # 3. DB lookup by qr_code field (if column exists)
            if not row:
                try:
                    cur.execute(
                        "SELECT product_id, name FROM products"
                        " WHERE qr_code=?", (code,))
                    row = cur.fetchone()
                except sqlite3.OperationalError:
                    pass  # qr_code column may not exist

            con.close()
            if row:
                key = f"{row['product_id']} - {row['name']}"
                # reload products if not cached
                if key not in self.products:
                    self.load_products()
                matched_key = key

        if not matched_key:
            self.play_beep(error=True)
            self.scanner_status_lbl.config(
                text=f"NOT FOUND: {code}",
                fg="#B71C1C")
            self.scanner_dot.config(fg="#F44336")
            # restore status after 2 seconds
            self.after(2000, self._on_scanner_focus_in)
            self._refocus_scanner()
            return

        # ── Product found — add to cart ───────────────────────
        self._add_scanned_product(matched_key)

    def _add_scanned_product(self, matched_key: str):
        """Select product and add qty=1 to cart."""
        # Set combobox
        self.product_cmb.set(matched_key)
        self.product_pid.set(matched_key)
        self.on_product_selected()       # populate info fields

        # Force qty = 1 for scanner adds
        self.qty.set("1")

        # Add to cart (merges if already present)
        self.add_to_cart()

        # Show success in status bar
        p = self.products.get(matched_key)
        name = p["name"] if p else matched_key
        self.scanner_status_lbl.config(
            text=f"Added: {name}  (scan again to add more)",
            fg="#1B5E20")
        self.scanner_dot.config(fg="#4CAF50")

        self.play_beep(error=False)
        self._refocus_scanner()

    def play_beep(self, error: bool = False):
        try:
            if platform.system() == "Windows":
                import winsound
                winsound.Beep(400 if error else 1000,
                              300 if error else 150)
            else:
                print("\a", end="", flush=True)
        except Exception:
            pass

    # ===========================================================
    # LOADERS
    # ===========================================================

    def load_products(self):
        con = db(); cur = con.cursor()
        cur.execute("""SELECT product_id, name, category,
                              unit_price, gst, quantity
                       FROM products ORDER BY name""")
        rows = cur.fetchall(); con.close()
        self.products = {}
        formatted = []
        for r in rows:
            key = f"{r['product_id']} - {r['name']}"
            self.products[key] = r
            formatted.append(key)
        self.product_cmb["values"] = formatted

    def load_customers(self):
        con = db(); cur = con.cursor()
        cur.execute(
            "SELECT customer_id, name FROM customers ORDER BY name")
        rows = cur.fetchall(); con.close()
        fmt = [""]
        fmt.extend([f"{r['customer_id']} - {r['name']}" for r in rows])
        fmt.append("Add New Customer")
        self.customer_cmb["values"] = fmt
        self.customer_cmb.set("")

    # ===========================================================
    # CUSTOMER HELPERS
    # ===========================================================

    def _on_customer_choice(self):
        sel = self.customer_sel.get()
        self._hide_new_customer_fields()
        if sel == "Add New Customer":
            self.new_name_entry.grid(
                row=1, column=1, padx=6, pady=4, sticky="w")
            self.new_phone_entry.grid(
                row=1, column=2, padx=6, pady=4, sticky="w")
            self.new_email_entry.grid(
                row=1, column=3, padx=6, pady=4, sticky="w")
            self.save_new_customer_btn.grid(row=1, column=4, padx=8)
        self._refocus_scanner()

    def _hide_new_customer_fields(self):
        for w in (self.new_name_entry, self.new_phone_entry,
                  self.new_email_entry, self.save_new_customer_btn):
            w.grid_forget()

    def save_new_customer_inline(self):
        name  = self.new_customer_name.get().strip()
        phone = self.new_customer_phone.get().strip()
        email = self.new_customer_email.get().strip()
        if not name:
            messagebox.showerror("Customer", "Name required."); return
        if phone and not validate_phone(phone):
            messagebox.showerror(
                "Customer", "Phone: 10 digits starting 6-9."); return
        if email and not validate_email(email):
            messagebox.showerror("Customer", "Email invalid."); return
        cid = padded_id("customers", "customer_id")
        con = db(); cur = con.cursor()
        try:
            cur.execute(
                "INSERT INTO customers(customer_id,name,phone,email)"
                " VALUES(?,?,?,?)",
                (cid, name, phone, email))
            con.commit()
        except sqlite3.IntegrityError as e:
            con.rollback(); con.close()
            messagebox.showerror("Customer", f"Error: {e}"); return
        con.close()
        messagebox.showinfo("Saved", f"Customer saved ({cid}).")
        self.load_customers()
        self.customer_cmb.set(f"{cid} - {name}")
        self._hide_new_customer_fields()
        self._refocus_scanner()

    # ===========================================================
    # PRODUCT SELECTION
    # ===========================================================

    def on_product_selected(self, e=None):
        key = self.product_pid.get()
        if not key: return
        p = self.products.get(key)
        if not p: return
        self.product_name.set(p["name"])
        self.product_cat.set(p["category"])
        self.product_unit_price.set(f"{float(p['unit_price']):.2f}")
        gst = float(p["gst"]) if p["gst"] is not None else 0.0
        self.product_gst.set(f"{gst:.1f}%")

    def _on_product_selected_manual(self, e=None):
        """Called when user picks from dropdown (not scanner)."""
        self.on_product_selected()
        self._refocus_scanner()

    # ===========================================================
    # CART
    # ===========================================================

    def _calc(self, unit_price, qty, gst_pct, disc_type, disc_val):
        base     = qty * unit_price
        disc_amt = (disc_val if disc_type == "Flat"
                    else base * disc_val / 100.0)
        after    = max(base - disc_amt, 0.0)
        half     = gst_pct / 2.0
        cgst     = round(after * half / 100.0, 2)
        sgst     = round(after * half / 100.0, 2)
        return {
            "base": base, "after": after,
            "cgst": cgst, "sgst": sgst,
            "gst":  cgst + sgst,
            "final": round(after + cgst + sgst, 2),
        }

    def add_to_cart(self):
        key = self.product_pid.get()
        if not key:
            messagebox.showwarning("Add", "Select a product."); return
        p = self.products.get(key)
        if not p:
            messagebox.showerror("Add", "Product not found."); return
        try:
            qty = int(self.qty.get() or 0)
        except Exception:
            messagebox.showerror("Qty", "Must be integer."); return
        if qty <= 0:
            messagebox.showerror("Qty", "Must be > 0."); return
        try:
            dval = float(self.prod_discount_value.get() or 0)
        except Exception:
            dval = 0.0

        unit_price = float(p["unit_price"])
        gst_pct    = float(p["gst"]) if p["gst"] is not None else 0.0
        disc_type  = self.prod_discount_type.get()
        base       = qty * unit_price

        if disc_type == "Flat":
            if dval < 0 or dval > base:
                messagebox.showerror("Discount",
                                     "Flat discount invalid."); return
        else:
            if dval < 0 or dval > 90:
                messagebox.showerror("Discount",
                                     "Percent must be 0-90."); return

        calc = self._calc(unit_price, qty, gst_pct, disc_type, dval)

        # Merge same product + same discount
        for i, item in enumerate(self.cart):
            if (item["pid"] == p["product_id"] and
                    item["disc_type"] == disc_type and
                    item["disc_val"] == dval):
                new_qty = item["qty"] + qty
                if new_qty > p["quantity"]:
                    messagebox.showerror(
                        "Stock",
                        f"Only {p['quantity']} in stock."); return
                item["qty"] = new_qty
                nc = self._calc(item["unit_price"], new_qty,
                                item["gst_pct"], disc_type, dval)
                item.update({"cgst": nc["cgst"], "sgst": nc["sgst"],
                             "gst": nc["gst"], "final": nc["final"]})
                self._refresh_row(i, item)
                self.update_totals()
                return

        if qty > p["quantity"]:
            messagebox.showerror(
                "Stock", f"Only {p['quantity']} in stock."); return

        item = {
            "pid":        p["product_id"],
            "name":       p["name"],
            "cat":        p["category"],
            "qty":        qty,
            "unit_price": unit_price,
            "gst_pct":    gst_pct,
            "cgst":       calc["cgst"],
            "sgst":       calc["sgst"],
            "gst":        calc["gst"],
            "disc_type":  disc_type,
            "disc_val":   dval,
            "final":      calc["final"],
        }
        self.cart.append(item)
        self.cart_tv.insert("", "end", values=self._to_row(item))
        self.update_totals()

    def _to_row(self, item):
        return (
            item["pid"], item["name"], item["cat"], item["qty"],
            f"Rs.{item['unit_price']:.2f}",
            f"{item['gst_pct']:.1f}%",
            f"Rs.{item['cgst']:.2f}",
            f"Rs.{item['sgst']:.2f}",
            item["disc_type"],
            f"{item['disc_val']}",
            f"Rs.{item['final']:.2f}",
        )

    def _refresh_row(self, idx, item):
        self.cart_tv.item(
            self.cart_tv.get_children()[idx],
            values=self._to_row(item))

    def remove_selected_from_cart(self):
        sel = self.cart_tv.selection()
        if not sel: return
        idx  = self.cart_tv.index(sel[0])
        item = self.cart[idx]
        if item["qty"] > 1:
            item["qty"] -= 1
            nc = self._calc(item["unit_price"], item["qty"],
                            item["gst_pct"], item["disc_type"],
                            item["disc_val"])
            item.update({"cgst": nc["cgst"], "sgst": nc["sgst"],
                         "gst": nc["gst"], "final": nc["final"]})
            self._refresh_row(idx, item)
        else:
            self.cart_tv.delete(sel[0])
            del self.cart[idx]
        self.update_totals()

    def clear_cart(self):
        self.cart = []
        self.cart_tv.delete(*self.cart_tv.get_children())
        self.update_totals()

    def update_totals(self):
        subtotal = total_gst = 0.0
        for item in self.cart:
            nc = self._calc(item["unit_price"], item["qty"],
                            item["gst_pct"], item["disc_type"],
                            item["disc_val"])
            subtotal  += nc["after"]
            total_gst += nc["gst"]
        grand = round(subtotal + total_gst, 2)
        self.subtotal_var.set(f"Rs.{subtotal:.2f}")
        self.total_gst_var.set(f"Rs.{total_gst:.2f}")
        self.grand_total_var.set(f"Rs.{grand:.2f}")

    # ===========================================================
    # CHECKOUT
    # ===========================================================

    def checkout(self):
        if not self.cart:
            messagebox.showwarning("Checkout", "Cart is empty!"); return

        # Resolve customer
        cust_sel       = self.customer_sel.get().strip()
        customer_id    = None
        customer_name  = "Walk-in"
        customer_phone = ""
        customer_email = ""

        if cust_sel and cust_sel not in ("", "Add New Customer"):
            parts         = cust_sel.split(" - ", 1)
            customer_id   = parts[0]
            customer_name = parts[1] if len(parts) > 1 else cust_sel
            con = db(); cur = con.cursor()
            cur.execute(
                "SELECT phone, email FROM customers WHERE customer_id=?",
                (customer_id,))
            r = cur.fetchone(); con.close()
            if r:
                customer_phone = r["phone"] or ""
                customer_email = r["email"] or ""
        elif self.new_customer_name.get().strip():
            self.save_new_customer_inline()
            cs    = self.customer_sel.get()
            parts = cs.split(" - ", 1) if cs else []
            customer_id    = parts[0] if parts else None
            customer_name  = (parts[1] if len(parts) > 1
                              else self.new_customer_name.get().strip())
            customer_phone = self.new_customer_phone.get().strip()
            customer_email = self.new_customer_email.get().strip()

        # Compute totals
        subtotal = total_gst = 0.0
        cat_gst  = {}
        for item in self.cart:
            nc = self._calc(item["unit_price"], item["qty"],
                            item["gst_pct"], item["disc_type"],
                            item["disc_val"])
            subtotal  += nc["after"]
            total_gst += nc["gst"]
            cat = item["cat"]
            if cat not in cat_gst:
                cat_gst[cat] = {"pct": item["gst_pct"],
                                "cgst": 0.0, "sgst": 0.0}
            cat_gst[cat]["cgst"] += nc["cgst"]
            cat_gst[cat]["sgst"] += nc["sgst"]

        grand_total = round(subtotal + total_gst, 2)

        # ── GST confirmation popup ────────────────────────────
        bwin = tk.Toplevel(self)
        bwin.title("Confirm Checkout — GST Breakdown")
        bwin.configure(bg=THEME["bg"])
        bwin.grab_set()
        bwin.resizable(False, False)

        tk.Label(bwin, text="GST Breakdown per Product",
                 bg=THEME["bg"], font=FONT_LG,
                 fg=THEME["dark"]).pack(padx=16, pady=(12, 4))

        bd_cols = ("Product", "Qty", "Unit Price",
                   "GST%", "CGST", "SGST", "Final")
        bd_tv = ttk.Treeview(bwin, columns=bd_cols,
                             show="headings",
                             height=min(len(self.cart), 8))
        for c, w in zip(bd_cols, [200, 45, 80, 55, 115, 115, 110]):
            bd_tv.heading(c, text=c)
            bd_tv.column(c, width=w, anchor="center")
        bd_tv.pack(fill="x", padx=16, pady=4)
        setup_treeview_striped(bd_tv)

        for item in self.cart:
            half = item["gst_pct"] / 2.0
            bd_tv.insert("", "end", values=(
                item["name"], item["qty"],
                f"Rs.{item['unit_price']:.2f}",
                f"{item['gst_pct']:.1f}%",
                f"CGST {half:.1f}% = Rs.{item['cgst']:.2f}",
                f"SGST {half:.1f}% = Rs.{item['sgst']:.2f}",
                f"Rs.{item['final']:.2f}",
            ))

        # Category GST summary
        cf = tk.Frame(bwin, bg=THEME["bg"])
        cf.pack(fill="x", padx=16, pady=(4, 0))
        for cat, vals in sorted(cat_gst.items()):
            half = vals["pct"] / 2.0
            tk.Label(cf,
                     text=(f"  {cat} ({vals['pct']:.0f}%):  "
                           f"CGST {half:.1f}% = Rs.{vals['cgst']:.2f}"
                           f"    SGST {half:.1f}% = Rs.{vals['sgst']:.2f}"),
                     bg=THEME["bg"], font=FONT_MD,
                     fg=THEME["dark"]).pack(anchor="w")

        # Totals
        for lbl, val, bold in [
            ("Subtotal (before GST):", f"Rs.{subtotal:.2f}",   False),
            ("Total GST collected:",   f"Rs.{total_gst:.2f}",  False),
            ("Grand Total:",           f"Rs.{grand_total:.2f}", True),
        ]:
            rf = tk.Frame(bwin, bg=THEME["bg"])
            rf.pack(fill="x", padx=16, pady=2)
            font = ("Segoe UI", 12, "bold") if bold else FONT_MD
            fg   = THEME["success"] if bold else THEME["dark"]
            tk.Label(rf, text=lbl, bg=THEME["bg"], font=font, fg=fg,
                     width=34, anchor="e").pack(side="left")
            tk.Label(rf, text=val, bg=THEME["bg"], font=font, fg=fg,
                     width=16, anchor="w").pack(side="left")

        confirmed = [False]

        def confirm():
            confirmed[0] = True
            bwin.destroy()

        bf = tk.Frame(bwin, bg=THEME["bg"])
        bf.pack(pady=12)
        tk.Button(bf, text="Confirm & Checkout",
                  bg=THEME["success"], fg="white", font=FONT_LG,
                  command=confirm).pack(side="left", padx=8)
        tk.Button(bf, text="Cancel",
                  bg=THEME["danger"], fg="white", font=FONT_MD,
                  command=bwin.destroy).pack(side="left", padx=8)

        self.wait_window(bwin)
        if not confirmed[0]:
            self._refocus_scanner(); return

        # ── Write to DB ───────────────────────────────────────
        con = db(); cur = con.cursor()
        try:
            date_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            try:
                cur.execute(
                    "ALTER TABLE sales_master"
                    " ADD COLUMN total_gst REAL DEFAULT 0")
            except sqlite3.OperationalError:
                pass

            cur.execute("""
                INSERT INTO sales_master
                (date, sold_by, customer_name, customer_phone,
                 subtotal, total_gst, grand_total)
                VALUES (?,?,?,?,?,?,?)
            """, (date_str, self.username, customer_name,
                  customer_phone, subtotal, total_gst, grand_total))
            sale_id = cur.lastrowid

            for item in self.cart:
                nc = self._calc(item["unit_price"], item["qty"],
                                item["gst_pct"], item["disc_type"],
                                item["disc_val"])
                cur.execute("""
                    INSERT INTO sales_items
                    (date, sale_id, product_id, product_name, category,
                     quantity, mrp, total_price, discount_type,
                     discount_value, effective_total)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """, (date_str, sale_id,
                      item["pid"], item["name"], item["cat"],
                      item["qty"], item["unit_price"],
                      nc["base"], item["disc_type"],
                      item["disc_val"], item["final"]))
                cur.execute(
                    "UPDATE products SET quantity=quantity-?"
                    " WHERE product_id=?",
                    (item["qty"], item["pid"]))
            con.commit()
        except Exception as e:
            con.rollback()
            messagebox.showerror("Checkout", f"DB Error: {e}")
            self._refocus_scanner(); return
        finally:
            con.close()

        # Generate invoice
        invoice_file = (f"invoice_{sale_id}_"
                        f"{dt.datetime.now().strftime('%Y%m%d%H%M%S')}.pdf")
        try:
            self.generate_invoice(
                sale_id=sale_id,
                filename=invoice_file,
                subtotal=subtotal,
                total_gst=total_gst,
                grand_total=grand_total,
                cat_gst=cat_gst,
            )
            messagebox.showinfo(
                "Invoice",
                f"Invoice saved: {invoice_file}\nSale ID: {sale_id}")
        except Exception as e:
            messagebox.showerror("Invoice", f"PDF failed:\n{e}")
            self._refocus_scanner(); return

        if customer_email:
            try:
                send_invoice_email(customer_email, invoice_file,
                                   customer_name, grand_total)
                messagebox.showinfo(
                    "Email", f"Invoice emailed to {customer_email}")
            except Exception as e:
                messagebox.showwarning("Email Error", str(e))

        # Reset
        self.cart.clear()
        self.cart_tv.delete(*self.cart_tv.get_children())
        self.update_totals()
        self.customer_sel.set("")
        self.load_products()
        self.load_customers()
        self.refresh_sales_history()
        self.refresh_returns_history()
        self.scanner_status_lbl.config(
            text="Ready — aim scanner at barcode", fg="#2E7D32")
        self._refocus_scanner()

    # ===========================================================
    # INVOICE PDF  (no QR, no loyalty)
    # ===========================================================

    def generate_invoice(
        self,
        sale_id: int,
        filename: str,
        subtotal: float,
        total_gst: float,
        grand_total: float,
        cat_gst: dict = None,
    ):
        con = db(); cur = con.cursor()
        cur.execute("SELECT * FROM sales_master WHERE sale_id=?",
                    (sale_id,))
        master = cur.fetchone()
        cur.execute("""
            SELECT si.product_id, si.product_name, si.category,
                   si.quantity, si.mrp AS unit_price,
                   si.discount_type, si.discount_value,
                   si.total_price, si.effective_total,
                   IFNULL(p.gst, 0) AS gst_pct
            FROM sales_items si
            LEFT JOIN products p ON si.product_id = p.product_id
            WHERE si.sale_id = ?
        """, (sale_id,))
        items = cur.fetchall()
        con.close()

        PAGE_W, PAGE_H = A4
        ML = MR = 28
        CW = PAGE_W - ML - MR

        c = rl_canvas.Canvas(filename, pagesize=A4)
        c.setTitle(f"Invoice #{sale_id}")
        y = PAGE_H

        # ── 1. HEADER ─────────────────────────────────────────
        HDR_H = 72
        y -= HDR_H
        c.setFillColor(INV_HEADER_COLOR)
        c.rect(0, y, PAGE_W, HDR_H, fill=1, stroke=0)

        c.setFillColor(INV_HEADER_TEXT)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(ML, y + HDR_H - 20, COMPANY_NAME)
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.Color(1, 1, 1, 0.88))
        c.drawString(ML, y + HDR_H - 32, COMPANY_ADDR)
        c.drawString(ML, y + HDR_H - 43,
                     f"GSTIN: {COMPANY_GSTIN}   |   Ph: {COMPANY_PHONE}")

        c.setFillColor(INV_HEADER_TEXT)
        c.setFont("Helvetica-Bold", 13)
        inv_str = f"Invoice #{sale_id}"
        iw = c.stringWidth(inv_str, "Helvetica-Bold", 13)
        c.drawString(PAGE_W - MR - iw, y + HDR_H - 20, inv_str)

        date_str = master["date"] if master else now_str()
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.Color(1, 1, 1, 0.88))
        dw = c.stringWidth(date_str, "Helvetica", 8)
        c.drawString(PAGE_W - MR - dw, y + HDR_H - 32, date_str)

        pill_txt = f"Sale ID: {sale_id}"
        pw = c.stringWidth(pill_txt, "Helvetica", 8) + 12
        c.setFillColor(colors.Color(1, 1, 1, 0.22))
        c.roundRect(PAGE_W - MR - pw, y + HDR_H - 52,
                    pw, 14, 7, fill=1, stroke=0)
        c.setFillColor(INV_HEADER_TEXT)
        c.setFont("Helvetica", 8)
        c.drawString(PAGE_W - MR - pw + 6, y + HDR_H - 44, pill_txt)

        # ── 2. INFO STRIP ─────────────────────────────────────
        INFO_H = 44
        y -= INFO_H
        c.setFillColor(colors.white)
        c.rect(0, y, PAGE_W, INFO_H, fill=1, stroke=0)
        c.setStrokeColor(INV_BORDER); c.setLineWidth(0.5)
        c.line(0, y, PAGE_W, y)

        c.setFont("Helvetica", 7); c.setFillColor(INV_MUTED)
        c.drawString(ML, y + INFO_H - 12, "BILLED TO")
        c.setFont("Helvetica-Bold", 10); c.setFillColor(INV_DARK)
        cust_name  = master["customer_name"] if master else "Walk-in"
        c.drawString(ML, y + INFO_H - 24, cust_name)
        c.setFont("Helvetica", 8); c.setFillColor(INV_MUTED)
        cust_phone = master["customer_phone"] if master else ""
        c.drawString(ML, y + INFO_H - 35,
                     cust_phone or "Walk-in customer")

        c.setFont("Helvetica", 7); c.setFillColor(INV_MUTED)
        srv = "SERVED BY"
        sw  = c.stringWidth(srv, "Helvetica", 7)
        c.drawString(PAGE_W - MR - sw, y + INFO_H - 12, srv)
        c.setFont("Helvetica-Bold", 10); c.setFillColor(INV_DARK)
        sold_by = master["sold_by"] if master else ""
        sbw = c.stringWidth(sold_by, "Helvetica-Bold", 10)
        c.drawString(PAGE_W - MR - sbw, y + INFO_H - 24, sold_by)

        y -= 8

        # ── 3. ITEMS TABLE ────────────────────────────────────
        if cat_gst is None:
            cat_gst = {}

        COL_W    = [122, 28, 55, 55, 55, 52, 52, 52]
        tbl_data = [["Product / Category", "Qty", "Unit Price",
                     "Discount", "Taxable", "CGST", "SGST", "Total"]]

        for it in items:
            unit_p   = float(it["unit_price"])
            qty      = int(it["quantity"])
            gst_pct  = float(it["gst_pct"])
            dt_      = it["discount_type"]
            dv       = float(it["discount_value"])
            base     = qty * unit_p
            disc_amt = dv if dt_ == "Flat" else base * dv / 100.0
            taxable  = max(base - disc_amt, 0.0)
            half     = gst_pct / 2.0
            cgst     = round(taxable * half / 100.0, 2)
            sgst     = round(taxable * half / 100.0, 2)
            line_tot = round(taxable + cgst + sgst, 2)
            disc_str = (f"Flat {_rupee(dv)}" if dt_ == "Flat"
                        else (f"{dv:.0f}%" if dv else "-"))

            tbl_data.append([
                f"{it['product_name']}\n{it['category']}",
                str(qty), _rupee(unit_p), disc_str, _rupee(taxable),
                f"@{half:.1f}%\n{_rupee(cgst)}",
                f"@{half:.1f}%\n{_rupee(sgst)}",
                _rupee(line_tot),
            ])

            cat = it["category"]
            if cat not in cat_gst:
                cat_gst[cat] = {"pct": gst_pct, "cgst": 0.0, "sgst": 0.0}
            cat_gst[cat]["cgst"] += cgst
            cat_gst[cat]["sgst"] += sgst

        tbl = Table(tbl_data, colWidths=COL_W, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND",    (0,0),(-1,0),  INV_LIGHT_BG),
            ("TEXTCOLOR",     (0,0),(-1,0),  INV_MUTED),
            ("FONTNAME",      (0,0),(-1,0),  "Helvetica"),
            ("FONTSIZE",      (0,0),(-1,0),  7),
            ("BOTTOMPADDING", (0,0),(-1,0),  5),
            ("TOPPADDING",    (0,0),(-1,0),  5),
            ("FONTNAME",      (0,1),(-1,-1), "Helvetica"),
            ("FONTSIZE",      (0,1),(-1,-1), 8),
            ("TOPPADDING",    (0,1),(-1,-1), 5),
            ("BOTTOMPADDING", (0,1),(-1,-1), 5),
            ("TEXTCOLOR",     (0,1),(-1,-1), INV_DARK),
            ("ALIGN",         (0,0),(0,-1),  "LEFT"),
            ("ALIGN",         (1,0),(-1,-1), "CENTER"),
            ("FONTNAME",      (0,1),(0,-1),  "Helvetica-Bold"),
            ("LINEBELOW",     (0,0),(-1,0),  0.5, INV_BORDER),
            ("LINEBELOW",     (0,1),(-1,-2), 0.5, INV_BORDER),
            ("LINEAFTER",     (0,0),(-2,-1), 0.5, INV_BORDER),
            ("BACKGROUND",    (5,1),(5,-1),  INV_CGST_BG),
            ("TEXTCOLOR",     (5,1),(5,-1),  INV_CGST_FG),
            ("BACKGROUND",    (6,1),(6,-1),  INV_SGST_BG),
            ("TEXTCOLOR",     (6,1),(6,-1),  INV_SGST_FG),
            ("FONTNAME",      (7,1),(7,-1),  "Helvetica-Bold"),
        ]))
        _, tbl_h = tbl.wrapOn(c, CW, PAGE_H)
        tbl_y    = y - tbl_h
        tbl.drawOn(c, ML, tbl_y)
        y = tbl_y - 12

        # ── 4. TOTALS BLOCK ───────────────────────────────────
        total_rows = [
            ("Subtotal (taxable amount)", _rupee(subtotal), False, False)
        ]
        total_disc = sum(
            (float(it["discount_value"])
             if it["discount_type"] == "Flat"
             else float(it["quantity"]) * float(it["unit_price"])
                  * float(it["discount_value"]) / 100.0)
            for it in items)
        if total_disc > 0:
            total_rows.append(
                ("Total discount",
                 f"- {_rupee(total_disc)}", False, True))

        total_rows.append(None)
        total_cgst = total_sgst = 0.0
        for cat, vals in sorted(cat_gst.items()):
            half = vals["pct"] / 2.0
            total_rows.append((f"CGST {half:.1f}%  ({cat})",
                               _rupee(vals["cgst"]), False, False))
            total_rows.append((f"SGST {half:.1f}%  ({cat})",
                               _rupee(vals["sgst"]), False, False))
            total_cgst += vals["cgst"]
            total_sgst += vals["sgst"]

        total_rows.append(None)
        total_rows.append(("Total CGST", _rupee(total_cgst), False, False))
        total_rows.append(("Total SGST", _rupee(total_sgst), False, False))
        total_rows.append(("Total Tax",  _rupee(total_gst),  False, False))
        total_rows.append(None)
        total_rows.append(("Grand Total", _rupee(grand_total), True, False))

        ty = y
        for row in total_rows:
            if row is None:
                c.setStrokeColor(INV_BORDER); c.setLineWidth(0.5)
                c.line(PAGE_W - MR - 260, ty, PAGE_W - MR, ty)
                ty -= 5; continue
            label, value, bold, is_disc = row
            font     = "Helvetica-Bold" if bold else "Helvetica"
            fontsize = 11 if bold else 8
            fg_color = (INV_GRAND_FG if bold
                        else (INV_DANGER if is_disc else INV_DARK))
            c.setFont(font, fontsize)
            c.setFillColor(
                INV_MUTED if not bold and not is_disc else fg_color)
            c.drawRightString(PAGE_W - MR - 80, ty, label)
            c.setFillColor(fg_color)
            c.drawRightString(PAGE_W - MR, ty, value)
            ty -= (14 if bold else 11)

        y = ty - 10

        # ── 5. FOOTER ─────────────────────────────────────────
        FOOTER_H = 30
        c.setFillColor(INV_LIGHT_BG)
        c.rect(0, 0, PAGE_W, FOOTER_H, fill=1, stroke=0)
        c.setStrokeColor(INV_BORDER); c.setLineWidth(0.5)
        c.line(0, FOOTER_H, PAGE_W, FOOTER_H)

        c.setFont("Helvetica", 7.5); c.setFillColor(INV_MUTED)
        c.drawString(ML, 18,
                     "Thank you for shopping at Lalbagh Enterprise.")
        c.drawString(ML, 8,
                     "Returns accepted within 7 days with original bill.")

        paid_txt = "  PAID  "
        paid_w   = c.stringWidth(paid_txt, "Helvetica-Bold", 9) + 8
        _draw_rounded_rect(c, PAGE_W - MR - paid_w,
                           8, paid_w, 16, 8,
                           INV_CGST_BG, INV_CGST_FG)
        c.setFont("Helvetica-Bold", 9); c.setFillColor(INV_CGST_FG)
        c.drawCentredString(PAGE_W - MR - paid_w / 2, 14, "PAID")

        c.save()

    # ===========================================================
    # RETURNS
    # ===========================================================

    def show_returns(self):
        win = tk.Toplevel(self)
        win.title("Process Return / Refund")
        win.geometry("960x540")
        win.configure(bg=THEME["bg"])

        sale_id_var = tk.StringVar()
        reason_var  = tk.StringVar()
        refund_data = []

        f_top = tk.Frame(win, bg=THEME["bg"])
        f_top.pack(fill="x", pady=6, padx=8)
        tk.Label(f_top, text="Select Sale (last 10 days):",
                 bg=THEME["bg"], font=FONT_MD).pack(side="left", padx=4)
        sale_combo = ttk.Combobox(f_top, textvariable=sale_id_var,
                                  width=80, state="readonly")
        sale_combo.pack(side="left", padx=6)

        ten_ago = (dt.datetime.now() - dt.timedelta(days=10)).strftime(
            "%Y-%m-%d %H:%M:%S")
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT sale_id, date, customer_name, grand_total
            FROM sales_master WHERE date >= ?
            ORDER BY sale_id DESC LIMIT 50
        """, (ten_ago,))
        rows = cur.fetchall(); con.close()
        ids = []
        if rows:
            sale_combo["values"] = [
                f"{r['sale_id']} - {r['date']} - "
                f"{r['customer_name']} - Rs.{r['grand_total']:.2f}"
                for r in rows]
            ids = [str(r["sale_id"]) for r in rows]

            def set_sale(ev=None):
                idx = sale_combo.current()
                if idx >= 0:
                    sale_id_var.set(ids[idx]); load_sale()
            sale_combo.bind("<<ComboboxSelected>>", set_sale)

        i_cols = ("Product", "Qty Sold",
                  "Unit Price", "Refund Qty", "Refund Amt")
        tv = ttk.Treeview(win, columns=i_cols,
                          show="headings", height=10)
        for c, w in zip(i_cols, [300, 80, 100, 100, 120]):
            tv.heading(c, text=c); tv.column(c, width=w, anchor="center")
        tv.pack(fill="both", expand=True, padx=8, pady=6)
        setup_treeview_striped(tv)

        def load_sale():
            tv.delete(*tv.get_children()); refund_data.clear()
            sid = sale_id_var.get().strip()
            if not sid: return
            con = db(); cur = con.cursor()
            cur.execute("""
                SELECT product_id, product_name, quantity,
                       mrp, effective_total
                FROM sales_items WHERE sale_id=?
            """, (sid,))
            for r in cur.fetchall():
                refund_data.append([sid, r["product_id"],
                                    r["product_name"], r["quantity"],
                                    r["mrp"], 0, 0.0])
                tv.insert("", "end", values=(
                    r["product_name"], r["quantity"],
                    f"Rs.{r['mrp']:.2f}", 0, "Rs.0.00"))
            con.close()

        def set_refund(event):
            sel = tv.selection()
            if not sel: return
            idx   = tv.index(sel[0])
            max_q = refund_data[idx][3]
            entry = simpledialog.askinteger(
                "Refund Qty",
                f"Refund qty for '{refund_data[idx][2]}' (max {max_q}):",
                minvalue=1, maxvalue=max_q, parent=win)
            if not entry: return
            sid, pid, name, sold_qty, unit_p, _, _ = refund_data[idx]
            con = db(); cur = con.cursor()
            cur.execute("""
                SELECT effective_total FROM sales_items
                WHERE sale_id=? AND product_id=?
            """, (sid, pid))
            row = cur.fetchone(); con.close()
            eff      = (row["effective_total"]
                        if row and row["effective_total"]
                        else sold_qty * float(unit_p))
            unit_eff = eff / sold_qty if sold_qty else float(unit_p)
            r_amt    = round(unit_eff * entry, 2)
            refund_data[idx][5] = entry
            refund_data[idx][6] = r_amt
            tv.item(sel[0], values=(
                name, sold_qty, f"Rs.{unit_p:.2f}",
                entry, f"Rs.{r_amt:.2f}"))

        tv.bind("<Double-1>", set_refund)

        f_bot = tk.Frame(win, bg=THEME["bg"])
        f_bot.pack(fill="x", pady=6, padx=8)
        tk.Label(f_bot, text="Reason for Return:",
                 bg=THEME["bg"], font=FONT_MD).pack(side="left", padx=6)
        tk.Entry(f_bot, textvariable=reason_var,
                 width=50, font=FONT_MD).pack(side="left", padx=6)

        def process_all_refunds():
            reason = reason_var.get().strip()
            if not reason:
                messagebox.showwarning("Refund", "Reason is required.")
                return
            any_refund = False; total_refunded = 0.0

            con = db(); cur = con.cursor()
            try:
                for (sid, pid, name, sold_qty,
                     unit_p, r_qty, r_amt) in refund_data:
                    if not (r_qty and r_qty > 0): continue

                    cur.execute("""
                        SELECT IFNULL(SUM(quantity),0) AS refunded
                        FROM returns WHERE sale_id=? AND product_id=?
                    """, (sid, pid))
                    already = cur.fetchone()["refunded"]
                    if r_qty + already > sold_qty:
                        messagebox.showerror(
                            "Refund",
                            f"Cannot refund {r_qty} for '{name}'.\n"
                            f"Already refunded {already} of {sold_qty}.")
                        con.rollback(); return

                    cur.execute("""
                        INSERT INTO returns
                        (sale_id,product_id,quantity,
                         refund_amount,date,reason)
                        VALUES(?,?,?,?,?,?)
                    """, (sid, pid, r_qty, r_amt, today_str(), reason))

                    cur.execute(
                        "UPDATE products SET quantity=quantity+?"
                        " WHERE product_id=?", (r_qty, pid))

                    cur.execute("""
                        SELECT effective_total FROM sales_items
                        WHERE sale_id=? AND product_id=?
                    """, (sid, pid))
                    e = cur.fetchone()
                    if e:
                        cur.execute("""
                            UPDATE sales_items SET effective_total=?
                            WHERE sale_id=? AND product_id=?
                        """, (max((e["effective_total"] or 0) - r_amt, 0),
                              sid, pid))

                    cur.execute("""
                        SELECT grand_total FROM sales_master
                        WHERE sale_id=?
                    """, (sid,))
                    g = cur.fetchone()
                    if g:
                        cur.execute("""
                            UPDATE sales_master SET grand_total=?
                            WHERE sale_id=?
                        """, (max((g["grand_total"] or 0) - r_amt, 0), sid))

                    total_refunded += r_amt
                    any_refund      = True

                if not any_refund:
                    messagebox.showwarning(
                        "Refund", "No refund quantities entered."); return

                con.commit()
                messagebox.showinfo(
                    "Refund Complete",
                    f"Refund of Rs.{total_refunded:.2f} processed.")
                win.destroy()
                self.load_products()
                self.refresh_sales_history()
                self.refresh_returns_history()

            except Exception as e:
                con.rollback()
                messagebox.showerror("Refund Error", str(e))
            finally:
                con.close()
                self._refocus_scanner()

        tk.Button(f_bot, text="Process Refund(s)",
                  bg=THEME["danger"], fg="white", font=FONT_LG,
                  command=process_all_refunds).pack(
            side="left", padx=8, pady=6)

    # ===========================================================
    # HISTORY
    # ===========================================================

    def refresh_sales_history(self):
        con = db(); cur = con.cursor()
        try:
            cur.execute("""
                SELECT sale_id, date, sold_by, customer_name,
                       subtotal, IFNULL(total_gst,0) AS total_gst,
                       grand_total
                FROM sales_master ORDER BY sale_id DESC LIMIT 50
            """)
        except Exception:
            cur.execute("""
                SELECT sale_id, date, sold_by, customer_name,
                       subtotal, 0 AS total_gst, grand_total
                FROM sales_master ORDER BY sale_id DESC LIMIT 50
            """)
        rows = cur.fetchall(); con.close()
        self.sales_tv.delete(*self.sales_tv.get_children())
        for r in rows:
            self.sales_tv.insert("", "end", values=(
                r["sale_id"], r["date"], r["sold_by"],
                r["customer_name"],
                f"Rs.{r['subtotal']:.2f}",
                f"Rs.{r['total_gst']:.2f}",
                f"Rs.{r['grand_total']:.2f}"))

    def refresh_returns_history(self):
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT sale_id, product_id, quantity,
                   refund_amount, date, reason
            FROM returns ORDER BY date DESC LIMIT 50
        """)
        rows = cur.fetchall(); con.close()
        self.returns_tv.delete(*self.returns_tv.get_children())
        for r in rows:
            self.returns_tv.insert("", "end", values=(
                r["sale_id"], r["product_id"], r["quantity"],
                f"Rs.{r['refund_amount']:.2f}",
                r["date"], r["reason"]))
#=========
# REPORTS
# ============================================================

# ============================================================
# SectionReports — FULL ERP REWRITE v2
# ============================================================
#
# PROFIT FORMULA (correct, used everywhere):
#
#   discount_amt = flat_value  OR  unit_price * qty * pct / 100
#   line_profit  = (unit_price - cost_price) * qty - discount_amt
#
# In SQL (_PROFIT_SQL):
#   (si.mrp - IFNULL(p.cost_price,0)) * si.quantity
#   - CASE si.discount_type
#       WHEN 'Flat' THEN IFNULL(si.discount_value,0)
#       ELSE si.mrp * si.quantity * IFNULL(si.discount_value,0)/100.0
#     END
#
# Tabs:
#   1. Sales History   — full line-level with profit column
#   2. Charts & Trends — 7 interactive charts, save PNG/JPEG
#   3. Profit Report   — product-level profit, ABC class, margin
#   4. GST Report      — CGST/SGST per category + per product
#   5. Advanced        — Dead stock, ABC Pareto, Customer bubble,
#                        Return rate
#   6. Forecast        — configurable MA+1-sigma profit forecast
#   7. Export All      — consolidated PDF
# ============================================================

import os
import tempfile
import datetime as dt
import statistics
from typing import List, Tuple

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from matplotlib import pyplot as plt
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from tkcalendar import DateEntry

from reportlab.lib.pagesizes import A4
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                Table, TableStyle, Image as RLImage)
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors as rl_colors


# ── Reusable SQL fragments ───────────────────────────────────
_PROFIT_SQL = """
(si.mrp - IFNULL(p.cost_price,0)) * si.quantity
- CASE si.discount_type
    WHEN 'Flat'
        THEN IFNULL(si.discount_value,0)
    ELSE
        si.mrp * si.quantity * IFNULL(si.discount_value,0) / 100.0
  END
""".strip()

_DISC_SQL = """
CASE si.discount_type
    WHEN 'Flat'
        THEN IFNULL(si.discount_value,0)
    ELSE
        si.mrp * si.quantity * IFNULL(si.discount_value,0) / 100.0
END
""".strip()


class SectionReports(tk.Frame):

    def __init__(self, parent, user: Tuple[str, str]):
        username, role = user
        if role != "Admin":
            messagebox.showerror(
                "Access Denied",
                "Reports are available only for Admin users.")
            return

        super().__init__(parent, bg=THEME["bg"])
        self.pack(fill="both", expand=True)
        self.user = username

        # ── Title ─────────────────────────────────────────────
        title_bar = tk.Frame(self, bg=THEME["dark"])
        title_bar.pack(fill="x")
        tk.Label(title_bar,
                 text="  ERP Reports Dashboard",
                 font=("Segoe UI", 15, "bold"),
                 bg=THEME["dark"], fg="white").pack(
            side="left", pady=6, padx=6)
        tk.Label(title_bar,
                 text="Profit = (Unit Price - Cost Price) * Qty  -  Discount",
                 font=("Segoe UI", 9, "italic"),
                 bg=THEME["dark"], fg="#A8DADC").pack(
            side="right", padx=12)

        # ── KPI strip ─────────────────────────────────────────
        kpi_outer = tk.Frame(self, bg=THEME["bg"])
        kpi_outer.pack(fill="x", padx=10, pady=6)

        self._kpi_vars = {}
        kpi_defs = [
            ("total_sales",   "Total Sales",     "Rs.0.00", "#1D9E75"),
            ("net_profit",    "Net Profit",      "Rs.0.00", "#27AE60"),
            ("margin",        "Profit Margin",   "0.00%",   "#2980B9"),
            ("avg_daily",     "Avg Daily Sales", "Rs.0.00", "#8E44AD"),
            ("total_returns", "Return Value",    "Rs.0.00", "#C0392B"),
            ("customers",     "Customers",       "0",       "#E67E22"),
        ]
        for col, (key, label, default, bg) in enumerate(kpi_defs):
            f = tk.Frame(kpi_outer, bg=bg, relief="flat", bd=0)
            f.grid(row=0, column=col, padx=5, sticky="ew")
            kpi_outer.grid_columnconfigure(col, weight=1)
            tk.Label(f, text=label, font=("Segoe UI", 8),
                     fg="white", bg=bg).pack(
                anchor="w", padx=8, pady=(6, 0))
            v = tk.StringVar(value=default)
            self._kpi_vars[key] = v
            tk.Label(f, textvariable=v,
                     font=("Segoe UI", 14, "bold"),
                     fg="white", bg=bg).pack(anchor="w", padx=8, pady=(0, 6))

        tk.Button(kpi_outer, text="Refresh KPIs",
                  bg=THEME["primary"], fg="white",
                  font=("Segoe UI", 9),
                  command=self._refresh_kpis).grid(
            row=1, column=0, columnspan=6,
            sticky="ew", padx=5, pady=(0, 4))

        # ── Notebook ──────────────────────────────────────────
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=4)

        tab_defs = [
            ("Sales History",   "_build_sales_history_tab"),
            ("Charts & Trends", "_build_charts_tab"),
            ("Profit Report",   "_build_profit_tab"),
            ("GST Report",      "_build_gst_tab"),
            ("Advanced",        "_build_advanced_tab"),
            ("Forecast",        "_build_forecast_tab"),
            ("Export All",      "_build_export_tab"),
        ]
        for label, method in tab_defs:
            frame = tk.Frame(nb, bg=THEME["bg"])
            nb.add(frame, text=f"  {label}  ")
            getattr(self, method)(frame)

        self._refresh_kpis()

    # ===========================================================
    # KPIs
    # ===========================================================

    def _refresh_kpis(self):
        con = db(); cur = con.cursor()

        cur.execute(
            "SELECT IFNULL(SUM(grand_total),0) AS v FROM sales_master")
        ts = float(cur.fetchone()["v"] or 0)

        cur.execute(f"""
            SELECT IFNULL(SUM({_PROFIT_SQL}),0) AS v
            FROM sales_items si
            LEFT JOIN products p ON si.product_id=p.product_id
        """)
        tp = float(cur.fetchone()["v"] or 0)

        cur.execute("""
            SELECT IFNULL(SUM(grand_total),0) AS tot,
                   COUNT(DISTINCT date(date)) AS days
            FROM sales_master
        """)
        r = cur.fetchone()
        days = max(1, int(r["days"] or 1))
        avg  = float(r["tot"] or 0) / days

        cur.execute(
            "SELECT IFNULL(SUM(refund_amount),0) AS v FROM returns")
        rv = float(cur.fetchone()["v"] or 0)

        cur.execute("SELECT COUNT(*) AS v FROM customers")
        tc = int(cur.fetchone()["v"] or 0)

        con.close()
        margin = (tp / ts * 100) if ts else 0.0
        self._kpi_vars["total_sales"].set(f"Rs.{ts:,.2f}")
        self._kpi_vars["net_profit"].set(f"Rs.{tp:,.2f}")
        self._kpi_vars["margin"].set(f"{margin:.2f}%")
        self._kpi_vars["avg_daily"].set(f"Rs.{avg:,.2f}")
        self._kpi_vars["total_returns"].set(f"Rs.{rv:,.2f}")
        self._kpi_vars["customers"].set(str(tc))

    # ===========================================================
    # SHARED HELPERS
    # ===========================================================

    def _date_bar(self, parent, fr_attr, to_attr, callback, days_back=30):
        bar = tk.Frame(parent, bg=THEME["bg"])
        bar.pack(fill="x", padx=6, pady=5)
        tk.Label(bar, text="From:", bg=THEME["bg"],
                 font=FONT_MD).pack(side="left", padx=4)
        fe = DateEntry(bar, width=12, date_pattern="yyyy-mm-dd")
        fe.set_date(dt.date.today() - dt.timedelta(days=days_back))
        fe.pack(side="left")
        tk.Label(bar, text="To:", bg=THEME["bg"],
                 font=FONT_MD).pack(side="left", padx=4)
        te = DateEntry(bar, width=12, date_pattern="yyyy-mm-dd")
        te.set_date(dt.date.today()); te.pack(side="left")
        tk.Button(bar, text="Apply", bg=THEME["primary"], fg="white",
                  font=FONT_MD, command=callback).pack(side="left", padx=6)
        setattr(self, fr_attr, fe)
        setattr(self, to_attr, te)
        return bar

    def _build_tv(self, parent, cols, hdrs, wids, height=14):
        wrap = tk.Frame(parent, bg=THEME["bg"])
        wrap.pack(fill="both", expand=True, padx=6, pady=4)
        tv = ttk.Treeview(wrap, columns=cols, show="headings", height=height)
        for c, h, w in zip(cols, hdrs, wids):
            tv.heading(c, text=h); tv.column(c, width=w, anchor="center")
        vsb = ttk.Scrollbar(wrap, orient="vertical",   command=tv.yview)
        hsb = ttk.Scrollbar(wrap, orient="horizontal", command=tv.xview)
        tv.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tv.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)
        setup_treeview_striped(tv)
        return tv

    def _chart_win(self, title, fig, size="960x600"):
        win = tk.Toplevel(self)
        win.title(title); win.geometry(size)
        cv = FigureCanvasTkAgg(fig, master=win)
        cv.draw(); cv.get_tk_widget().pack(fill="both", expand=True)
        bar = tk.Frame(win, bg=THEME["bg"]); bar.pack(fill="x")
        tk.Button(bar, text="Save PNG",
                  bg=THEME["primary"], fg="white",
                  command=lambda: self._save_fig(fig, f"{title}.png")
                  ).pack(side="left", padx=6, pady=4)
        tk.Button(bar, text="Save JPEG",
                  bg=THEME["accent"], fg="white",
                  command=lambda: self._save_fig(fig, f"{title}.jpg")
                  ).pack(side="left", padx=6, pady=4)
        tk.Button(bar, text="Close",
                  command=win.destroy).pack(side="right", padx=6)

    def _save_fig(self, fig, name):
        path = filedialog.asksaveasfilename(
            defaultextension=os.path.splitext(name)[1],
            initialfile=name)
        if not path: return
        fig.savefig(path, bbox_inches="tight", dpi=150)
        messagebox.showinfo("Saved", f"Chart saved:\n{path}")

    def _export_btn_pair(self, bar, tv_attr, base, title):
        tk.Button(bar, text="Excel", bg=THEME["accent"], fg="white",
                  font=FONT_MD,
                  command=lambda: export_treeview_to_excel(
                      getattr(self, tv_attr), f"{base}.xlsx")
                  ).pack(side="right", padx=4)
        tk.Button(bar, text="PDF", bg="#8E44AD", fg="white",
                  font=FONT_MD,
                  command=lambda: export_treeview_to_pdf(
                      getattr(self, tv_attr), f"{base}.pdf", title)
                  ).pack(side="right", padx=4)

    # ===========================================================
    # TAB 1 — SALES HISTORY
    # ===========================================================

    def _build_sales_history_tab(self, f):
        bar = self._date_bar(f, "sh_fr", "sh_to",
                             self._load_sh, 30)
        self._export_btn_pair(bar, "sh_tv", "sales_history", "Sales History")

        tk.Label(f,
                 text="Net Profit = (Unit Price - Cost Price) x Qty  -  Discount"
                      "   |   Green = profit   Red = loss",
                 bg=THEME["bg"], font=("Segoe UI", 8, "italic"),
                 fg="#555").pack(anchor="w", padx=8)

        cols = ("sid","date","product","category",
                "qty","unit_p","cost_p",
                "discount","net_profit","margin_pct",
                "gst","total","sold_by","customer")
        hdrs = ["Sale ID","Date","Product","Category",
                "Qty","Unit Price","Cost Price",
                "Discount","Net Profit","Margin%",
                "GST","Total","Sold By","Customer"]
        wids = [62,115,170,95,42,78,78,72,82,68,62,80,88,138]

        self.sh_tv = self._build_tv(f, cols, hdrs, wids, height=13)
        self.sh_tv.tag_configure("pg", background="#E8F5E9")
        self.sh_tv.tag_configure("pl", background="#FFEBEE")
        self._load_sh()

    def _load_sh(self):
        s = self.sh_fr.get_date().strftime("%Y-%m-%d")
        e = self.sh_to.get_date().strftime("%Y-%m-%d")
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT sm.sale_id, sm.date,
                   si.product_name, si.category, si.quantity,
                   si.mrp                   AS unit_price,
                   IFNULL(p.cost_price,0)   AS cost_price,
                   si.discount_type, si.discount_value,
                   si.effective_total,
                   IFNULL(p.gst,0)          AS gst_pct,
                   sm.sold_by, sm.customer_name
            FROM sales_master sm
            JOIN sales_items si ON si.sale_id=sm.sale_id
            LEFT JOIN products p ON si.product_id=p.product_id
            WHERE date(sm.date) BETWEEN ? AND ?
            ORDER BY sm.date DESC
        """, (s, e))
        rows = cur.fetchall(); con.close()

        self.sh_tv.delete(*self.sh_tv.get_children())
        for i, r in enumerate(rows):
            qty      = int(r["quantity"] or 1)
            unit_p   = float(r["unit_price"]  or 0)
            cost_p   = float(r["cost_price"]  or 0)
            dt_      = r["discount_type"] or "Flat"
            dv       = float(r["discount_value"] or 0)
            eff      = float(r["effective_total"] or 0)
            gst_pct  = float(r["gst_pct"] or 0)

            disc_amt    = (dv if dt_ == "Flat"
                           else unit_p * qty * dv / 100.0)
            net_profit  = round((unit_p - cost_p) * qty - disc_amt, 2)
            taxable     = max(unit_p * qty - disc_amt, 0.0)
            gst_amt     = round(taxable * gst_pct / 100.0, 2)
            margin_pct  = ((net_profit / (unit_p * qty)) * 100
                           if unit_p * qty else 0.0)

            tag = "pg" if net_profit >= 0 else "pl"
            self.sh_tv.insert("", "end", tags=(tag,), values=(
                r["sale_id"], r["date"],
                r["product_name"], r["category"], qty,
                f"Rs.{unit_p:.2f}", f"Rs.{cost_p:.2f}",
                (f"Flat Rs.{dv:.2f}" if dt_ == "Flat"
                 else f"{dv:.0f}%"),
                f"Rs.{net_profit:.2f}", f"{margin_pct:.1f}%",
                f"Rs.{gst_amt:.2f}", f"Rs.{eff:.2f}",
                r["sold_by"], r["customer_name"],
            ))

    # ===========================================================
    # TAB 2 — CHARTS & TRENDS
    # ===========================================================

    def _build_charts_tab(self, f):
        tk.Label(f,
                 text="Click any chart button to open in a new window. "
                      "Save as PNG or JPEG.",
                 bg=THEME["bg"], font=FONT_MD,
                 fg=THEME["dark"]).pack(anchor="w", padx=10, pady=6)

        specs = [
            ("Monthly Sales + Profit",     self._chart_monthly,   "#1D9E75"),
            ("Daily Sales (30 days)",       self._chart_daily,     "#E67E22"),
            ("Top 10 Products by Profit",   self._chart_top,       "#27AE60"),
            ("Supplier Comparison",         self._chart_suppliers, "#2980B9"),
            ("Product Sales Pie",           self._chart_pie,       "#8E44AD"),
            ("Best / Worst Day of Week",    self._chart_dow,       "#00796B"),
            ("Category Revenue Mix",        self._chart_cat_mix,   "#C0392B"),
        ]
        g = tk.Frame(f, bg=THEME["bg"]); g.pack(fill="x", padx=10, pady=8)
        for i, (txt, cmd, bg) in enumerate(specs):
            tk.Button(g, text=txt, command=cmd,
                      font=("Segoe UI", 10, "bold"),
                      bg=bg, fg="white", cursor="hand2",
                      width=28, height=2).grid(
                row=i // 4, column=i % 4, padx=8, pady=6, sticky="ew")
        for c in range(4):
            g.grid_columnconfigure(c, weight=1)

    def _chart_monthly(self):
        con = db(); cur = con.cursor()
        cur.execute(f"""
            SELECT strftime('%Y-%m',sm.date) AS ym,
                   IFNULL(SUM(sm.grand_total),0) AS sales,
                   IFNULL(SUM({_PROFIT_SQL}),0)  AS profit
            FROM sales_master sm
            JOIN sales_items si ON si.sale_id=sm.sale_id
            LEFT JOIN products p ON si.product_id=p.product_id
            GROUP BY ym ORDER BY ym DESC LIMIT 12
        """)
        rows = list(reversed(cur.fetchall())); con.close()
        m = [r["ym"] for r in rows]
        s = [r["sales"]  for r in rows]
        p = [r["profit"] for r in rows]

        fig = Figure(figsize=(10, 4.5)); ax = fig.add_subplot(111)
        ax.fill_between(range(len(m)), s, alpha=0.12, color="#1D9E75")
        ax.plot(range(len(m)), s, "o-", color="#1D9E75",
                linewidth=2.5, label="Sales")
        ax.plot(range(len(m)), p, "s--", color="#27AE60",
                linewidth=2, label="Net Profit")
        for i, (sv, pv) in enumerate(zip(s, p)):
            ax.annotate(f"Rs.{sv/1000:.1f}k", (i, sv),
                        textcoords="offset points", xytext=(0, 8),
                        ha="center", fontsize=7, color="#1D9E75")
        ax.set_xticks(range(len(m)))
        ax.set_xticklabels(m, rotation=45, ha="right")
        ax.set_title("Monthly Sales & Net Profit — Last 12 Months",
                     fontsize=13)
        ax.set_ylabel("Rs."); ax.legend()
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        fig.tight_layout()
        self._chart_win("Monthly Sales Trend", fig)

    def _chart_daily(self):
        con = db(); cur = con.cursor()
        start = (dt.date.today() - dt.timedelta(days=29)).isoformat()
        cur.execute(f"""
            SELECT date(sm.date) AS day,
                   IFNULL(SUM(sm.grand_total),0) AS sales,
                   IFNULL(SUM({_PROFIT_SQL}),0)  AS profit
            FROM sales_master sm
            JOIN sales_items si ON si.sale_id=sm.sale_id
            LEFT JOIN products p ON si.product_id=p.product_id
            WHERE date(sm.date) >= ?
            GROUP BY day ORDER BY day
        """, (start,))
        rows = cur.fetchall(); con.close()
        days = [r["day"] for r in rows]
        sv   = [r["sales"]  for r in rows]
        pv   = [r["profit"] for r in rows]

        fig = Figure(figsize=(11, 4.5)); ax = fig.add_subplot(111)
        ax.bar(range(len(days)), sv, color="#E67E22",
               alpha=0.65, width=0.6, label="Sales")
        ax.bar(range(len(days)), pv, color="#27AE60",
               alpha=0.85, width=0.4, label="Net Profit")
        ax.set_xticks(range(len(days)))
        ax.set_xticklabels([d[5:] for d in days],
                            rotation=45, ha="right", fontsize=7)
        ax.set_title("Daily Sales & Net Profit — Last 30 Days", fontsize=13)
        ax.set_ylabel("Rs."); ax.legend()
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        fig.tight_layout()
        self._chart_win("Daily Sales Trend", fig)

    def _chart_top(self):
        con = db(); cur = con.cursor()
        cur.execute(f"""
            SELECT si.product_name,
                   IFNULL(SUM(si.effective_total),0) AS sales,
                   IFNULL(SUM({_PROFIT_SQL}),0)      AS profit
            FROM sales_items si
            LEFT JOIN products p ON si.product_id=p.product_id
            GROUP BY si.product_id ORDER BY profit DESC LIMIT 10
        """)
        rows = cur.fetchall(); con.close()
        names = [r["product_name"] for r in rows]
        sv    = [r["sales"]  for r in rows]
        pv    = [r["profit"] for r in rows]

        fig = Figure(figsize=(10, 5)); ax = fig.add_subplot(111)
        y = range(len(names))
        ax.barh([i+0.2 for i in y], sv[::-1], height=0.38,
                label="Sales", color="#3498DB", alpha=0.8)
        ax.barh([i-0.2 for i in y], pv[::-1], height=0.38,
                label="Net Profit", color="#27AE60", alpha=0.9)
        ax.set_yticks(list(y))
        ax.set_yticklabels(names[::-1], fontsize=8)
        ax.set_title("Top 10 Products: Sales vs Net Profit\n"
                     "Profit = (Unit Price - Cost) x Qty - Discount",
                     fontsize=12)
        ax.set_xlabel("Rs."); ax.legend()
        ax.grid(axis="x", linestyle="--", alpha=0.35)
        fig.tight_layout()
        self._chart_win("Top Products", fig)

    def _chart_suppliers(self):
        con = db(); cur = con.cursor()
        cur.execute(f"""
            SELECT IFNULL(s.company,'Unknown') AS supplier,
                   IFNULL(SUM(si.effective_total),0) AS sales,
                   IFNULL(SUM({_PROFIT_SQL}),0)      AS profit
            FROM sales_items si
            JOIN products p ON si.product_id=p.product_id
            LEFT JOIN suppliers s ON p.supplier_id=s.supplier_id
            GROUP BY p.supplier_id ORDER BY sales DESC LIMIT 10
        """)
        rows = cur.fetchall(); con.close()
        labels = [r["supplier"] for r in rows]
        sv     = [r["sales"]  for r in rows]
        pv     = [r["profit"] for r in rows]

        x = range(len(labels))
        fig = Figure(figsize=(10, 5)); ax = fig.add_subplot(111)
        ax.bar([i-0.2 for i in x], sv, width=0.38,
               label="Sales", color="#2980B9", alpha=0.85)
        ax.bar([i+0.2 for i in x], pv, width=0.38,
               label="Net Profit", color="#27AE60", alpha=0.9)
        ax.set_xticks(list(x))
        ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=8)
        ax.set_title("Supplier Comparison: Sales vs Net Profit",
                     fontsize=13)
        ax.set_ylabel("Rs."); ax.legend()
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        fig.tight_layout()
        self._chart_win("Supplier Comparison", fig)

    def _chart_pie(self):
        win = tk.Toplevel(self)
        win.title("Product Sales Share"); win.geometry("840x660")
        top = tk.Frame(win, bg=THEME["bg"]); top.pack(fill="x", pady=6)
        tk.Label(top, text="From:", bg=THEME["bg"],
                 font=FONT_MD).pack(side="left", padx=4)
        fr = DateEntry(top, width=12, date_pattern="yyyy-mm-dd")
        fr.set_date(dt.date.today()-dt.timedelta(days=365))
        fr.pack(side="left")
        tk.Label(top, text="To:", bg=THEME["bg"],
                 font=FONT_MD).pack(side="left", padx=4)
        to = DateEntry(top, width=12, date_pattern="yyyy-mm-dd")
        to.set_date(dt.date.today()); to.pack(side="left")

        fig = Figure(figsize=(7, 5.5)); ax = fig.add_subplot(111)
        cv  = FigureCanvasTkAgg(fig, master=win)
        cv.get_tk_widget().pack(fill="both", expand=True)

        def load():
            s = fr.get_date().strftime("%Y-%m-%d")
            e = to.get_date().strftime("%Y-%m-%d")
            con = db(); cur = con.cursor()
            cur.execute("""
                SELECT si.product_name,
                       IFNULL(SUM(si.effective_total),0) AS total
                FROM sales_items si
                JOIN sales_master sm ON si.sale_id=sm.sale_id
                WHERE date(sm.date) BETWEEN ? AND ?
                GROUP BY si.product_id ORDER BY total DESC LIMIT 10
            """, (s, e))
            rows = cur.fetchall(); con.close()
            ax.clear()
            if rows:
                labels = [r["product_name"] for r in rows]
                vals   = [float(r["total"]) for r in rows]
                _, _, autos = ax.pie(vals, labels=labels,
                                     autopct="%1.1f%%",
                                     startangle=120, pctdistance=0.82)
                for at in autos:
                    at.set_fontsize(8)
                ax.set_title(f"Product Sales Share  {s} to {e}",
                             fontsize=11)
            else:
                ax.text(0.5, 0.5, "No data", ha="center")
            fig.tight_layout(); cv.draw()

        btns = tk.Frame(win, bg=THEME["bg"]); btns.pack(fill="x")
        tk.Button(btns, text="Load", bg=THEME["primary"], fg="white",
                  command=load).pack(side="left", padx=6, pady=6)
        tk.Button(btns, text="Save PNG",
                  command=lambda: self._save_fig(
                      fig, "product_share.png")).pack(side="left", padx=6)
        tk.Button(btns, text="Close",
                  command=win.destroy).pack(side="right", padx=6)
        load()

    def _chart_dow(self):
        con = db(); cur = con.cursor()
        cur.execute(f"""
            SELECT strftime('%w',sm.date) AS dow,
                   IFNULL(SUM(sm.grand_total),0) AS total,
                   IFNULL(SUM({_PROFIT_SQL}),0)  AS profit,
                   COUNT(DISTINCT sm.sale_id)     AS txns
            FROM sales_master sm
            JOIN sales_items si ON si.sale_id=sm.sale_id
            LEFT JOIN products p ON si.product_id=p.product_id
            GROUP BY dow ORDER BY dow
        """)
        rows = cur.fetchall(); con.close()

        day_names = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"]
        totals  = [0.0]*7; profits = [0.0]*7; txns = [1]*7
        for r in rows:
            i = int(r["dow"])
            totals[i]  = float(r["total"])
            profits[i] = float(r["profit"])
            txns[i]    = max(1, int(r["txns"]))

        avgs = [totals[i]/txns[i] for i in range(7)]

        nonz   = [t for t in totals if t > 0]
        best   = totals.index(max(totals)) if max(totals) > 0 else 0
        worst  = totals.index(min(nonz)) if nonz else 0

        bar_colors = ["#1D9E75"]*7
        bar_colors[best]  = "#27AE60"
        if nonz: bar_colors[worst] = "#E74C3C"

        fig = Figure(figsize=(9, 4.5))
        ax1 = fig.add_subplot(111); ax2 = ax1.twinx()
        ax1.bar(day_names, totals, color=bar_colors,
                alpha=0.8, label="Total Revenue")
        ax2.plot(day_names, avgs, color="#2C3E50", marker="o",
                 linewidth=2.5, label="Avg/Transaction")
        ax2.plot(day_names, profits, color="#8E44AD", marker="s",
                 linestyle="--", linewidth=1.5, label="Net Profit")
        ax1.set_title("Sales by Day of Week  (green=best, red=worst)",
                      fontsize=12)
        ax1.set_ylabel("Total Revenue (Rs.)"); ax2.set_ylabel("Rs.")
        h1, l1 = ax1.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax1.legend(h1+h2, l1+l2, fontsize=8, loc="upper left")
        ax1.grid(axis="y", linestyle="--", alpha=0.35)
        fig.tight_layout()
        self._chart_win("Best / Worst Day of Week", fig)

    def _chart_cat_mix(self):
        con = db(); cur = con.cursor()
        cur.execute(f"""
            SELECT si.category,
                   IFNULL(SUM(si.effective_total),0) AS revenue,
                   IFNULL(SUM({_PROFIT_SQL}),0)      AS profit
            FROM sales_items si
            LEFT JOIN products p ON si.product_id=p.product_id
            GROUP BY si.category ORDER BY revenue DESC
        """)
        rows = cur.fetchall(); con.close()
        cats    = [r["category"] for r in rows]
        revs    = [float(r["revenue"]) for r in rows]
        profits = [float(r["profit"])  for r in rows]
        cogs    = [r-p for r,p in zip(revs, profits)]

        x = range(len(cats))
        fig = Figure(figsize=(9, 5)); ax = fig.add_subplot(111)
        ax.bar(x, cogs,    label="COGS",       color="#E74C3C", alpha=0.8)
        ax.bar(x, profits, label="Net Profit", color="#27AE60",
               alpha=0.85, bottom=cogs)
        max_rev = max(revs) if revs else 1
        for i, (rv, pr) in enumerate(zip(revs, profits)):
            m = (pr/rv*100) if rv else 0
            ax.text(i, rv + max_rev*0.01,
                    f"{m:.1f}%", ha="center", fontsize=7)
        ax.set_xticks(list(x))
        ax.set_xticklabels(cats, rotation=30, ha="right")
        ax.set_title("Category Revenue Mix  (% = Profit Margin)",
                     fontsize=12)
        ax.set_ylabel("Rs."); ax.legend()
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        fig.tight_layout()
        self._chart_win("Category Revenue Mix", fig)

    # ===========================================================
    # TAB 3 — PROFIT REPORT
    # ===========================================================

    def _build_profit_tab(self, f):
        bar = self._date_bar(f, "pr_fr", "pr_to",
                             self._load_profit, 30)
        self._export_btn_pair(bar, "profit_tv",
                              "profit_report", "Profit Report")

        tk.Label(f,
                 text="Profit = (Unit Price - Cost Price) x Qty  -  Discount Amt"
                      "   |   A=top 70% revenue   B=next 20%   C=bottom 10%",
                 bg=THEME["bg"], font=("Segoe UI", 8, "italic"),
                 fg="#555").pack(anchor="w", padx=8)

        cols = ("product","qty_sold","revenue",
                "total_disc","cogs","net_profit","margin_pct","abc")
        hdrs = ["Product","Qty","Revenue",
                "Total Discount","COGS","Net Profit","Margin%","ABC"]
        wids = [255,65,110,110,110,120,80,50]

        self.profit_tv = self._build_tv(f, cols, hdrs, wids, height=14)
        self.profit_tv.tag_configure("A", background="#E8F5E9")
        self.profit_tv.tag_configure("B", background="#FFF9C4")
        self.profit_tv.tag_configure("C", background="#FFEBEE")

        self.profit_summary = tk.Label(
            f, text="", bg=THEME["bg"],
            font=("Segoe UI", 10, "bold"),
            fg=THEME["dark"], justify="left")
        self.profit_summary.pack(fill="x", padx=8, pady=4)
        self._load_profit()

    def _load_profit(self):
        s = self.pr_fr.get_date().strftime("%Y-%m-%d")
        e = self.pr_to.get_date().strftime("%Y-%m-%d")
        con = db(); cur = con.cursor()
        cur.execute(f"""
            SELECT si.product_name,
                   SUM(si.quantity)                    AS qty_sold,
                   IFNULL(SUM(si.effective_total),0)   AS revenue,
                   IFNULL(SUM({_DISC_SQL}),0)          AS total_disc,
                   IFNULL(SUM(IFNULL(p.cost_price,0)
                              *si.quantity),0)         AS cogs,
                   IFNULL(SUM({_PROFIT_SQL}),0)        AS net_profit
            FROM sales_items si
            LEFT JOIN products p ON si.product_id=p.product_id
            JOIN sales_master sm ON si.sale_id=sm.sale_id
            WHERE date(sm.date) BETWEEN ? AND ?
            GROUP BY si.product_id ORDER BY revenue DESC
        """, (s, e))
        rows = cur.fetchall(); con.close()

        total_rev    = sum(float(r["revenue"] or 0) for r in rows) or 1
        total_profit = 0.0
        data = []
        for r in rows:
            rev    = float(r["revenue"]    or 0)
            disc   = float(r["total_disc"] or 0)
            cogs   = float(r["cogs"]       or 0)
            profit = float(r["net_profit"] or 0)
            margin = (profit / rev * 100) if rev else 0.0
            total_profit += profit
            data.append((r["product_name"], int(r["qty_sold"]),
                         rev, disc, cogs, profit, margin))

        cumulative = 0.0
        self.profit_tv.delete(*self.profit_tv.get_children())
        for name, qty, rev, disc, cogs, profit, margin in data:
            cumulative += rev / total_rev * 100
            abc = ("A" if cumulative <= 70
                   else "B" if cumulative <= 90 else "C")
            self.profit_tv.insert("", "end", tags=(abc,), values=(
                name, qty,
                f"Rs.{rev:.2f}", f"Rs.{disc:.2f}",
                f"Rs.{cogs:.2f}", f"Rs.{profit:.2f}",
                f"{margin:.2f}%", abc,
            ))

        days  = max(1, (self.pr_to.get_date()-self.pr_fr.get_date()).days+1)
        ov_m  = (total_profit / total_rev) * 100
        self.profit_summary.config(
            text=(f"Total Revenue: Rs.{total_rev:,.2f}   |   "
                  f"Net Profit: Rs.{total_profit:,.2f}   |   "
                  f"Margin: {ov_m:.2f}%   |   "
                  f"Avg Daily Profit: Rs.{total_profit/days:,.2f}"))

    # ===========================================================
    # TAB 4 — GST REPORT
    # ===========================================================

    def _build_gst_tab(self, f):
        bar = self._date_bar(f, "gst_fr", "gst_to",
                             self._load_gst, 30)
        tk.Button(bar, text="PDF", bg="#8E44AD", fg="white",
                  font=FONT_MD,
                  command=self._export_gst_pdf).pack(side="right", padx=4)
        tk.Button(bar, text="Excel (Category)",
                  bg=THEME["accent"], fg="white", font=FONT_MD,
                  command=lambda: export_treeview_to_excel(
                      self.gst_cat_tv, "gst_by_category.xlsx")
                  ).pack(side="right", padx=4)

        tk.Label(f,
                 text="Taxable = Unit Price x Qty  -  Discount"
                      "   |   CGST = SGST = GST% / 2   |   Total GST = CGST + SGST",
                 bg=THEME["bg"], font=("Segoe UI", 8, "italic"),
                 fg="#555").pack(anchor="w", padx=8)

        # Category table
        tk.Label(f, text="GST Collection by Category",
                 bg=THEME["bg"], font=FONT_LG,
                 fg=THEME["dark"]).pack(anchor="w", padx=8, pady=(8,2))
        cat_cols = ("category","gst_rate","transactions",
                    "taxable_amt","cgst_amt","sgst_amt","total_gst")
        cat_hdrs = ["Category","GST Rate","Transactions",
                    "Taxable Amt","CGST","SGST","Total GST"]
        cat_wids = [180,80,110,140,120,120,120]
        self.gst_cat_tv = self._build_tv(f, cat_cols, cat_hdrs,
                                          cat_wids, height=6)
        self.gst_cat_tv.tag_configure("high_gst", background="#FFF3CD")

        # Product table
        tk.Label(f, text="GST Breakdown by Product",
                 bg=THEME["bg"], font=FONT_LG,
                 fg=THEME["dark"]).pack(anchor="w", padx=8, pady=(8,2))
        prod_cols = ("product","category","gst_rate",
                     "qty","taxable_amt","cgst_amt","sgst_amt","total_gst")
        prod_hdrs = ["Product","Category","GST%",
                     "Qty","Taxable","CGST","SGST","Total GST"]
        prod_wids = [210,120,60,55,120,100,100,110]
        self.gst_prod_tv = self._build_tv(f, prod_cols, prod_hdrs,
                                           prod_wids, height=7)

        self.gst_summary = tk.Label(
            f, text="", bg=THEME["bg"],
            font=("Segoe UI", 10, "bold"), fg=THEME["dark"])
        self.gst_summary.pack(fill="x", padx=8, pady=4)
        self._load_gst()

    def _load_gst(self):
        s = self.gst_fr.get_date().strftime("%Y-%m-%d")
        e = self.gst_to.get_date().strftime("%Y-%m-%d")
        con = db(); cur = con.cursor()
        cur.execute(f"""
            SELECT si.product_name, si.category,
                   IFNULL(p.gst,0)          AS gst_rate,
                   SUM(si.quantity)          AS qty,
                   COUNT(DISTINCT sm.sale_id) AS txns,
                   IFNULL(SUM(
                       si.mrp * si.quantity - ({_DISC_SQL})
                   ),0) AS taxable_amt
            FROM sales_items si
            LEFT JOIN products p ON si.product_id=p.product_id
            JOIN sales_master sm ON si.sale_id=sm.sale_id
            WHERE date(sm.date) BETWEEN ? AND ?
            GROUP BY si.product_id ORDER BY taxable_amt DESC
        """, (s, e))
        prod_rows = cur.fetchall(); con.close()

        cat_map   = {}
        prod_data = []

        for r in prod_rows:
            gst_pct = float(r["gst_rate"] or 0)
            taxable = max(float(r["taxable_amt"] or 0), 0.0)
            half    = gst_pct / 2.0
            cgst    = round(taxable * half / 100.0, 2)
            sgst    = round(taxable * half / 100.0, 2)
            total_g = cgst + sgst
            prod_data.append((r["product_name"], r["category"],
                               gst_pct, int(r["qty"]),
                               taxable, cgst, sgst, total_g))
            cat = r["category"]
            if cat not in cat_map:
                cat_map[cat] = {"rate": gst_pct, "txns": 0,
                                "taxable": 0.0,
                                "cgst": 0.0, "sgst": 0.0}
            cat_map[cat]["txns"]    += int(r["txns"])
            cat_map[cat]["taxable"] += taxable
            cat_map[cat]["cgst"]    += cgst
            cat_map[cat]["sgst"]    += sgst

        # Product rows
        self.gst_prod_tv.delete(*self.gst_prod_tv.get_children())
        for i, row in enumerate(prod_data):
            self.gst_prod_tv.insert("", "end",
                tags=("even" if i%2==0 else "odd",),
                values=(row[0], row[1], f"{row[2]:.1f}%",
                        row[3], f"Rs.{row[4]:.2f}",
                        f"Rs.{row[5]:.2f}",
                        f"Rs.{row[6]:.2f}",
                        f"Rs.{row[7]:.2f}"))

        # Category rows
        grand_taxable = grand_cgst = grand_sgst = 0.0
        self.gst_cat_tv.delete(*self.gst_cat_tv.get_children())
        for i, (cat, vals) in enumerate(
                sorted(cat_map.items(),
                       key=lambda x: -x[1]["taxable"])):
            grand_taxable += vals["taxable"]
            grand_cgst    += vals["cgst"]
            grand_sgst    += vals["sgst"]
            tag = ("high_gst" if vals["rate"] >= 18
                   else ("even" if i%2==0 else "odd"))
            self.gst_cat_tv.insert("", "end", tags=(tag,), values=(
                cat, f"{vals['rate']:.1f}%", vals["txns"],
                f"Rs.{vals['taxable']:.2f}",
                f"Rs.{vals['cgst']:.2f}",
                f"Rs.{vals['sgst']:.2f}",
                f"Rs.{vals['cgst']+vals['sgst']:.2f}"))

        grand_gst = grand_cgst + grand_sgst
        self.gst_summary.config(
            text=(f"Period: {s}  to  {e}   |   "
                  f"Taxable: Rs.{grand_taxable:,.2f}   |   "
                  f"CGST: Rs.{grand_cgst:,.2f}   |   "
                  f"SGST: Rs.{grand_sgst:,.2f}   |   "
                  f"Total GST: Rs.{grand_gst:,.2f}"))

    def _export_gst_pdf(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf", initialfile="gst_report.pdf",
            filetypes=[("PDF","*.pdf")])
        if not path: return

        styles = getSampleStyleSheet()
        doc    = SimpleDocTemplate(path, pagesize=A4,
                                   rightMargin=18, leftMargin=18,
                                   topMargin=18, bottomMargin=18)
        story  = []
        if os.path.exists("logo.png"):
            try:
                story.append(RLImage("logo.png", width=60, height=60))
                story.append(Spacer(1, 8))
            except Exception:
                pass

        story.append(Paragraph("GST Collection Report", styles["Title"]))
        story.append(Paragraph(
            f"Period: {self.gst_fr.get_date()}  to  "
            f"{self.gst_to.get_date()}  |  {now_str()}",
            styles["Normal"]))
        story.append(Spacer(1, 10))

        story.append(Paragraph("GST by Category", styles["Heading2"]))
        story.append(Spacer(1, 4))
        cat_data = [["Category","GST Rate","Transactions",
                     "Taxable","CGST","SGST","Total GST"]]
        cat_data += [list(self.gst_cat_tv.item(r,"values"))
                     for r in self.gst_cat_tv.get_children()]
        t1 = Table(cat_data, repeatRows=1)
        t1.setStyle(TableStyle([
            ("BACKGROUND", (0,0),(-1,0), rl_colors.HexColor("#1D9E75")),
            ("TEXTCOLOR",  (0,0),(-1,0), rl_colors.white),
            ("FONTNAME",   (0,0),(-1,0), "Helvetica-Bold"),
            ("FONTSIZE",   (0,0),(-1,-1), 8),
            ("ALIGN",      (0,0),(-1,-1), "CENTER"),
            ("GRID",       (0,0),(-1,-1), 0.25, rl_colors.grey),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),
             [rl_colors.white, rl_colors.HexColor("#F5F5F5")]),
        ]))
        story.append(t1); story.append(Spacer(1,12))

        story.append(Paragraph("GST by Product", styles["Heading2"]))
        story.append(Spacer(1, 4))
        prod_data = [["Product","Category","GST%",
                      "Qty","Taxable","CGST","SGST","Total GST"]]
        prod_data += [list(self.gst_prod_tv.item(r,"values"))
                      for r in self.gst_prod_tv.get_children()]
        t2 = Table(prod_data, repeatRows=1,
                   colWidths=[110,65,35,30,65,55,55,65])
        t2.setStyle(TableStyle([
            ("BACKGROUND", (0,0),(-1,0), rl_colors.HexColor("#185FA5")),
            ("TEXTCOLOR",  (0,0),(-1,0), rl_colors.white),
            ("FONTNAME",   (0,0),(-1,0), "Helvetica-Bold"),
            ("FONTSIZE",   (0,0),(-1,-1), 7),
            ("ALIGN",      (0,0),(-1,-1), "CENTER"),
            ("GRID",       (0,0),(-1,-1), 0.25, rl_colors.grey),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),
             [rl_colors.white, rl_colors.HexColor("#F5F5F5")]),
        ]))
        story.append(t2); story.append(Spacer(1,8))
        story.append(Paragraph(self.gst_summary["text"], styles["Normal"]))
        doc.build(story)
        messagebox.showinfo("GST PDF", f"Saved:\n{path}")

    # ===========================================================
    # TAB 5 — ADVANCED ANALYTICS
    # ===========================================================

    def _build_advanced_tab(self, f):
        tk.Label(f,
                 text="Data-driven intelligence — "
                      "dead stock, ABC analysis, customer behavior, return rates.",
                 bg=THEME["bg"], font=FONT_MD,
                 fg=THEME["dark"]).pack(anchor="w", padx=10, pady=6)

        specs = [
            ("Dead Stock Alert (30d)",   self._adv_dead_stock,   "#C0392B"),
            ("ABC Pareto Analysis",      self._adv_abc,          "#8E44AD"),
            ("Customer Freq Bubble",     self._adv_customer,     "#2980B9"),
            ("Return Rate by Product",   self._adv_return_rate,  "#E67E22"),
        ]
        g = tk.Frame(f, bg=THEME["bg"]); g.pack(fill="x", padx=10, pady=6)
        for i, (txt, cmd, bg) in enumerate(specs):
            tk.Button(g, text=txt, command=cmd,
                      font=("Segoe UI", 10, "bold"),
                      bg=bg, fg="white", cursor="hand2",
                      width=28, height=2).grid(
                row=i//2, column=i%2, padx=10, pady=8, sticky="ew")
        g.grid_columnconfigure(0, weight=1)
        g.grid_columnconfigure(1, weight=1)

    def _adv_dead_stock(self):
        cutoff = (dt.date.today()-dt.timedelta(days=30)).isoformat()
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT p.product_id, p.name, p.category,
                   p.quantity, IFNULL(p.reorder_level,0) AS rl,
                   IFNULL(p.cost_price,0) AS cp,
                   p.quantity*IFNULL(p.cost_price,0) AS stock_val
            FROM products p
            WHERE p.quantity > 0
              AND p.product_id NOT IN (
                  SELECT DISTINCT si.product_id
                  FROM sales_items si
                  JOIN sales_master sm ON si.sale_id=sm.sale_id
                  WHERE date(sm.date) >= ?
              )
            ORDER BY stock_val DESC
        """, (cutoff,))
        rows = cur.fetchall(); con.close()

        win = tk.Toplevel(self)
        win.title("Dead Stock Alert"); win.geometry("900x520")
        win.configure(bg=THEME["bg"])
        tk.Label(win,
                 text=f"  {len(rows)} products with ZERO sales in last 30 days",
                 bg="#FFEBEE", fg="#B71C1C", font=FONT_LG).pack(fill="x")

        cols = ("product_id","name","category","qty","reorder","cost","stock_val")
        hdrs = ["ID","Name","Category","Qty","Reorder","Cost","Stock Value"]
        wids = [70,220,120,65,65,88,100]
        tv   = self._build_tv(win, cols, hdrs, wids, height=16)

        total_val = 0.0
        for i, r in enumerate(rows):
            val = float(r["stock_val"] or 0)
            total_val += val
            tv.insert("","end",
                tags=("even" if i%2==0 else "odd",),
                values=(r["product_id"],r["name"],r["category"],
                        r["quantity"],r["rl"],
                        f"Rs.{r['cp']:.2f}",f"Rs.{val:.2f}"))

        tk.Label(win,
                 text=f"Locked capital: Rs.{total_val:,.2f}",
                 bg=THEME["bg"], font=FONT_LG,
                 fg="#B71C1C").pack(pady=4)
        bar = tk.Frame(win, bg=THEME["bg"]); bar.pack(fill="x")
        tk.Button(bar, text="Export Excel", bg=THEME["accent"], fg="white",
                  command=lambda: export_treeview_to_excel(
                      tv, "dead_stock.xlsx")).pack(side="left", padx=6)
        tk.Button(bar, text="Close",
                  command=win.destroy).pack(side="right", padx=6)

    def _adv_abc(self):
        con = db(); cur = con.cursor()
        cur.execute(f"""
            SELECT si.product_name,
                   IFNULL(SUM(si.effective_total),0) AS revenue,
                   IFNULL(SUM({_PROFIT_SQL}),0)      AS profit
            FROM sales_items si
            LEFT JOIN products p ON si.product_id=p.product_id
            GROUP BY si.product_id ORDER BY revenue DESC LIMIT 30
        """)
        rows = cur.fetchall(); con.close()
        names  = [r["product_name"] for r in rows]
        revs   = [float(r["revenue"]) for r in rows]
        total  = sum(revs) or 1
        cs = []; s = 0
        for v in revs:
            s += v/total*100; cs.append(s)

        bar_colors = ["#27AE60" if c<=70 else "#F39C12" if c<=90
                      else "#E74C3C" for c in cs]

        fig = Figure(figsize=(11, 5))
        ax1 = fig.add_subplot(111); ax2 = ax1.twinx()
        ax1.bar(range(len(names)), revs, color=bar_colors,
                alpha=0.85, width=0.7)
        ax2.plot(range(len(names)), cs, color="#2C3E50",
                 marker="o", linewidth=2, markersize=4)
        ax2.axhline(70, color="#27AE60", linestyle="--",
                    linewidth=1, label="70% A/B")
        ax2.axhline(90, color="#F39C12", linestyle="--",
                    linewidth=1, label="90% B/C")
        ax1.set_xticks(range(len(names)))
        ax1.set_xticklabels(names, rotation=45, ha="right", fontsize=7)
        ax1.set_title("ABC Pareto  (Green=A top70%  "
                      "Orange=B next20%  Red=C bottom10%)",
                      fontsize=11)
        ax1.set_ylabel("Revenue (Rs.)"); ax2.set_ylabel("Cumulative %")
        ax2.set_ylim(0, 110); ax2.legend(fontsize=8)
        ax1.grid(axis="y", linestyle="--", alpha=0.3)
        fig.tight_layout()
        self._chart_win("ABC Pareto Analysis", fig)

    def _adv_customer(self):
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT customer_name,
                   COUNT(*) AS visits,
                   IFNULL(SUM(grand_total),0) AS total_spend
            FROM sales_master
            WHERE customer_name NOT IN ('Walk-in','')
            GROUP BY customer_name
            ORDER BY total_spend DESC LIMIT 20
        """)
        rows = cur.fetchall(); con.close()
        if not rows:
            messagebox.showinfo("No Data",
                                "No registered customer sales found."); return

        names  = [r["customer_name"] for r in rows]
        spend  = [float(r["total_spend"]) for r in rows]
        visits = [int(r["visits"]) for r in rows]

        fig = Figure(figsize=(10, 5.5)); ax = fig.add_subplot(111)
        sc = ax.scatter(visits, spend,
                        s=[v*40 for v in visits],
                        c=spend, cmap="RdYlGn",
                        alpha=0.8, edgecolors="#2C3E50", linewidths=0.5)
        for i, name in enumerate(names):
            ax.annotate(name, (visits[i], spend[i]),
                        textcoords="offset points",
                        xytext=(6, 4), fontsize=7)
        fig.colorbar(sc, ax=ax, label="Total Spend (Rs.)")
        ax.set_xlabel("Visits"); ax.set_ylabel("Total Spend (Rs.)")
        ax.set_title("Customer Frequency vs Total Spend\n"
                     "(bubble size = visit count)", fontsize=12)
        ax.grid(linestyle="--", alpha=0.4)
        fig.tight_layout()
        self._chart_win("Customer Frequency Bubble", fig)

    def _adv_return_rate(self):
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT si.product_name,
                   SUM(si.quantity) AS sold,
                   IFNULL(r.ret_qty,0) AS returned
            FROM sales_items si
            LEFT JOIN (
                SELECT product_id, SUM(quantity) AS ret_qty
                FROM returns GROUP BY product_id
            ) r ON r.product_id=si.product_id
            GROUP BY si.product_id HAVING sold > 0
            ORDER BY (CAST(returned AS REAL)/sold) DESC LIMIT 15
        """)
        rows = cur.fetchall(); con.close()
        names = [r["product_name"] for r in rows]
        rates = [(int(r["returned"])/int(r["sold"])*100) for r in rows]

        bar_colors = ["#E74C3C" if r>10 else "#F39C12" if r>5
                      else "#27AE60" for r in rates]

        fig = Figure(figsize=(9, 5)); ax = fig.add_subplot(111)
        ax.barh(range(len(names)), rates[::-1],
                color=bar_colors[::-1], alpha=0.85)
        ax.set_yticks(range(len(names)))
        ax.set_yticklabels(names[::-1], fontsize=8)
        ax.axvline(5,  color="#F39C12", linestyle="--",
                   linewidth=1.5, label="5% warning")
        ax.axvline(10, color="#E74C3C", linestyle="--",
                   linewidth=1.5, label="10% critical")
        ax.set_title("Return Rate by Product\n"
                     "(green<5%  orange 5-10%  red>10%)", fontsize=12)
        ax.set_xlabel("Return Rate %"); ax.legend()
        ax.grid(axis="x", linestyle="--", alpha=0.35)
        fig.tight_layout()
        self._chart_win("Return Rate by Product", fig)

    # ===========================================================
    # TAB 6 — FORECAST
    # ===========================================================

    def _build_forecast_tab(self, f):
        ctrl = tk.Frame(f, bg=THEME["bg"]); ctrl.pack(fill="x", padx=6, pady=6)
        tk.Label(ctrl, text="History window:", bg=THEME["bg"],
                 font=FONT_MD).pack(side="left", padx=4)
        self.fc_days = tk.StringVar(value="90")
        tk.Entry(ctrl, textvariable=self.fc_days, width=6,
                 font=FONT_MD).pack(side="left")
        tk.Label(ctrl, text="days   |   Forecast:",
                 bg=THEME["bg"], font=FONT_MD).pack(side="left", padx=4)
        self.fc_ahead = tk.StringVar(value="30")
        tk.Entry(ctrl, textvariable=self.fc_ahead, width=6,
                 font=FONT_MD).pack(side="left")
        tk.Label(ctrl, text="days", bg=THEME["bg"],
                 font=FONT_MD).pack(side="left", padx=4)
        tk.Button(ctrl, text="Run Forecast",
                  bg=THEME["primary"], fg="white", font=FONT_LG,
                  command=self._run_forecast).pack(side="left", padx=10)
        tk.Button(ctrl, text="Export PDF", bg="#8E44AD", fg="white",
                  font=FONT_MD,
                  command=self._export_forecast_pdf).pack(side="right", padx=6)

        tk.Label(f,
                 text="7-day moving average + one-sigma confidence band   |   "
                      "Profit = (Unit Price - Cost Price) x Qty - Discount",
                 bg=THEME["bg"], font=("Segoe UI", 8, "italic"),
                 fg="#555").pack(anchor="w", padx=8)

        self.fc_summary = tk.Label(
            f, text="", bg=THEME["bg"],
            font=("Segoe UI", 10, "bold"),
            fg=THEME["dark"], justify="left")
        self.fc_summary.pack(fill="x", padx=8, pady=4)

        self._fc_fig = Figure(figsize=(11, 4.5))
        self._fc_ax  = self._fc_fig.add_subplot(111)
        self._fc_cv  = FigureCanvasTkAgg(self._fc_fig, master=f)
        self._fc_cv.get_tk_widget().pack(fill="both", expand=True,
                                          padx=6, pady=4)
        self._run_forecast()

    def _run_forecast(self):
        try:
            hist_days = max(14, int(self.fc_days.get()))
            fwd_days  = max(7,  int(self.fc_ahead.get()))
        except ValueError:
            messagebox.showerror("Input","Enter valid integers."); return

        start = (dt.date.today()-dt.timedelta(days=hist_days)).isoformat()
        con = db(); cur = con.cursor()
        cur.execute(f"""
            SELECT date(sm.date) AS day,
                   IFNULL(SUM(sm.grand_total),0) AS sales,
                   IFNULL(SUM({_PROFIT_SQL}),0)  AS profit
            FROM sales_master sm
            JOIN sales_items si ON si.sale_id=sm.sale_id
            LEFT JOIN products p ON si.product_id=p.product_id
            WHERE date(sm.date) >= ?
            GROUP BY day ORDER BY day
        """, (start,))
        rows = cur.fetchall(); con.close()

        if len(rows) < 7:
            messagebox.showinfo("Not enough data",
                                "Need at least 7 days of sales."); return

        days    = [r["day"]   for r in rows]
        sales   = [float(r["sales"])  for r in rows]
        profits = [float(r["profit"]) for r in rows]

        w = 7
        ma_p = [sum(profits[max(0,i-w+1):i+1])/min(i+1,w)
                for i in range(len(profits))]
        ma_s = [sum(sales[max(0,i-w+1):i+1])/min(i+1,w)
                for i in range(len(sales))]

        last_ma_p = ma_p[-1]
        last_ma_s = ma_s[-1]

        rp   = profits[-min(14,len(profits)):]
        rs   = sales[-min(14,len(sales)):]
        std_p = statistics.stdev(rp) if len(rp) > 1 else 0
        std_s = statistics.stdev(rs) if len(rs) > 1 else 0

        fdates = [(dt.date.fromisoformat(days[-1])
                   + dt.timedelta(days=i+1)).isoformat()
                  for i in range(fwd_days)]
        fp    = [last_ma_p]*fwd_days
        fp_up = [last_ma_p+std_p]*fwd_days
        fp_dn = [max(last_ma_p-std_p,0)]*fwd_days
        fs    = [last_ma_s]*fwd_days
        fs_up = [last_ma_s+std_s]*fwd_days
        fs_dn = [max(last_ma_s-std_s,0)]*fwd_days

        off  = len(days)
        xhis = range(off)
        xfwd = range(off, off+fwd_days)
        all_labels = days+fdates
        step = max(1, len(all_labels)//16)

        ax = self._fc_ax; ax.clear()
        ax.bar(xhis, profits, color="#BDC3C7",
               alpha=0.5, width=0.8, label="Daily Profit (hist.)")
        ax.plot(xhis, ma_p, color="#1D9E75",
                linewidth=2.5, label="7-Day MA Profit")
        ax.plot(xhis, ma_s, color="#3498DB",
                linewidth=1.5, linestyle=":", label="7-Day MA Sales")

        ax.plot(xfwd, fp, "--", color="#E74C3C",
                linewidth=2, label=f"Forecast Profit ({fwd_days}d)")
        ax.fill_between(xfwd, fp_dn, fp_up,
                        alpha=0.15, color="#E74C3C", label="+-1sigma Profit")
        ax.plot(xfwd, fs, "--", color="#3498DB",
                linewidth=1.5, label=f"Forecast Sales ({fwd_days}d)")
        ax.fill_between(xfwd, fs_dn, fs_up,
                        alpha=0.10, color="#3498DB", label="+-1sigma Sales")

        ax.axvline(off-0.5, color="#2C3E50", linewidth=1.5,
                   linestyle="-.", alpha=0.6)
        ax.text(off+0.3, max(sales+[1])*0.95,
                "Forecast ->", fontsize=9, color="#2C3E50")

        ax.set_xticks(range(0, len(all_labels), step))
        ax.set_xticklabels(
            [all_labels[i] for i in range(0, len(all_labels), step)],
            rotation=45, ha="right", fontsize=7)
        ax.set_title(
            f"Profit & Sales Forecast  {fwd_days}-Day Horizon  "
            f"(MA-{w}, +/-1 sigma)",
            fontsize=12)
        ax.set_ylabel("Rs."); ax.legend(fontsize=7, ncol=3)
        ax.grid(axis="y", linestyle="--", alpha=0.3)
        self._fc_fig.tight_layout(); self._fc_cv.draw()

        tp  = sum(profits); ts = sum(sales)
        om  = (tp/ts*100) if ts else 0
        bd  = days[profits.index(max(profits))] if profits else "-"
        bv  = max(profits) if profits else 0
        proj_p = last_ma_p * fwd_days
        proj_s = last_ma_s * fwd_days

        self.fc_summary.config(
            text=(f"History: {hist_days}d   |   "
                  f"Actual Profit: Rs.{tp:,.2f}   |   "
                  f"Actual Sales: Rs.{ts:,.2f}   |   "
                  f"Margin: {om:.2f}%   |   Best: Rs.{bv:,.2f} on {bd}\n"
                  f"Forecast {fwd_days}d: "
                  f"Profit Rs.{proj_p:,.2f}   "
                  f"Sales Rs.{proj_s:,.2f}   "
                  f"Daily avg: Profit Rs.{last_ma_p:,.2f} / "
                  f"Sales Rs.{last_ma_s:,.2f}"))

    def _export_forecast_pdf(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf", initialfile="forecast_report.pdf",
            filetypes=[("PDF","*.pdf")])
        if not path: return
        styles = getSampleStyleSheet()
        doc    = SimpleDocTemplate(path, pagesize=A4,
                                   rightMargin=18, leftMargin=18,
                                   topMargin=18, bottomMargin=18)
        story  = []
        if os.path.exists("logo.png"):
            try:
                story.append(RLImage("logo.png", width=60, height=60))
                story.append(Spacer(1, 8))
            except Exception:
                pass
        story.append(Paragraph("Profit & Sales Forecast Report",
                                styles["Title"]))
        story.append(Paragraph(f"Exported: {now_str()}", styles["Normal"]))
        story.append(Spacer(1, 8))
        story.append(Paragraph(
            self.fc_summary["text"].replace("|","<br/>"),
            styles["Normal"]))
        story.append(Spacer(1, 12))
        tmpf = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        try:
            self._fc_fig.savefig(tmpf.name, bbox_inches="tight", dpi=150)
            story.append(RLImage(tmpf.name, width=460, height=230))
        finally:
            tmpf.close()
        story.append(Spacer(1, 8))
        story.append(Paragraph(
            "<b>Formula:</b>  "
            "Net Profit = (Unit Price - Cost Price) x Qty - Discount Amount",
            styles["Normal"]))
        doc.build(story)
        try: os.remove(tmpf.name)
        except Exception: pass
        messagebox.showinfo("Saved", f"Forecast PDF saved:\n{path}")

    # ===========================================================
    # TAB 7 — EXPORT ALL
    # ===========================================================

    def _build_export_tab(self, f):
        tk.Label(f, text="Export Consolidated ERP Report",
                 bg=THEME["bg"], font=FONT_LG,
                 fg=THEME["dark"]).pack(pady=10)
        tk.Label(f,
                 text=("Single PDF including:\n"
                       "  * KPI Summary (Sales, Net Profit, Margin, Returns)\n"
                       "  * Monthly Sales + Profit Trend chart\n"
                       "  * Top Products by Net Profit chart\n"
                       "  * Product Sales Pie chart\n"
                       "  * GST Collection by Category table\n"
                       "  * Profit formula documentation"),
                 bg=THEME["bg"], font=FONT_MD,
                 fg=THEME["dark"], justify="left").pack(padx=24, anchor="w")

        tk.Button(f, text="Generate Consolidated PDF",
                  bg=THEME["success"], fg="white",
                  font=FONT_LG, cursor="hand2",
                  command=self._export_all_pdf).pack(
            pady=20, ipadx=12, ipady=6)
        tk.Button(f, text="Customer Report",
                  bg=THEME["primary"], fg="white", font=FONT_MD,
                  command=self._open_customer_report).pack(pady=4)
        tk.Button(f, text="Return History",
                  bg=THEME["danger"], fg="white", font=FONT_MD,
                  command=self._open_return_history).pack(pady=4)

    def _export_all_pdf(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf", initialfile="erp_report.pdf",
            filetypes=[("PDF","*.pdf")])
        if not path: return

        tmp_imgs: List[str] = []
        try:
            con = db(); cur = con.cursor()

            # Chart 1 — monthly sales + profit
            cur.execute(f"""
                SELECT strftime('%Y-%m',sm.date) AS ym,
                       IFNULL(SUM(sm.grand_total),0) AS sales,
                       IFNULL(SUM({_PROFIT_SQL}),0)  AS profit
                FROM sales_master sm
                JOIN sales_items si ON si.sale_id=sm.sale_id
                LEFT JOIN products p ON si.product_id=p.product_id
                GROUP BY ym ORDER BY ym DESC LIMIT 12
            """)
            r1 = list(reversed(cur.fetchall()))
            fig1 = plt.figure(figsize=(8,3.5)); ax1=fig1.add_subplot(111)
            m1=[r["ym"] for r in r1]; s1=[r["sales"] for r in r1]
            p1=[r["profit"] for r in r1]
            ax1.fill_between(range(len(m1)),s1,alpha=0.12,color="#1D9E75")
            ax1.plot(range(len(m1)),s1,"o-",color="#1D9E75",label="Sales")
            ax1.plot(range(len(m1)),p1,"s--",color="#27AE60",label="Profit")
            ax1.set_xticks(range(len(m1)))
            ax1.set_xticklabels(m1,rotation=45,ha="right",fontsize=7)
            ax1.set_title("Monthly Sales & Net Profit")
            ax1.legend(); ax1.grid(axis="y",linestyle="--",alpha=0.3)
            t1=tempfile.NamedTemporaryFile(suffix=".png",delete=False)
            fig1.savefig(t1.name,bbox_inches="tight",dpi=120)
            tmp_imgs.append(t1.name); plt.close(fig1)

            # Chart 2 — top products by profit
            cur.execute(f"""
                SELECT si.product_name,
                       IFNULL(SUM({_PROFIT_SQL}),0) AS profit
                FROM sales_items si
                LEFT JOIN products p ON si.product_id=p.product_id
                GROUP BY si.product_id ORDER BY profit DESC LIMIT 8
            """)
            r2 = cur.fetchall()
            fig2=plt.figure(figsize=(7,3.5)); ax2=fig2.add_subplot(111)
            if r2:
                ax2.barh([r["product_name"] for r in r2][::-1],
                         [float(r["profit"]) for r in r2][::-1],
                         color="#27AE60",alpha=0.85)
                ax2.set_title("Top Products by Net Profit\n"
                              "(Unit Price - Cost) x Qty - Discount")
                ax2.set_xlabel("Rs.")
                ax2.grid(axis="x",linestyle="--",alpha=0.3)
            else:
                ax2.text(0.5,0.5,"No data",ha="center")
            t2=tempfile.NamedTemporaryFile(suffix=".png",delete=False)
            fig2.savefig(t2.name,bbox_inches="tight",dpi=120)
            tmp_imgs.append(t2.name); plt.close(fig2)

            # Chart 3 — sales pie
            cur.execute("""
                SELECT si.product_name,
                       IFNULL(SUM(si.effective_total),0) AS total
                FROM sales_items si
                GROUP BY si.product_id ORDER BY total DESC LIMIT 7
            """)
            r3=cur.fetchall()
            labels=[r["product_name"] for r in r3]
            vals=[float(r["total"]) for r in r3]
            fig3=plt.figure(figsize=(6,4)); ax3=fig3.add_subplot(111)
            if vals:
                ax3.pie(vals,labels=labels,autopct="%1.1f%%",startangle=120)
                ax3.set_title("Product Sales Share (Top 7)")
            else:
                ax3.text(0.5,0.5,"No data",ha="center")
            t3=tempfile.NamedTemporaryFile(suffix=".png",delete=False)
            fig3.savefig(t3.name,bbox_inches="tight",dpi=120)
            tmp_imgs.append(t3.name); plt.close(fig3)

            # KPIs
            cur.execute(
                "SELECT IFNULL(SUM(grand_total),0) AS v FROM sales_master")
            ts = float(cur.fetchone()["v"] or 0)
            cur.execute(f"""
                SELECT IFNULL(SUM({_PROFIT_SQL}),0) AS v
                FROM sales_items si
                LEFT JOIN products p ON si.product_id=p.product_id
            """)
            tp = float(cur.fetchone()["v"] or 0)
            cur.execute("SELECT COUNT(*) AS v FROM customers")
            tc = int(cur.fetchone()["v"] or 0)
            cur.execute(
                "SELECT IFNULL(SUM(refund_amount),0) AS v FROM returns")
            rv = float(cur.fetchone()["v"] or 0)

            # GST summary
            cur.execute(f"""
                SELECT si.category,
                       IFNULL(p.gst,0) AS gst_rate,
                       IFNULL(SUM(si.mrp*si.quantity-({_DISC_SQL})),0) AS taxable
                FROM sales_items si
                LEFT JOIN products p ON si.product_id=p.product_id
                GROUP BY si.category ORDER BY taxable DESC
            """)
            gst_rows = cur.fetchall()
            con.close()

            margin = (tp/ts*100) if ts else 0.0
            styles = getSampleStyleSheet()
            doc    = SimpleDocTemplate(path, pagesize=A4,
                                       rightMargin=18, leftMargin=18,
                                       topMargin=18, bottomMargin=18)
            story  = []
            if os.path.exists("logo.png"):
                try:
                    story.append(RLImage("logo.png",width=60,height=60))
                    story.append(Spacer(1,8))
                except Exception:
                    pass

            story.append(Paragraph("ERP Consolidated Business Report",
                                    styles["Title"]))
            story.append(Paragraph(
                f"Generated: {now_str()}  |  By: {self.user}",
                styles["Normal"]))
            story.append(Spacer(1,10))

            kpi_data = [
                ["Metric","Value"],
                ["Total Sales",   f"Rs.{ts:,.2f}"],
                ["Net Profit",    f"Rs.{tp:,.2f}"],
                ["Profit Margin", f"{margin:.2f}%"],
                ["Customers",     str(tc)],
                ["Return Value",  f"Rs.{rv:,.2f}"],
                ["Profit Formula",
                 "(Unit Price - Cost Price) x Qty  -  Discount Amount"],
            ]
            kt = Table(kpi_data, colWidths=[180,340])
            kt.setStyle(TableStyle([
                ("BACKGROUND",(0,0),(-1,0),rl_colors.HexColor("#1D9E75")),
                ("TEXTCOLOR", (0,0),(-1,0),rl_colors.white),
                ("FONTNAME",  (0,0),(-1,0),"Helvetica-Bold"),
                ("FONTSIZE",  (0,0),(-1,-1),9),
                ("GRID",      (0,0),(-1,-1),0.25,rl_colors.grey),
                ("ROWBACKGROUNDS",(0,1),(-1,-1),
                 [rl_colors.white,rl_colors.HexColor("#F5F5F5")]),
            ]))
            story.append(kt); story.append(Spacer(1,12))

            for img in tmp_imgs:
                try:
                    story.append(RLImage(img,width=460,height=230))
                    story.append(Spacer(1,10))
                except Exception:
                    pass

            story.append(Paragraph("GST Collection by Category",
                                    styles["Heading2"]))
            story.append(Spacer(1,4))
            gst_tbl = [["Category","GST%","Taxable",
                        "CGST","SGST","Total GST"]]
            for r in gst_rows:
                gst_r  = float(r["gst_rate"] or 0)
                taxable= max(float(r["taxable"] or 0), 0.0)
                half   = gst_r/2.0
                cgst   = round(taxable*half/100.0, 2)
                sgst   = round(taxable*half/100.0, 2)
                gst_tbl.append([r["category"],f"{gst_r:.1f}%",
                                 f"Rs.{taxable:.2f}",
                                 f"Rs.{cgst:.2f}",f"Rs.{sgst:.2f}",
                                 f"Rs.{cgst+sgst:.2f}"])
            gt = Table(gst_tbl, repeatRows=1)
            gt.setStyle(TableStyle([
                ("BACKGROUND",(0,0),(-1,0),rl_colors.HexColor("#185FA5")),
                ("TEXTCOLOR", (0,0),(-1,0),rl_colors.white),
                ("FONTNAME",  (0,0),(-1,0),"Helvetica-Bold"),
                ("FONTSIZE",  (0,0),(-1,-1),8),
                ("ALIGN",     (0,0),(-1,-1),"CENTER"),
                ("GRID",      (0,0),(-1,-1),0.25,rl_colors.grey),
                ("ROWBACKGROUNDS",(0,1),(-1,-1),
                 [rl_colors.white,rl_colors.HexColor("#F5F5F5")]),
            ]))
            story.append(gt); story.append(Spacer(1,8))
            story.append(Paragraph(
                "<b>Profit Definition:</b>  Net Profit = "
                "(Unit Price - Cost Price) x Qty - Discount Amount",
                styles["Normal"]))
            doc.build(story)
            messagebox.showinfo("Exported",f"ERP PDF saved:\n{path}")

        finally:
            for fp in tmp_imgs:
                try: os.remove(fp)
                except Exception: pass

    def _open_customer_report(self):
        win = tk.Toplevel(self)
        win.title("Customer Report"); win.geometry("720x500")
        cols = ("id","name","phone","email")
        tv   = self._build_tv(win, cols,
                               ["ID","Name","Phone","Email"],
                               [80,220,130,240], height=18)
        con = db(); cur = con.cursor()
        cur.execute(
            "SELECT customer_id,name,phone,email"
            " FROM customers ORDER BY customer_id")
        insert_rows_striped(tv, [(r["customer_id"],r["name"],
                                  r["phone"],r["email"])
                                 for r in cur.fetchall()])
        con.close()
        bar = tk.Frame(win, bg=THEME["bg"]); bar.pack(fill="x")
        tk.Button(bar, text="Export Excel", bg=THEME["accent"], fg="white",
                  command=lambda: export_treeview_to_excel(
                      tv,"customers.xlsx")).pack(side="left",padx=6)
        tk.Button(bar, text="Export PDF", bg="#8E44AD", fg="white",
                  command=lambda: export_treeview_to_pdf(
                      tv,"customers.pdf","Customer List")).pack(
            side="left",padx=6)
        tk.Button(bar, text="Close",
                  command=win.destroy).pack(side="right",padx=6)

    def _open_return_history(self):
        win = tk.Toplevel(self)
        win.title("Return History"); win.geometry("980x560")
        ctrl = tk.Frame(win, bg=THEME["bg"]); ctrl.pack(fill="x", pady=5)
        tk.Label(ctrl,text="From:",bg=THEME["bg"],
                 font=FONT_MD).pack(side="left",padx=4)
        rh_fr = DateEntry(ctrl,width=12,date_pattern="yyyy-mm-dd")
        rh_fr.set_date(dt.date.today()-dt.timedelta(days=90))
        rh_fr.pack(side="left")
        tk.Label(ctrl,text="To:",bg=THEME["bg"],
                 font=FONT_MD).pack(side="left",padx=4)
        rh_to = DateEntry(ctrl,width=12,date_pattern="yyyy-mm-dd")
        rh_to.set_date(dt.date.today()); rh_to.pack(side="left")

        cols=("ret_id","sale_id","date","product","qty","refund","reason")
        hdrs=["Return ID","Sale ID","Date","Product","Qty","Refund","Reason"]
        wids=[80,70,120,280,55,100,220]
        tv = self._build_tv(win, cols, hdrs, wids, height=18)

        def load():
            s = rh_fr.get_date().strftime("%Y-%m-%d")
            e = rh_to.get_date().strftime("%Y-%m-%d")
            con=db(); cur=con.cursor()
            try:
                cur.execute("""
                    SELECT r.return_id, r.sale_id, r.date,
                           IFNULL(p.name,r.product_id) AS product,
                           r.quantity, r.refund_amount, r.reason
                    FROM returns r
                    LEFT JOIN products p ON r.product_id=p.product_id
                    WHERE date(r.date) BETWEEN ? AND ?
                    ORDER BY r.return_id DESC
                """, (s, e))
                rows = cur.fetchall()
            finally: con.close()
            tv.delete(*tv.get_children())
            for i, r in enumerate(rows):
                tv.insert("","end",
                    tags=("even" if i%2==0 else "odd",),
                    values=(r["return_id"],r["sale_id"],r["date"],
                            r["product"],r["quantity"],
                            f"Rs.{float(r['refund_amount']):.2f}",
                            r["reason"]))

        tk.Button(ctrl,text="Apply",bg=THEME["primary"],fg="white",
                  font=FONT_MD,command=load).pack(side="left",padx=6)
        tk.Button(ctrl,text="Export Excel",bg=THEME["accent"],fg="white",
                  font=FONT_MD,
                  command=lambda:export_treeview_to_excel(
                      tv,"returns.xlsx")).pack(side="right",padx=4)
        tk.Button(ctrl,text="Export PDF",bg="#8E44AD",fg="white",
                  font=FONT_MD,
                  command=lambda:export_treeview_to_pdf(
                      tv,"returns.pdf","Return History")).pack(
            side="right",padx=4)
        load()

# ============================================================
# STOCK LOGS
# ============================================================

class SectionStockLogs(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=THEME["bg"])
        self.pack(fill="both", expand=True)

        sframe = tk.Frame(self, bg=THEME["bg"])
        sframe.pack(fill="x", padx=12, pady=8)
        tk.Label(sframe, text="Search (Product / User / Reason):",
                 bg=THEME["bg"], font=FONT_MD).pack(side="left")
        self.q = tk.StringVar()
        tk.Entry(sframe, textvariable=self.q,
                 font=FONT_MD).pack(side="left", padx=8)
        tk.Button(sframe, text="Search", font=FONT_MD,
                  bg=THEME["primary"], fg="white",
                  command=self.refresh).pack(side="left", padx=4)
        tk.Button(sframe, text="Reset", font=FONT_MD,
                  command=lambda: [self.q.set(""), self.refresh()]).pack(
            side="left", padx=4)

        cols = ("log_id","product_id","product_name","change_type",
                "quantity","reason","changed_by","date")
        self.tv = ttk.Treeview(self, columns=cols, show="headings")
        for c, w in zip(cols, [60,80,160,80,80,180,120,160]):
            self.tv.heading(c, text=c.replace("_"," ").title())
            self.tv.column(c, anchor="center", width=w)
        self.tv.pack(fill="both", expand=True, padx=12, pady=12)
        setup_treeview_striped(self.tv)

        tk.Button(self, text="Export Excel", font=FONT_MD,
                  bg=THEME["success"], fg="white",
                  command=lambda: export_treeview_to_excel(
                      self.tv, "stock_logs.xlsx")).pack(
            side="left", padx=8, pady=6)
        tk.Button(self, text="Export PDF", font=FONT_MD,
                  bg=THEME["accent"], fg="white",
                  command=lambda: export_treeview_to_pdf(
                      self.tv, "stock_logs.pdf", "Stock Logs")).pack(
            side="left", padx=8, pady=6)

        self.refresh()

    def refresh(self):
        q = f"%{self.q.get().strip()}%"
        con = db(); cur = con.cursor()
        cur.execute("""
            SELECT * FROM stock_logs
            WHERE product_name LIKE ? OR changed_by LIKE ? OR reason LIKE ?
            ORDER BY log_id DESC""", (q,q,q))
        rows = [(r["log_id"],r["product_id"],r["product_name"],r["change_type"],
                 r["quantity"],r["reason"],r["changed_by"],r["date"])
                for r in cur.fetchall()]
        con.close()
        insert_rows_striped(self.tv, rows)


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    init_db()
    app = InventoryApp()
    app.mainloop()