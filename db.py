"""
Lapisan database (SQLite) untuk CampusOpp-IR.

Crawler menulis ke sini; inverted index dan dashboard membaca dari sini.
File database default: data/campusopp.db (jangan di-commit; tambahkan ke .gitignore).
"""
import sqlite3
from datetime import date, datetime
from pathlib import Path

DEFAULT_DB = "data/campusopp.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_key         TEXT NOT NULL UNIQUE,   -- <sumber>-<hash url>, stabil antar-crawl
    url             TEXT NOT NULL UNIQUE,   -- kunci utama untuk upsert
    sumber          TEXT NOT NULL,          -- nama sumber di sources.json
    jenis_default   TEXT,                   -- jenis bawaan sumber (cadangan)
    jenis           TEXT,                   -- beasiswa | lomba | magang | lainnya
    judul           TEXT NOT NULL,
    teks            TEXT NOT NULL,          -- sudah dianonimkan (email/telepon)
    penyelenggara   TEXT,
    tenggat         TEXT,                   -- YYYY-MM-DD, NULL bila tidak ditemukan
    tanggal_posting TEXT,                   -- YYYY-MM-DD, NULL bila tidak ditemukan
    sti_label       TEXT,                   -- sti | umum | non_sti
    sti_score       REAL,
    sti_terms       TEXT,                   -- kata kunci pemicu label STI
    content_hash    TEXT NOT NULL,          -- untuk mendeteksi perubahan isi
    first_seen      TEXT NOT NULL,          -- tanggal pertama diambil
    last_seen       TEXT NOT NULL,          -- terakhir masih tampil di sumber
    last_changed    TEXT,                   -- terakhir isinya berubah
    dup_of          INTEGER                 -- diisi deteksi duplikat (bonus)
);
CREATE INDEX IF NOT EXISTS idx_docs_jenis  ON documents(jenis);
CREATE INDEX IF NOT EXISTS idx_docs_tenggat ON documents(tenggat);
CREATE INDEX IF NOT EXISTS idx_docs_sti    ON documents(sti_label);

CREATE TABLE IF NOT EXISTS crawl_runs (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at        TEXT,
    finished_at       TEXT,
    sumber            TEXT,
    list_url          TEXT,
    robots_status     TEXT,
    tautan_ditemukan  INTEGER,
    dokumen_baru      INTEGER,
    dokumen_berubah   INTEGER,
    dokumen_sama      INTEGER,
    diblokir_robots   INTEGER,
    gagal             INTEGER
);
"""

DOC_COLUMNS = [
    "doc_key", "url", "sumber", "jenis_default", "jenis", "judul", "teks", "penyelenggara",
    "tenggat", "tanggal_posting", "sti_label", "sti_score", "sti_terms", "content_hash",
]


def connect(path=DEFAULT_DB):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # dashboard bisa membaca saat crawler menulis
    conn.executescript(SCHEMA)
    return conn


def known_urls(conn):
    return {r["url"] for r in conn.execute("SELECT url FROM documents")}


def upsert_document(conn, doc, today=None):
    """Simpan dokumen. Mengembalikan 'new', 'updated', atau 'unchanged'."""
    today = today or date.today().isoformat()
    row = conn.execute("SELECT id, content_hash FROM documents WHERE url = ?", (doc["url"],)).fetchone()
    if row is None:
        cols = DOC_COLUMNS + ["first_seen", "last_seen", "last_changed"]
        vals = [doc.get(c) for c in DOC_COLUMNS] + [today, today, today]
        conn.execute(f"INSERT INTO documents ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals)
        return "new"
    if row["content_hash"] != doc["content_hash"]:
        sets = [c for c in DOC_COLUMNS if c not in ("doc_key", "url")]
        conn.execute(
            f"UPDATE documents SET {', '.join(c + ' = ?' for c in sets)}, last_seen = ?, last_changed = ? WHERE id = ?",
            [doc.get(c) for c in sets] + [today, today, row["id"]],
        )
        return "updated"
    conn.execute("UPDATE documents SET last_seen = ? WHERE id = ?", (today, row["id"]))
    return "unchanged"


def touch_urls(conn, urls, today=None):
    """Tandai URL yang masih tampil di halaman daftar tanpa mengunduh ulang."""
    today = today or date.today().isoformat()
    conn.executemany("UPDATE documents SET last_seen = ? WHERE url = ?", [(today, u) for u in urls])


def log_run(conn, **kw):
    cols = list(kw)
    conn.execute(f"INSERT INTO crawl_runs ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", list(kw.values()))


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def query_documents(conn, jenis=None, labels=("sti", "umum"), only_active=True, today=None):
    """Dokumen untuk dashboard/pencarian. only_active=True menyembunyikan yang tenggatnya sudah lewat."""
    today = today or date.today().isoformat()
    where, args = [], []
    if jenis:
        where.append("jenis = ?")
        args.append(jenis)
    else:  # dashboard hanya menampilkan tiga jenis; 'lainnya' (mis. lowongan kerja) tetap disimpan
        where.append("jenis IN ('beasiswa', 'lomba', 'magang')")
    if labels:
        where.append(f"sti_label IN ({', '.join('?' * len(labels))})")
        args += list(labels)
    if only_active:
        where.append("(tenggat IS NULL OR tenggat >= ?)")
        args.append(today)
    sql = "SELECT * FROM documents" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id"
    return conn.execute(sql, args).fetchall()
