from abc import ABC, abstractmethod
from pathlib import Path
from typing import List


class KnowledgeRepository(ABC):
    @abstractmethod
    def list_paths(self) -> List[str]:
        raise NotImplementedError

    @abstractmethod
    def read_text(self, relative_path: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def write_text(self, relative_path: str, content: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def delete(self, relative_path: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def last_updated(self, relative_path: str) -> str:
        raise NotImplementedError


class FileKnowledgeRepository(KnowledgeRepository):
    def __init__(self, app_root: Path):
        self.app_root = app_root
        self.knowledge_root = app_root / "knowledge"

    def list_paths(self) -> List[str]:
        return sorted(path.relative_to(self.app_root).as_posix() for path in self.knowledge_root.rglob("*.md"))

    def read_text(self, relative_path: str) -> str:
        return (self.app_root / relative_path).read_text(encoding="utf-8")

    def write_text(self, relative_path: str, content: str) -> str:
        target = self.app_root / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return relative_path

    def delete(self, relative_path: str) -> None:
        target = self.app_root / relative_path
        if target.exists():
            target.unlink()

    def last_updated(self, relative_path: str) -> str:
        return (self.app_root / relative_path).stat().st_mtime_ns.__str__()

class SQLiteOverlayKnowledgeRepository(KnowledgeRepository):
    """Version-independent editable overlay; bundled knowledge remains read-only."""
    def __init__(self, app_root: Path, db_path: Path):
        import sqlite3
        self.seed = FileKnowledgeRepository(app_root)
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(db_path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS knowledge_overlay (path TEXT PRIMARY KEY, content TEXT, updated_ns INTEGER NOT NULL, deleted INTEGER NOT NULL DEFAULT 0)")

    def _connect(self):
        import sqlite3
        return sqlite3.connect(self.db_path, timeout=10)

    @staticmethod
    def _validate(path):
        p = Path(path)
        if p.is_absolute() or ".." in p.parts or not path.startswith("knowledge/") or p.suffix != ".md":
            raise ValueError("Invalid knowledge path")

    def insert_if_missing(self, path, content):
        import time
        self._validate(path)
        with self._connect() as db:
            cur = db.execute("INSERT INTO knowledge_overlay(path,content,updated_ns,deleted) VALUES(?,?,?,0) ON CONFLICT(path) DO NOTHING", (path,content,time.time_ns()))
            return cur.rowcount == 1

    def move_text(self, source, target, content):
        """Atomically publish a renamed item and hide its old path."""
        import time
        self._validate(source)
        self._validate(target)
        if source == target:
            return self.write_text(target, content)
        now = time.time_ns()
        with self._connect() as db:
            db.execute("INSERT INTO knowledge_overlay(path,content,updated_ns,deleted) VALUES(?,?,?,0) ON CONFLICT(path) DO UPDATE SET content=excluded.content, updated_ns=excluded.updated_ns, deleted=0", (target, content, now))
            db.execute("INSERT INTO knowledge_overlay(path,content,updated_ns,deleted) VALUES(?,NULL,?,1) ON CONFLICT(path) DO UPDATE SET content=NULL, updated_ns=excluded.updated_ns, deleted=1", (source, now))
        return target

    def list_paths(self):
        paths = set(self.seed.list_paths())
        with self._connect() as db:
            for path, deleted in db.execute("SELECT path, deleted FROM knowledge_overlay"):
                if deleted: paths.discard(path)
                else: paths.add(path)
        return sorted(paths)

    def read_text(self, relative_path):
        self._validate(relative_path)
        with self._connect() as db:
            row = db.execute("SELECT content, deleted FROM knowledge_overlay WHERE path=?", (relative_path,)).fetchone()
        if row:
            if row[1]: raise FileNotFoundError(relative_path)
            return row[0]
        return self.seed.read_text(relative_path)

    def write_text(self, relative_path, content):
        import time
        self._validate(relative_path)
        with self._connect() as db:
            db.execute("INSERT INTO knowledge_overlay(path,content,updated_ns,deleted) VALUES(?,?,?,0) ON CONFLICT(path) DO UPDATE SET content=excluded.content, updated_ns=excluded.updated_ns, deleted=0", (relative_path, content, time.time_ns()))
        return relative_path

    def delete(self, relative_path):
        import time
        self._validate(relative_path)
        with self._connect() as db:
            db.execute("INSERT INTO knowledge_overlay(path,content,updated_ns,deleted) VALUES(?,NULL,?,1) ON CONFLICT(path) DO UPDATE SET content=NULL, updated_ns=excluded.updated_ns, deleted=1", (relative_path, time.time_ns()))

    def last_updated(self, relative_path):
        self._validate(relative_path)
        with self._connect() as db:
            row = db.execute("SELECT updated_ns, deleted FROM knowledge_overlay WHERE path=?", (relative_path,)).fetchone()
        if row:
            if row[1]: raise FileNotFoundError(relative_path)
            return str(row[0])
        return self.seed.last_updated(relative_path)


class PostgresOverlayKnowledgeRepository(SQLiteOverlayKnowledgeRepository):
    """Supabase PostgreSQL overlay; one short-lived pooled connection per operation."""
    def __init__(self, app_root: Path, database_url: str):
        if not database_url.startswith(("postgresql://", "postgres://")):
            raise ValueError("SUPABASE_DATABASE_URL must be a PostgreSQL connection URI")
        self.seed = FileKnowledgeRepository(app_root)
        self.database_url = database_url
        # Fail fast rather than silently falling back to ephemeral local storage.
        import psycopg
        self._driver = psycopg

    def _connect(self):
        return self._driver.connect(self.database_url, sslmode="require", connect_timeout=10)

    def insert_if_missing(self, path, content):
        import time
        self._validate(path)
        with self._connect() as db:
            cur = db.execute("INSERT INTO public.marketing_knowledge_overlay(path,content,updated_ns,deleted) VALUES(%s,%s,%s,false) ON CONFLICT(path) DO NOTHING", (path,content,time.time_ns()))
            return cur.rowcount == 1

    def move_text(self, source, target, content):
        """Commit both overlay changes in a single PostgreSQL transaction."""
        import time
        self._validate(source)
        self._validate(target)
        if source == target:
            return self.write_text(target, content)
        now = time.time_ns()
        with self._connect() as db:
            db.execute("INSERT INTO public.marketing_knowledge_overlay(path,content,updated_ns,deleted) VALUES(%s,%s,%s,false) ON CONFLICT(path) DO UPDATE SET content=excluded.content, updated_ns=excluded.updated_ns, deleted=false", (target, content, now))
            db.execute("INSERT INTO public.marketing_knowledge_overlay(path,content,updated_ns,deleted) VALUES(%s,NULL,%s,true) ON CONFLICT(path) DO UPDATE SET content=NULL, updated_ns=excluded.updated_ns, deleted=true", (source, now))
        return target

    def list_paths(self):
        paths = set(self.seed.list_paths())
        with self._connect() as db:
            for path, deleted in db.execute("SELECT path, deleted FROM public.marketing_knowledge_overlay"):
                if deleted:
                    paths.discard(path)
                else:
                    paths.add(path)
        return sorted(paths)

    def read_text(self, relative_path):
        self._validate(relative_path)
        with self._connect() as db:
            row = db.execute("SELECT content, deleted FROM public.marketing_knowledge_overlay WHERE path=%s", (relative_path,)).fetchone()
        if row:
            if row[1]:
                raise FileNotFoundError(relative_path)
            return row[0]
        return self.seed.read_text(relative_path)

    def write_text(self, relative_path, content):
        import time
        self._validate(relative_path)
        with self._connect() as db:
            db.execute("INSERT INTO public.marketing_knowledge_overlay(path,content,updated_ns,deleted) VALUES(%s,%s,%s,false) ON CONFLICT(path) DO UPDATE SET content=excluded.content, updated_ns=excluded.updated_ns, deleted=false", (relative_path, content, time.time_ns()))
        return relative_path

    def delete(self, relative_path):
        import time
        self._validate(relative_path)
        with self._connect() as db:
            db.execute("INSERT INTO public.marketing_knowledge_overlay(path,content,updated_ns,deleted) VALUES(%s,NULL,%s,true) ON CONFLICT(path) DO UPDATE SET content=NULL, updated_ns=excluded.updated_ns, deleted=true", (relative_path, time.time_ns()))

    def last_updated(self, relative_path):
        self._validate(relative_path)
        with self._connect() as db:
            row = db.execute("SELECT updated_ns, deleted FROM public.marketing_knowledge_overlay WHERE path=%s", (relative_path,)).fetchone()
        if row:
            if row[1]:
                raise FileNotFoundError(relative_path)
            return str(row[0])
        return self.seed.last_updated(relative_path)
