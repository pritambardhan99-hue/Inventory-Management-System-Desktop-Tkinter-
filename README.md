# Inventory Management System — Desktop (Tkinter)

A full-featured desktop Inventory Management System built with Python and Tkinter. Designed for small retail businesses 

## Features

- **Authentication** — Login with bcrypt-hashed passwords, OTP-based password reset via email
- **Employee Management** — Add/edit employees, auto-generate login credentials, send via email
- **Supplier Management** — Full CRUD, purchase order history, payment tracking
- **Product Management** — SKU management, GST per category, reorder alerts, barcode generation, audit log
- **Sales & POS** — Cart system, USB barcode scanner support, GST breakdown, PDF invoice generation, email invoice
- **Customer Management** — CRUD, bulk email/SMS
- **Reports (Admin only)** — Sales history, 7 interactive charts, profit report with ABC analysis, GST report (CGST/SGST), dead stock alert, customer frequency bubble chart, return rate, profit & sales forecasting, consolidated PDF export
- **Stock Logs** — Full in/out log with Excel/PDF export
- **Returns & Refunds** — Per-item refund processing, stock auto-restored

## Tech Stack

| Library | Purpose |
|---|---|
| `tkinter` / `ttkthemes` | GUI |
| `sqlite3` | Local database |
| `bcrypt` | Password hashing |
| `reportlab` | PDF invoice generation |
| `matplotlib` | Charts & graphs |
| `pandas` / `openpyxl` | Excel export |
| `tkcalendar` | Date pickers |
| `Pillow` | Image handling |
| `smtplib` | Email (Gmail SMTP) |

## Setup

### Prerequisites
```
Python 3.10+
```

### Install dependencies
```bash
pip install bcrypt pillow reportlab pandas openpyxl matplotlib tkcalendar python-barcode
```

### Run
```bash
python inventory_19_fixed.py
```

Default login:
- **Username:** `admin`
- **Password:** `admin123`

> ⚠️ Change the admin password after first login.

## Configuration

Before deploying, move credentials out of the source file. In `inventory_19_fixed.py`, update:

```python
SENDER_EMAIL    = "your_email@gmail.com"
SENDER_PASSWORD = "your_app_password"
```

Use a Gmail App Password (not your main password). In production, load these from a `.env` file using `python-dotenv`.

## Database

SQLite database (`inventory19.db`) is created automatically on first run in the same directory as the script.



## License

MIT
