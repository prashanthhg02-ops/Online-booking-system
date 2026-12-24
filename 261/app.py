import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).parent
DATABASE = ROOT / "bookings.db"
HOST = "127.0.0.1"
PORT = 8000
SLOT_TIMES = [
    f"{hour:02d}:{minute:02d}"
    for hour in range(9, 17)
    for minute in (0, 30)
]
SERVICES = [
    ("consultation", "Initial consultation"),
    ("follow-up", "Follow-up appointment"),
    ("support", "General support session"),
]


def connect_database():
    connection = sqlite3.connect(DATABASE, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def database_connection():
    connection = connect_database()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database():
    with database_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS services (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                service_id TEXT NOT NULL REFERENCES services(id),
                customer_name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT NOT NULL DEFAULT '',
                appointment_date TEXT NOT NULL,
                appointment_time TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (appointment_date, appointment_time)
            )
            """
        )
        connection.executemany(
            "INSERT OR IGNORE INTO services (id, name) VALUES (?, ?)",
            SERVICES,
        )


def valid_appointment_date(value):
    try:
        requested = date.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    today = date.today()
    if requested < today or requested > today + timedelta(days=90):
        return None
    return requested


class BookingHandler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def serve_asset(self, filename, content_type):
        path = ROOT / "static" / filename
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            return self.serve_asset("index.html", "text/html; charset=utf-8")
        if parsed.path == "/styles.css":
            return self.serve_asset("styles.css", "text/css; charset=utf-8")
        if parsed.path == "/app.js":
            return self.serve_asset("app.js", "text/javascript; charset=utf-8")
        if parsed.path == "/api/services":
            with database_connection() as connection:
                services = [
                    dict(row)
                    for row in connection.execute(
                        "SELECT id, name FROM services ORDER BY name"
                    )
                ]
            return self.send_json(200, {"services": services})
        if parsed.path == "/api/availability":
            query = parse_qs(parsed.query)
            requested_date = valid_appointment_date(
                query.get("date", [None])[0]
            )
            if requested_date is None:
                return self.send_json(
                    400, {"error": "Choose a date within the next 90 days."}
                )
            with database_connection() as connection:
                booked = {
                    row["appointment_time"]
                    for row in connection.execute(
                        """
                        SELECT appointment_time FROM appointments
                        WHERE appointment_date = ?
                        """,
                        (requested_date.isoformat(),),
                    )
                }
            return self.send_json(
                200,
                {
                    "date": requested_date.isoformat(),
                    "slots": [slot for slot in SLOT_TIMES if slot not in booked],
                },
            )
        return self.send_json(404, {"error": "Not found."})

    def do_POST(self):
        if urlparse(self.path).path != "/api/bookings":
            return self.send_json(404, {"error": "Not found."})

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.send_json(400, {"error": "Invalid request body."})
        if content_length <= 0 or content_length > 16_384:
            return self.send_json(400, {"error": "Invalid request body."})

        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return self.send_json(400, {"error": "Invalid JSON request."})
        if not isinstance(payload, dict):
            return self.send_json(400, {"error": "Invalid booking details."})

        service_id = payload.get("service_id")
        name = payload.get("name")
        email = payload.get("email")
        phone = payload.get("phone", "")
        notes = payload.get("notes", "")
        appointment_date = payload.get("date")
        appointment_time = payload.get("time")

        if not isinstance(service_id, str) or service_id not in dict(SERVICES):
            return self.send_json(400, {"error": "Choose a valid service."})
        if not isinstance(name, str) or not 2 <= len(name.strip()) <= 80:
            return self.send_json(
                400, {"error": "Name must be between 2 and 80 characters."}
            )
        if (
            not isinstance(email, str)
            or len(email) > 254
            or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip())
        ):
            return self.send_json(400, {"error": "Enter a valid email address."})
        if not isinstance(phone, str) or len(phone) > 30:
            return self.send_json(
                400, {"error": "Phone number must be 30 characters or fewer."}
            )
        if not isinstance(notes, str) or len(notes) > 500:
            return self.send_json(
                400, {"error": "Notes must be 500 characters or fewer."}
            )
        requested_date = valid_appointment_date(appointment_date)
        if requested_date is None:
            return self.send_json(
                400, {"error": "Choose a date within the next 90 days."}
            )
        if not isinstance(appointment_time, str) or appointment_time not in SLOT_TIMES:
            return self.send_json(400, {"error": "Choose a valid time slot."})

        try:
            with database_connection() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO appointments (
                        service_id, customer_name, email, phone,
                        appointment_date, appointment_time, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        service_id,
                        name.strip(),
                        email.strip().lower(),
                        phone.strip(),
                        requested_date.isoformat(),
                        appointment_time,
                        notes.strip(),
                    ),
                )
                booking_id = cursor.lastrowid
                service_name = dict(SERVICES)[service_id]
        except sqlite3.IntegrityError:
            return self.send_json(
                409, {"error": "That time was just booked. Please choose another."}
            )

        return self.send_json(
            201,
            {
                "booking": {
                    "id": booking_id,
                    "service": service_name,
                    "date": requested_date.isoformat(),
                    "time": appointment_time,
                }
            },
        )

    def log_message(self, format_string, *args):
        print(f"{self.address_string()} - {format_string % args}")


if __name__ == "__main__":
    initialize_database()
    server = ThreadingHTTPServer((HOST, PORT), BookingHandler)
    print(f"Appointment booking is running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server.server_close()
