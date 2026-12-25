import sqlite3, threading

class StateDB:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        with self._connect() as c:
            c.execute("CREATE TABLE IF NOT EXISTS notifications "
                      "(event_key TEXT PRIMARY KEY, version TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS scans "
                      "(id INTEGER PRIMARY KEY AUTOINCREMENT, scanned_at TEXT, eligible INTEGER, qualified INTEGER)")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=20)

    def should_notify(self, key, version):
        with self.lock, self._connect() as c:
            row = c.execute("SELECT version FROM notifications WHERE event_key=?", (key,)).fetchone()
            return row is None or row[0] != version

    def mark_notified(self, key, version):
        with self.lock, self._connect() as c:
            c.execute("INSERT INTO notifications(event_key,version) VALUES(?,?) "
                      "ON CONFLICT(event_key) DO UPDATE SET version=excluded.version", (key, version))

    def save_scan(self, when, eligible, qualified):
        with self.lock, self._connect() as c:
            c.execute("INSERT INTO scans(scanned_at,eligible,qualified) VALUES(?,?,?)",
                      (when, eligible, qualified))
