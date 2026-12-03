"""Pemuat dataset (CSV atau JSONL hasil crawler) dan penghitung status tenggat."""
from __future__ import annotations

import json
from datetime import date

import pandas as pd

from bidang import UMUM, tag_bidang

# Skema yang dihasilkan crawler (lihat proposal). Kolom `bidang` opsional:
# bila tidak ada, dihitung otomatis dari judul + teks.
KOLOM = ["id", "jenis", "judul", "penyelenggara", "tenggat", "tenggat_ket", "tutup",
         "tanggal_posting", "teks", "url", "sumber", "tanggal_akses", "duplikat_dari"]


def _baca_sqlite(sumber: str) -> pd.DataFrame:
    import db

    conn = db.connect(sumber)
    try:
        # only_active=False agar filter tenggat di sidebar app.py ("Semua" / "Masih dibuka") tetap bekerja
        rows = db.query_documents(conn, labels=("sti", "umum"), only_active=False)
        baris = []
        for r in rows:
            d = dict(r)
            tenggat = d.get("tenggat") or ""
            baris.append({
                "id": d.get("doc_key") or str(d.get("id", "")),
                "jenis": d.get("jenis") or "",
                "judul": d.get("judul") or "",
                "penyelenggara": d.get("penyelenggara") or "",
                "tenggat": tenggat,
                "tenggat_ket": tenggat,
                "tutup": False,
                "tanggal_posting": d.get("tanggal_posting") or "",
                "teks": d.get("teks") or "",
                "url": d.get("url") or "",
                "sumber": d.get("sumber") or "",
                "tanggal_akses": d.get("last_seen") or d.get("first_seen") or "",
                "duplikat_dari": d.get("dup_of") or "",
            })
        return pd.DataFrame(baris, columns=KOLOM)
    finally:
        conn.close()


def _baca(sumber, nama: str) -> pd.DataFrame:
    if isinstance(sumber, str) and nama.lower().endswith((".db", ".sqlite", ".sqlite3")):
        return _baca_sqlite(sumber)
    if nama.lower().endswith((".jsonl", ".json")):
        if hasattr(sumber, "read"):
            teks = sumber.read()
            teks = teks.decode("utf-8") if isinstance(teks, bytes) else teks
        else:
            with open(sumber, encoding="utf-8") as f:
                teks = f.read()
        baris = [json.loads(x) for x in teks.splitlines() if x.strip()]
        return pd.DataFrame(baris)
    return pd.read_csv(sumber, dtype=str, keep_default_na=False)


def muat_dataset(sumber, nama: str | None = None) -> pd.DataFrame:
    """Baca file dataset, lengkapi kolom, dan beri label bidang."""
    nama = nama or str(sumber)
    df = _baca(sumber, nama).fillna("")
    for k in KOLOM:
        if k not in df.columns:
            df[k] = ""
    df = df.astype({k: "object" for k in df.columns})
    df["jenis"] = df["jenis"].str.lower().str.strip()
    df["tenggat"] = pd.to_datetime(df["tenggat"], errors="coerce")
    df["tanggal_posting"] = pd.to_datetime(df["tanggal_posting"], errors="coerce")
    df["tutup"] = df["tutup"].astype(str).str.lower().isin(["true", "1", "ya", "y"])

    if "bidang" in df.columns:
        df["bidang"] = df["bidang"].apply(
            lambda v: v if isinstance(v, list) else [x for x in str(v).split("|") if x] or [UMUM]
        )
    else:
        df["bidang"] = (df["judul"] + " " + df["teks"]).apply(tag_bidang)
    return df.reset_index(drop=True)


def tambah_status(df: pd.DataFrame, acuan: date) -> pd.DataFrame:
    """Status per dokumen terhadap tanggal acuan: Masih dibuka / Lewat / Ditutup / Belum diketahui."""
    ac = pd.Timestamp(acuan)

    def status(r) -> str:
        if r["tutup"]:
            return "Ditutup"
        if pd.isna(r["tenggat"]):
            return "Belum diketahui"
        return "Masih dibuka" if r["tenggat"] >= ac else "Lewat"

    out = df.copy()
    out["status"] = out.apply(status, axis=1)
    out["sisa_hari"] = (out["tenggat"] - ac).dt.days
    return out
