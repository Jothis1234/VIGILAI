"""
SleepAI - Database Access Layer
Supports MySQL (via PyMySQL for XAMPP / phpMyAdmin) with automatic schema initialization
and seamless SQLite resilient fallback if MySQL server is not yet started.
"""
import os
import sqlite3
import datetime
from pathlib import Path
import pymysql
import pymysql.cursors
from config import Config

class DatabaseManager:
    def __init__(self):
        self.config = Config
        self.engine_type = "mysql"  # 'mysql' or 'sqlite'
        self.schema_file = Config.BASE_DIR / "database" / "schema.sql"
        self._verified_sqlite_paths = set()
        self._init_active_engine()

    def _init_active_engine(self):
        """Attempts connection to MySQL; if unavailable, activates SQLite resilient engine."""
        try:
            # Check if MySQL is reachable (fast 1s timeout so offline PCs boot quickly)
            conn = pymysql.connect(
                host=self.config.DB_HOST,
                port=self.config.DB_PORT,
                user=self.config.DB_USER,
                password=self.config.DB_PASSWORD,
                connect_timeout=1
            )
            with conn.cursor() as cursor:
                # Ensure database exists
                cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{self.config.DB_NAME}` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
            conn.close()

            # Now connect to specific database and ensure tables exist
            self.engine_type = "mysql"
            self._ensure_mysql_schema()
            print(f"[DatabaseManager] Successfully connected to MySQL at {self.config.DB_HOST}:{self.config.DB_PORT}/{self.config.DB_NAME}")
        except Exception as e:
            print(f"[DatabaseManager] MySQL connection failed ({e}). Activating SQLite local fallback engine.")
            self.engine_type = "sqlite"
            self._ensure_sqlite_schema()

    def get_connection(self):
        """Returns a database connection based on active engine."""
        if self.engine_type == "mysql":
            try:
                return pymysql.connect(
                    host=self.config.DB_HOST,
                    port=self.config.DB_PORT,
                    user=self.config.DB_USER,
                    password=self.config.DB_PASSWORD,
                    database=self.config.DB_NAME,
                    cursorclass=pymysql.cursors.DictCursor,
                    autocommit=True,
                    connect_timeout=3
                )
            except Exception:
                # If MySQL dropped, fallback to sqlite
                self.engine_type = "sqlite"
                return self._get_sqlite_conn()
        else:
            # Check if MySQL has come online in the background
            try:
                conn = pymysql.connect(
                    host=self.config.DB_HOST,
                    port=self.config.DB_PORT,
                    user=self.config.DB_USER,
                    password=self.config.DB_PASSWORD,
                    database=self.config.DB_NAME,
                    cursorclass=pymysql.cursors.DictCursor,
                    autocommit=True,
                    connect_timeout=2
                )
                self.engine_type = "mysql"
                print("[DatabaseManager] MySQL detected online. Switched active engine to MySQL.")
                return conn
            except Exception:
                return self._get_sqlite_conn()

    def _get_sqlite_conn(self):
        db_path = self.config.SQLITE_PATH
        try:
            from utils.setup_helper import get_saved_storage_path
            saved_dir = get_saved_storage_path()
            if saved_dir:
                custom_db_dir = Path(saved_dir) / "database"
                custom_db_dir.mkdir(parents=True, exist_ok=True)
                db_path = custom_db_dir / "sleep_detector.sqlite"
        except Exception:
            pass
        db_path.parent.mkdir(parents=True, exist_ok=True)
        needs_init = (str(db_path) not in self._verified_sqlite_paths) or (not db_path.exists()) or (db_path.stat().st_size == 0)
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        if needs_init:
            self._ensure_sqlite_schema_on_conn(conn)
            self._verified_sqlite_paths.add(str(db_path))
        return conn

    def reinit_storage(self):
        """Re-initializes schema on the active engine/storage path (e.g. after setup wizard completes)."""
        self._verified_sqlite_paths.clear()
        self._init_active_engine()

    def _ensure_mysql_schema(self):
        """Ensures all tables in schema.sql exist in MySQL."""
        try:
            conn = pymysql.connect(
                host=self.config.DB_HOST,
                port=self.config.DB_PORT,
                user=self.config.DB_USER,
                password=self.config.DB_PASSWORD,
                database=self.config.DB_NAME,
                autocommit=True
            )
            with conn.cursor() as cursor:
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS `users` (
                        `id` INT AUTO_INCREMENT PRIMARY KEY,
                        `username` VARCHAR(50) NOT NULL UNIQUE,
                        `email` VARCHAR(100) NOT NULL UNIQUE,
                        `full_name` VARCHAR(100) DEFAULT 'Student Researcher',
                        `password_hash` VARCHAR(255) NOT NULL,
                        `role` VARCHAR(20) DEFAULT 'user',
                        `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                """)
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS `monitoring_sessions` (
                        `id` INT AUTO_INCREMENT PRIMARY KEY,
                        `user_id` INT NULL,
                        `session_name` VARCHAR(120) NOT NULL DEFAULT 'Live Monitoring Session',
                        `start_time` DATETIME NOT NULL,
                        `end_time` DATETIME NULL,
                        `duration_seconds` INT DEFAULT 0,
                        `drowsiness_events_count` INT DEFAULT 0,
                        `eye_closure_events_count` INT DEFAULT 0,
                        `yawn_events_count` INT DEFAULT 0,
                        `avg_drowsiness_level` DECIMAL(5,2) DEFAULT 0.00,
                        `status` VARCHAR(20) DEFAULT 'completed',
                        `notes` TEXT NULL,
                        `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        CONSTRAINT `fk_session_user` FOREIGN KEY (`user_id`) 
                            REFERENCES `users` (`id`) ON DELETE SET NULL ON UPDATE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                """)
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS `detection_events` (
                        `id` INT AUTO_INCREMENT PRIMARY KEY,
                        `session_id` INT NOT NULL,
                        `event_type` VARCHAR(50) NOT NULL,
                        `severity` VARCHAR(20) DEFAULT 'MEDIUM',
                        `ear_value` DECIMAL(5,3) NULL,
                        `mar_value` DECIMAL(5,3) NULL,
                        `head_pitch` DECIMAL(6,2) NULL,
                        `head_roll` DECIMAL(6,2) NULL,
                        `drowsiness_score` DECIMAL(5,2) NULL,
                        `timestamp` DATETIME NOT NULL,
                        `details` VARCHAR(255) NULL,
                        CONSTRAINT `fk_event_session` FOREIGN KEY (`session_id`) 
                            REFERENCES `monitoring_sessions` (`id`) ON DELETE CASCADE ON UPDATE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                """)
            conn.close()
        except Exception as e:
            print(f"[DatabaseManager] MySQL schema verification error: {e}")

    def _ensure_sqlite_schema(self):
        """Creates equivalent SQLite schema if MySQL is offline."""
        conn = self._get_sqlite_conn()
        self._ensure_sqlite_schema_on_conn(conn)
        conn.close()

    def _ensure_sqlite_schema_on_conn(self, conn):
        """Executes idempotent CREATE TABLE IF NOT EXISTS statements on a SQLite connection."""
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                full_name TEXT DEFAULT 'Student Researcher',
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'user',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS monitoring_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NULL,
                session_name TEXT NOT NULL DEFAULT 'Live Monitoring Session',
                start_time TIMESTAMP NOT NULL,
                end_time TIMESTAMP NULL,
                duration_seconds INTEGER DEFAULT 0,
                drowsiness_events_count INTEGER DEFAULT 0,
                eye_closure_events_count INTEGER DEFAULT 0,
                yawn_events_count INTEGER DEFAULT 0,
                avg_drowsiness_level REAL DEFAULT 0.00,
                status TEXT DEFAULT 'completed',
                notes TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS detection_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                severity TEXT DEFAULT 'MEDIUM',
                ear_value REAL NULL,
                mar_value REAL NULL,
                head_pitch REAL NULL,
                head_roll REAL NULL,
                drowsiness_score REAL NULL,
                timestamp TIMESTAMP NOT NULL,
                details TEXT NULL,
                FOREIGN KEY (session_id) REFERENCES monitoring_sessions (id) ON DELETE CASCADE
            );
        """)
        conn.commit()

    def check_status(self):
        """Returns database connectivity and operational telemetry."""
        is_mysql = False
        message = ""
        try:
            conn = pymysql.connect(
                host=self.config.DB_HOST,
                port=self.config.DB_PORT,
                user=self.config.DB_USER,
                password=self.config.DB_PASSWORD,
                database=self.config.DB_NAME,
                connect_timeout=2
            )
            conn.close()
            is_mysql = True
            message = f"Connected to MySQL on {self.config.DB_HOST}:{self.config.DB_PORT}"
            self.engine_type = "mysql"
        except Exception as e:
            is_mysql = False
            message = f"MySQL unavailable ({str(e)}). Active engine: SQLite fallback"
            self.engine_type = "sqlite"

        return {
            "is_mysql": is_mysql,
            "engine": self.engine_type,
            "database_name": self.config.DB_NAME,
            "host": f"{self.config.DB_HOST}:{self.config.DB_PORT}",
            "status_message": message
        }

    # -----------------------------------------------------------------
    # CRUD Operations for Monitoring Sessions
    # -----------------------------------------------------------------
    def create_session(self, session_name=None, user_id=None):
        """Initializes a new monitoring session and returns its ID."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if not session_name:
            session_name = f"Session - {datetime.datetime.now().strftime('%b %d, %I:%M %p')}"

        conn = self.get_connection()
        session_id = None
        try:
            if self.engine_type == "mysql":
                with conn.cursor() as cursor:
                    query = """
                        INSERT INTO monitoring_sessions (user_id, session_name, start_time, status)
                        VALUES (%s, %s, %s, %s)
                    """
                    cursor.execute(query, (user_id, session_name, now, 'active'))
                    session_id = cursor.lastrowid
                conn.close()
            else:
                cursor = conn.cursor()
                query = """
                    INSERT INTO monitoring_sessions (user_id, session_name, start_time, status)
                    VALUES (?, ?, ?, ?)
                """
                cursor.execute(query, (user_id, session_name, now, 'active'))
                session_id = cursor.lastrowid
                conn.commit()
                conn.close()
        except Exception as e:
            print(f"[DatabaseManager] Error creating session: {e}")
        return session_id

    def update_session(self, session_id, duration_seconds, drowsiness_events, eye_closures, yawns, avg_drowsiness, status="completed", notes=None):
        """Finalizes session statistics upon stopping webcam monitoring."""
        end_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_connection()
        try:
            if self.engine_type == "mysql":
                with conn.cursor() as cursor:
                    query = """
                        UPDATE monitoring_sessions
                        SET end_time = %s,
                            duration_seconds = %s,
                            drowsiness_events_count = %s,
                            eye_closure_events_count = %s,
                            yawn_events_count = %s,
                            avg_drowsiness_level = %s,
                            status = %s,
                            notes = %s
                        WHERE id = %s
                    """
                    cursor.execute(query, (end_time, duration_seconds, drowsiness_events, eye_closures, yawns, avg_drowsiness, status, notes, session_id))
                conn.close()
            else:
                cursor = conn.cursor()
                query = """
                    UPDATE monitoring_sessions
                    SET end_time = ?,
                        duration_seconds = ?,
                        drowsiness_events_count = ?,
                        eye_closure_events_count = ?,
                        yawn_events_count = ?,
                        avg_drowsiness_level = ?,
                        status = ?,
                        notes = ?
                    WHERE id = ?
                """
                cursor.execute(query, (end_time, duration_seconds, drowsiness_events, eye_closures, yawns, avg_drowsiness, status, notes, session_id))
                conn.commit()
                conn.close()
            return True
        except Exception as e:
            print(f"[DatabaseManager] Error updating session {session_id}: {e}")
            return False

    def log_detection_event(self, session_id, event_type, severity="MEDIUM", ear_val=None, mar_val=None, pitch=None, roll=None, drowsiness_score=None, details=""):
        """Logs an alert or behavioral threshold breach event."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_connection()
        try:
            if self.engine_type == "mysql":
                with conn.cursor() as cursor:
                    query = """
                        INSERT INTO detection_events 
                        (session_id, event_type, severity, ear_value, mar_value, head_pitch, head_roll, drowsiness_score, timestamp, details)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """
                    cursor.execute(query, (session_id, event_type, severity, ear_val, mar_val, pitch, roll, drowsiness_score, now, details))
                conn.close()
            else:
                cursor = conn.cursor()
                query = """
                    INSERT INTO detection_events 
                    (session_id, event_type, severity, ear_value, mar_value, head_pitch, head_roll, drowsiness_score, timestamp, details)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                cursor.execute(query, (session_id, event_type, severity, ear_val, mar_val, pitch, roll, drowsiness_score, now, details))
                conn.commit()
                conn.close()
            return True
        except Exception as e:
            print(f"[DatabaseManager] Error logging detection event: {e}")
            return False

    def get_all_sessions(self, limit=50):
        """Retrieves list of all monitoring sessions sorted by newest first."""
        conn = self.get_connection()
        sessions = []
        try:
            if self.engine_type == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM monitoring_sessions ORDER BY id DESC LIMIT %s", (limit,))
                    sessions = cursor.fetchall()
                conn.close()
            else:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM monitoring_sessions ORDER BY id DESC LIMIT ?", (limit,))
                rows = cursor.fetchall()
                sessions = [dict(row) for row in rows]
                conn.close()
        except Exception as e:
            print(f"[DatabaseManager] Error fetching sessions: {e}")
        return sessions

    def get_session_by_id(self, session_id):
        """Retrieves full details of a specific session."""
        conn = self.get_connection()
        session = None
        try:
            if self.engine_type == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM monitoring_sessions WHERE id = %s", (session_id,))
                    session = cursor.fetchone()
                conn.close()
            else:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM monitoring_sessions WHERE id = ?", (session_id,))
                row = cursor.fetchone()
                session = dict(row) if row else None
                conn.close()
        except Exception as e:
            print(f"[DatabaseManager] Error fetching session {session_id}: {e}")
        return session

    def get_session_events(self, session_id):
        """Retrieves all detection events recorded in a session."""
        conn = self.get_connection()
        events = []
        try:
            if self.engine_type == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM detection_events WHERE session_id = %s ORDER BY id ASC", (session_id,))
                    events = cursor.fetchall()
                conn.close()
            else:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM detection_events WHERE session_id = ? ORDER BY id ASC", (session_id,))
                rows = cursor.fetchall()
                events = [dict(row) for row in rows]
                conn.close()
        except Exception as e:
            print(f"[DatabaseManager] Error fetching events for session {session_id}: {e}")
        return events

    def delete_session(self, session_id):
        """Deletes a session and cascades event deletion."""
        conn = self.get_connection()
        try:
            if self.engine_type == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("DELETE FROM monitoring_sessions WHERE id = %s", (session_id,))
                conn.close()
            else:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM detection_events WHERE session_id = ?", (session_id,))
                cursor.execute("DELETE FROM monitoring_sessions WHERE id = ?", (session_id,))
                conn.commit()
                conn.close()
            return True
        except Exception as e:
            print(f"[DatabaseManager] Error deleting session {session_id}: {e}")
            return False

    def get_analytics_summary(self):
        """Aggregates system-wide analytics for Chart.js dashboards."""
        conn = self.get_connection()
        summary = {
            "total_sessions": 0,
            "total_duration_seconds": 0,
            "total_drowsiness_events": 0,
            "total_eye_closure_events": 0,
            "total_yawn_events": 0,
            "avg_drowsiness_level": 0.0,
            "recent_sessions": [],
            "event_type_distribution": {"Eye Closure": 0, "Yawn Detected": 0, "Head Droop": 0, "High Risk Score": 0}
        }
        try:
            sessions = self.get_all_sessions(limit=10)
            summary["recent_sessions"] = sessions

            if self.engine_type == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("""
                        SELECT 
                            COUNT(*) as total_sessions,
                            COALESCE(SUM(duration_seconds), 0) as total_duration,
                            COALESCE(SUM(drowsiness_events_count), 0) as total_drowsy,
                            COALESCE(SUM(eye_closure_events_count), 0) as total_eye,
                            COALESCE(SUM(yawn_events_count), 0) as total_yawns,
                            COALESCE(AVG(avg_drowsiness_level), 0.0) as avg_level
                        FROM monitoring_sessions
                    """)
                    row = cursor.fetchone()
                    if row:
                        summary["total_sessions"] = row["total_sessions"]
                        summary["total_duration_seconds"] = int(row["total_duration"])
                        summary["total_drowsiness_events"] = int(row["total_drowsy"])
                        summary["total_eye_closure_events"] = int(row["total_eye"])
                        summary["total_yawn_events"] = int(row["total_yawns"])
                        summary["avg_drowsiness_level"] = round(float(row["avg_level"]), 2)

                    cursor.execute("SELECT event_type, COUNT(*) as count FROM detection_events GROUP BY event_type")
                    dist_rows = cursor.fetchall()
                    for d in dist_rows:
                        etype = d["event_type"]
                        if etype == "prolonged_eye_closure":
                            summary["event_type_distribution"]["Eye Closure"] = d["count"]
                        elif etype == "yawn_detected":
                            summary["event_type_distribution"]["Yawn Detected"] = d["count"]
                        elif etype == "head_drop":
                            summary["event_type_distribution"]["Head Droop"] = d["count"]
                        else:
                            summary["event_type_distribution"]["High Risk Score"] = d["count"]
                conn.close()
            else:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT 
                        COUNT(*) as total_sessions,
                        COALESCE(SUM(duration_seconds), 0) as total_duration,
                        COALESCE(SUM(drowsiness_events_count), 0) as total_drowsy,
                        COALESCE(SUM(eye_closure_events_count), 0) as total_eye,
                        COALESCE(SUM(yawn_events_count), 0) as total_yawns,
                        COALESCE(AVG(avg_drowsiness_level), 0.0) as avg_level
                    FROM monitoring_sessions
                """)
                row = cursor.fetchone()
                if row:
                    summary["total_sessions"] = row["total_sessions"]
                    summary["total_duration_seconds"] = int(row["total_duration"])
                    summary["total_drowsiness_events"] = int(row["total_drowsy"])
                    summary["total_eye_closure_events"] = int(row["total_eye"])
                    summary["total_yawn_events"] = int(row["total_yawns"])
                    summary["avg_drowsiness_level"] = round(float(row["avg_level"]), 2)

                cursor.execute("SELECT event_type, COUNT(*) as count FROM detection_events GROUP BY event_type")
                dist_rows = cursor.fetchall()
                for d in dist_rows:
                    etype = d["event_type"]
                    if etype == "prolonged_eye_closure":
                        summary["event_type_distribution"]["Eye Closure"] = d["count"]
                    elif etype == "yawn_detected":
                        summary["event_type_distribution"]["Yawn Detected"] = d["count"]
                    elif etype == "head_drop":
                        summary["event_type_distribution"]["Head Droop"] = d["count"]
                    else:
                        summary["event_type_distribution"]["High Risk Score"] = d["count"]
                conn.close()
        except Exception as e:
            print(f"[DatabaseManager] Error calculating analytics: {e}")
        return summary

# Global database manager instance
db_manager = DatabaseManager()
