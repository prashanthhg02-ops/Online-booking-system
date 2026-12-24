# Daymark appointment booking

A lightweight appointment booking site backed by SQLite. Customers can choose a service, date, and available time, then submit their contact details. Booked times are stored persistently and cannot be reserved twice.

## Requirements

- Python 3.9 or newer

## Run locally

From this directory, run:

```powershell
python app.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The server creates `bookings.db` in this directory on first launch. Stop it with `Ctrl+C`.

The schedule offers 30-minute slots from 9:00 AM through 4:30 PM, for dates today through 90 days ahead, using the server's local date. The sample service names can be edited in `SERVICES` in `app.py`.

## API

- `GET /api/services` — list bookable services.
- `GET /api/availability?date=YYYY-MM-DD` — list unbooked times for a date.
- `POST /api/bookings` — create a booking using JSON fields `service_id`, `name`, `email`, `date`, and `time`, with optional `phone` and `notes`.

SQLite enforces one appointment per time slot, including when two requests arrive at once. This starter is intended for local/demo use; deploy behind HTTPS and add authentication and operational controls before using it with real customer data.
