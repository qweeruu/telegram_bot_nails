import aiosqlite
import os
import datetime
import shutil

DB_PATH = os.path.join(os.path.dirname(__file__), "database.db")


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER,
                username TEXT,
                name TEXT,
                phone TEXT
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS slots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                service TEXT,
                date TEXT,
                time TEXT,
                busy INTEGER DEFAULT 0
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                slot_id INTEGER,
                service TEXT,
                date TEXT,
                time TEXT,
                wishes TEXT,
                photo_file_id TEXT,
                status TEXT DEFAULT 'active'
            )
        """)

        await db.commit()


async def add_or_get_user(tg_id, username, name, phone):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT id FROM users WHERE telegram_id = ?", (tg_id,))
        row = await cur.fetchone()

        if row:
            return row[0]

        cur = await db.execute(
            "INSERT INTO users (telegram_id, username, name, phone) VALUES (?, ?, ?, ?)",
            (tg_id, username, name, phone)
        )
        await db.commit()
        return cur.lastrowid


async def get_user_by_id(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        return await cur.fetchone()


async def add_slot(service, date, time):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO slots (service, date, time) VALUES (?, ?, ?)",
            (service, date, time)
        )
        await db.commit()


async def delete_slot(slot_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM slots WHERE id = ?", (slot_id,))
        await db.commit()


async def get_all_slots():
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT * FROM slots ORDER BY id DESC")
        return await cur.fetchall()


async def get_slots_by_date(date):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT * FROM slots WHERE date = ? ORDER BY time",
            (date,)
        )
        return await cur.fetchall()


async def get_free_dates(service):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT DISTINCT date FROM slots WHERE service = ? AND busy = 0",
            (service,)
        )
        rows = await cur.fetchall()
        return [r[0] for r in rows]


async def get_free_slots(service, date):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT id, time FROM slots WHERE service = ? AND date = ? AND busy = 0",
            (service, date)
        )
        return await cur.fetchall()


async def mark_slot_busy(slot_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE slots SET busy = 1 WHERE id = ?", (slot_id,))
        await db.commit()


async def mark_slot_free(slot_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE slots SET busy = 0 WHERE id = ?", (slot_id,))
        await db.commit()


async def get_slot_by_id(slot_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT * FROM slots WHERE id = ?", (slot_id,))
        return await cur.fetchone()


# ---------------- APPOINTMENTS ----------------

async def create_appointment(user_id, slot_id, service, date, time, wishes, photo):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("""
            INSERT INTO appointments (user_id, slot_id, service, date, time, wishes, photo_file_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, slot_id, service, date, time, wishes, photo))
        await db.commit()
        return cur.lastrowid


async def get_user_appointment(tg_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("""
            SELECT a.id, a.service, a.date, a.time, a.wishes, a.photo_file_id
            FROM appointments a
            JOIN users u ON a.user_id = u.id
            WHERE u.telegram_id = ? AND a.status = 'active'
            ORDER BY a.id DESC LIMIT 1
        """, (tg_id,))
        return await cur.fetchone()


async def get_appointment_by_id(app_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT * FROM appointments WHERE id = ?",
            (app_id,)
        )
        return await cur.fetchone()


async def get_appointment_by_slot(slot_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT * FROM appointments WHERE slot_id = ? AND status = 'active' LIMIT 1",
            (slot_id,)
        )
        return await cur.fetchone()


async def cancel_appointment(app_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (app_id,))
        await db.commit()


async def get_all_appointments():
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("""
            SELECT a.id, u.username, u.name, u.phone,
                   a.service, a.date, a.time, a.wishes, a.photo_file_id
            FROM appointments a
            JOIN users u ON a.user_id = u.id
            WHERE a.status = 'active'
            ORDER BY a.id DESC
        """)
        return await cur.fetchall()


def backup_database():
    backup_dir = os.path.join(os.path.dirname(__file__), "backup")
    if not os.path.exists(backup_dir):
        os.makedirs(backup_dir)
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    backup_path = os.path.join(backup_dir, f"database_{timestamp}.db")
    shutil.copy(DB_PATH, backup_path)
