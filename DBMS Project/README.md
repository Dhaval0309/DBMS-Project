# Event Management System

A simple full-stack DBMS mini project using Python Flask, Supabase Postgres, HTML, and CSS.

## Features

- Login and signup
- Admin dashboard with full data access
- User dashboard with limited participant access
- Create and view events
- Register participants for events
- Add event schedule activities
- Mark attendance as Present or Absent
- Submit feedback with rating and comments
- View average rating report per event

## Project Structure

```text
Event Management System/
|-- app.py
|-- db_config.py
|-- requirements.txt
|-- schema.sql
|-- .env.example
|-- static/
|   `-- css/
|       `-- style.css
`-- templates/
    |-- add_event.html
    |-- add_schedule.html
    |-- attendance.html
    |-- base.html
    |-- db_error.html
    |-- event_detail.html
    |-- feedback.html
    |-- login.html
    |-- signup.html
    `-- reports.html
```

## Supabase Setup

1. Create a Supabase project.
2. In the Supabase dashboard, open `Connect` and copy the Postgres connection string.
3. For local Windows development, use the Supabase session pooler connection string.
4. Create a local `.env` file in this folder and add:

```env
SUPABASE_DB_URL=postgresql://postgres.[YOUR-PROJECT-REF]:[YOUR-PASSWORD]@aws-0-[YOUR-REGION].pooler.supabase.com:5432/postgres
```

You can also use `DATABASE_URL` instead of `SUPABASE_DB_URL`.

## How to Run in VS Code

1. Open this folder in VS Code.
2. Create a virtual environment:

```bash
python -m venv venv
```

3. Activate the virtual environment:

```bash
venv\Scripts\activate
```

4. Install dependencies:

```bash
pip install -r requirements.txt
```

5. Create the tables and demo data in Supabase:

```bash
python setup_database.py
```

6. Run the Flask application:

```bash
python app.py
```

7. Open:

```text
http://127.0.0.1:5000
```

## Quick Terminal Commands

For first-time database setup:

```bash
first_time_setup.bat
```

To start the project:

```bash
start_project.bat
```

## Viva Explanation Points

- `users` stores login details and role values: `admin` or `user`.
- `events` stores event details.
- `participants` stores participant details.
- `registrations` connects participants with events and stores attendance.
- `schedule` stores multiple activities for each event.
- `feedback` stores ratings and comments for events.
- Foreign keys maintain relationships between tables.
- Flask routes handle create, read, update, and report operations.
- Supabase provides the hosted Postgres database for the project.

## Demo Logins

```text
Admin Email: admin@example.com
Admin Password: admin123

User Email: user@example.com
User Password: user123
```

Admin can add events, add schedules, mark attendance, view participants,
view feedback, and open reports. Users can view events, register themselves,
submit feedback, and see their own registrations.
