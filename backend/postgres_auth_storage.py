"""Private server-side PostgreSQL adapter for the existing team-auth API."""
import psycopg
from psycopg.rows import dict_row

_TABLES = {"users": "public.marketing_team_users", "sessions": "public.marketing_team_sessions"}

class Cursor:
    def __init__(self, cursor, inserted_id=None):
        self.cursor = cursor
        self.lastrowid = inserted_id
    def fetchone(self):
        return self.cursor.fetchone()
    def fetchall(self):
        return self.cursor.fetchall()
    @property
    def rowcount(self):
        return self.cursor.rowcount

class Connection:
    def __init__(self, url):
        self.db = psycopg.connect(url, sslmode="require", connect_timeout=10, row_factory=dict_row)
    def __enter__(self):
        return self
    def __exit__(self, typ, value, tb):
        try:
            if typ is None:
                self.db.commit()
            else:
                self.db.rollback()
        finally:
            self.db.close()
    def execute(self, query, params=()):
        if query == "BEGIN IMMEDIATE":
            # Serialize the one-time setup and prevent concurrent first admins.
            cur = self.db.execute("SELECT pg_advisory_xact_lock(%s)", (847291,))
            return Cursor(cur)
        for old, new in _TABLES.items():
            import re
            query = re.sub(r"\b" + old + r"\b", new, query)
        query = query.replace("email=?", "lower(email)=lower(?)")
        query = query.replace(" COLLATE NOCASE", "")
        query = query.replace("?", "%s")
        query = query.replace("active=1", "active=true").replace("revoked=0", "revoked=false").replace("revoked=1", "revoked=true")
        query = query.replace(",1,?)", ",true,?)").replace(",0)", ",false)")
        if "SET active=" in query:
            params = (bool(params[0]), *params[1:])
        insert_user = query.lstrip().startswith("INSERT INTO public.marketing_team_users")
        if insert_user:
            query += " RETURNING id"
        cur = self.db.execute(query, params)
        inserted_id = cur.fetchone()["id"] if insert_user else None
        return Cursor(cur, inserted_id)
