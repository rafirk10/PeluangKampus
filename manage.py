#!/usr/bin/env python3
"""
Perintah pengelolaan database CampusOpp-IR.

  python manage.py init                      # buat database kosong
  python manage.py stats                     # ringkasan: cakupan sumber dan kesegaran data
  python manage.py reclassify                # hitung ulang jenis/tenggat/penyelenggara/label STI tanpa crawling
  python manage.py export --out data/dataset.csv [--with-text]
"""
import argparse
import csv
import statistics
from collections import Counter
from datetime import date

import db
import extract
import sti


def cmd_stats(conn):
    hari_ini = date.today()
    docs = conn.execute("SELECT * FROM documents").fetchall()
    n = len(docs)
    print(f"Tanggal: {hari_ini.isoformat()}   Total dokumen: {n}")
    if not n:
        return
    for judul, kolom in (("Per sumber", "sumber"), ("Per jenis", "jenis"), ("Per label STI", "sti_label")):
        c = Counter(d[kolom] for d in docs)
        print(f"\n{judul}: " + ", ".join(f"{k}={v}" for k, v in c.most_common()))
    aktif = sum(1 for d in docs if d["tenggat"] and d["tenggat"] >= hari_ini.isoformat())
    lewat = sum(1 for d in docs if d["tenggat"] and d["tenggat"] < hari_ini.isoformat())
    tanpa = n - aktif - lewat
    print(f"\nStatus tenggat: aktif={aktif}, kedaluwarsa={lewat}, tanpa tenggat={tanpa}")
    tampil = [d for d in docs if d["sti_label"] in ("sti", "umum")]
    print(f"Dokumen untuk dashboard (STI + Umum): {len(tampil)}")
    lengkap = sum(1 for d in docs if d["jenis"] != "lainnya" and d["tenggat"] and d["penyelenggara"])
    print(f"Atribut lengkap (jenis, tenggat, penyelenggara): {lengkap}/{n} = {100 * lengkap / n:.0f}%")
    umur = []
    for d in docs:
        ref = d["tanggal_posting"] or d["first_seen"]
        try:
            umur.append((hari_ini - date.fromisoformat(ref)).days)
        except ValueError:
            pass
    if umur:
        print(f"Median umur dokumen: {statistics.median(umur):.0f} hari (dari tanggal posting, atau pertama diambil)")
    baru7 = sum(1 for d in docs if (hari_ini - date.fromisoformat(d["first_seen"])).days <= 7)
    print(f"Dokumen baru dalam 7 hari terakhir: {baru7}")
    print("\nPutaran crawl terakhir per sumber:")
    for r in conn.execute("SELECT * FROM crawl_runs WHERE id IN (SELECT MAX(id) FROM crawl_runs GROUP BY sumber)"):
        print(f"  {r['sumber']:<24} {r['finished_at']}  baru={r['dokumen_baru']} berubah={r['dokumen_berubah']} "
              f"sama={r['dokumen_sama']} diblokir={r['diblokir_robots']} gagal={r['gagal']}  [{r['robots_status']}]")


def cmd_reclassify(conn):
    rows = conn.execute("SELECT id, judul, teks, jenis_default, tanggal_posting, first_seen FROM documents").fetchall()
    for r in rows:
        label, skor, terms = sti.klasifikasi_sti(r["judul"], r["teks"])
        conn.execute(
            "UPDATE documents SET jenis=?, tenggat=?, penyelenggara=?, sti_label=?, sti_score=?, sti_terms=? WHERE id=?",
            (extract.detect_jenis(r["judul"], r["teks"], r["jenis_default"]),
             extract.extract_tenggat(r["judul"] + "\n" + r["teks"], ref_date=r["tanggal_posting"] or r["first_seen"]),
             extract.extract_penyelenggara(r["judul"], r["teks"]), label, skor, terms, r["id"]))
    conn.commit()
    print(f"{len(rows)} dokumen dihitung ulang.")


def cmd_export(conn, out, with_text):
    kolom = ["doc_key", "url", "sumber", "jenis", "judul", "penyelenggara", "tenggat", "tanggal_posting",
             "sti_label", "sti_score", "sti_terms", "first_seen", "last_seen"] + (["teks"] if with_text else [])
    rows = conn.execute(f"SELECT {', '.join(kolom)} FROM documents ORDER BY id").fetchall()
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(kolom)
        w.writerows([list(r) for r in rows])
    print(f"{len(rows)} dokumen ditulis ke {out}")


def main():
    ap = argparse.ArgumentParser(description="Pengelolaan database CampusOpp-IR")
    ap.add_argument("perintah", choices=["init", "stats", "reclassify", "export"])
    ap.add_argument("--db", default=db.DEFAULT_DB)
    ap.add_argument("--out", default="data/dataset.csv")
    ap.add_argument("--with-text", action="store_true")
    a = ap.parse_args()
    conn = db.connect(a.db)
    if a.perintah == "init":
        print(f"Database siap: {a.db}")
    elif a.perintah == "stats":
        cmd_stats(conn)
    elif a.perintah == "reclassify":
        cmd_reclassify(conn)
    else:
        cmd_export(conn, a.out, a.with_text)


if __name__ == "__main__":
    main()
