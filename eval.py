#!/usr/bin/env python3
"""
Pemakaian:
  python eval.py        # Otomatis buat qrels_pool.csv, nilai relevansi, & cetak tabel evaluasi
  python eval.py run    # Hitung ulang jika ada baris di data/qrels_pool.csv yang diedit manual
"""
import argparse
import csv
import math
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

import pandas as pd

import engine
from data import muat_dataset, tambah_status

DB_PATH = "data/campusopp.db"
POOL_CSV = Path("data/qrels_pool.csv")

# (qid, query, jenis_filter, only_open, kriteria_relevan, regex_skor_2, regex_skor_1)
QUERIES = [
    ("Q01", "magang data science", "magang", False,
     "Magang bidang data science, data analyst, atau machine learning",
     r"data\s*scien|data\s*analy|machine\s*learning|analis\s*data|analisis\s*data|big\s*data|data\s*engineer",
     r"\bdata\b|\bai\b|kecerdasan\s*buatan|business\s*intelligence|statistik"),
    ("Q02", "beasiswa S2 luar negeri", "beasiswa", False,
     "Beasiswa studi S2 di universitas luar negeri",
     r"(?:\bs2\b|magister|master).*(?:luar\s*negeri|jepang|japan|korea|belanda|netherlands|inggris|\buk\b|amerika|\busa\b|australia|jerman|germany|singapura|singapore|taiwan|china|tiongkok|hong\s*kong|eropa|europe|malaysia|turki|swiss|prancis|kanada|chevening|fulbright|lpdp|mext|gks|erasmus|daad)|(?:luar\s*negeri|jepang|japan|korea|belanda|netherlands|inggris|\buk\b|amerika|\busa\b|australia|jerman|singapura|taiwan|china|hong\s*kong|eropa|chevening|fulbright|mext|gks|erasmus|daad).*(?:\bs2\b|magister|master)",
     r"\bs2\b|magister|master|luar\s*negeri|international|overseas"),
    ("Q03", "lomba karya tulis ilmiah mahasiswa", "lomba", False,
     "Lomba KTI/esai/paper ilmiah untuk mahasiswa",
     r"(?:karya\s*tulis|\bkti\b|esai|essay|paper|artikel\s*ilmiah|kepenulisan|menulis).*(?:mahasiswa|nasional|perguruan\s*tinggi)|(?:mahasiswa|nasional|perguruan\s*tinggi).*(?:karya\s*tulis|\bkti\b|esai|essay|paper|artikel\s*ilmiah|kepenulisan|menulis)",
     r"karya\s*tulis|\bkti\b|esai|essay|paper|artikel\s*ilmiah|menulis"),
    ("Q04", "hackathon mahasiswa", "lomba", False,
     "Hackathon atau lomba pemrograman/pengembangan aplikasi mahasiswa",
     r"hackathon|pemrograman|coding|pengembangan\s*aplikasi|software\s*dev|app\s*dev|\bctf\b|capture\s*the\s*flag",
     r"teknologi|inovasi\s*digital|\bit\b|informatika|sistem\s*informasi"),
    ("Q05", "beasiswa kuliah di Jepang", "beasiswa", False,
     "Beasiswa kuliah di Jepang (S1/S2/S3)",
     r"jepang|japan|mext|monbukagakusho|mitsui|ajinomoto|inpex|jasso",
     r"asia\s*timur|luar\s*negeri"),
    ("Q06", "magang UI/UX designer", "magang", False,
     "Lowongan magang desain UI/UX atau desain produk",
     r"ui\s*/?\s*ux|user\s*interface|user\s*experience|product\s*design|desain\s*produk|desain\s*antarmuka|figma",
     r"desain\s*grafis|graphic\s*design|creative\s*design|multimedia|frontend|front-end"),
    ("Q07", "internship software engineer", "magang", False,
     "Magang bidang software engineering (backend, frontend, mobile)",
     r"software\s*engineer|developer|programmer|backend|back-end|frontend|front-end|full\s*stack|mobile|android|\bios\b|web\s*dev|rekayasa\s*perangkat\s*lunak",
     r"\bit\b|teknologi\s*informasi|informatika|sistem\s*informasi|\bqa\b|quality\s*assurance|devops"),
    ("Q08", "lomba keamanan siber CTF", "lomba", False,
     "Kompetisi keamanan siber: CTF atau hackathon siber",
     r"keamanan\s*siber|cyber\s*security|\bctf\b|capture\s*the\s*flag|keamanan\s*informasi|hacking|pentest|\bsiber\b",
     r"jaringan|network|hackathon|teknologi\s*informasi"),
    ("Q09", "beasiswa S3 doktor", "beasiswa", False,
     "Beasiswa jenjang S3/doktoral dalam atau luar negeri",
     r"\bs3\b|doktor|doctoral|\bphd\b|ph\.d",
     r"pascasarjana|postgraduate|riset|research"),
    ("Q10", "magang BUMN", "magang", False,
     "Program magang di BUMN atau anak usahanya",
     r"\bbumn\b|magenta|telkom|pertamina|\bpln\b|bank\s*mandiri|\bbri\b|\bbni\b|\bbtn\b|pelindo|angkasa\s*pura|\bkai\b|kereta\s*api|wijaya\s*karya|wika|adhi\s*karya|waskita|hutama\s*karya|pupuk\s*indonesia|krakatau\s*steel|bio\s*farma|kimia\s*farma|pegadaian|jasa\s*marga|jasamarga|semen\s*indonesia|antam|bukit\s*asam|garuda\s*indonesia|damri|peruri|bulog|bpjs",
     r"perusahaan\s*negara|instansi\s*pemerintah|korporat|perbankan"),
    ("Q11", "magang kementerian lembaga pemerintah", "magang", False,
     "Magang di kementerian atau lembaga pemerintah",
     r"kementerian|kemenkeu|kemlu|kemendikbud|kemdiktisaintek|kominfo|komdigi|bappenas|\bbps\b|badan\s*pusat\s*statistik|\bdpr\b|sekretariat\s*jenderal|pemprov|pemkot|pemkab|dinas|lembaga\s*pemerintah|\bojk\b|bank\s*indonesia|\bkpk\b|\bbpk\b|\bbrin\b",
     r"instansi|publik|negara|\bbumn\b"),
    ("Q12", "beasiswa prestasi akademik S1", "beasiswa", False,
     "Beasiswa S1 berbasis prestasi akademik/IPK",
     r"(?:\bs1\b|sarjana|undergraduate).*(?:prestasi|\bipk\b|akademik|unggulan)|(?:prestasi|\bipk\b|akademik|unggulan).*(?:\bs1\b|sarjana|undergraduate)",
     r"\bs1\b|sarjana|undergraduate|prestasi|\bipk\b|akademik"),
    ("Q13", "lomba esai nasional", "lomba", False,
     "Lomba esai tingkat nasional untuk mahasiswa",
     r"(?:esai|essay|karya\s*tulis|\bkti\b|menulis).*nasional|nasional.*(?:esai|essay|karya\s*tulis|\bkti\b|menulis)",
     r"esai|essay|karya\s*tulis|\bkti\b|menulis"),
    ("Q14", "beasiswa yang masih dibuka", "beasiswa", True,
     "Beasiswa yang pendaftarannya masih terbuka hari ini",
     r".*", r".*"),
    ("Q15", "lomba business plan startup", "lomba", False,
     "Kompetisi rencana bisnis, ide startup, atau kewirausahaan",
     r"business\s*plan|rencana\s*bisnis|startup|kewirausahaan|entrepreneurship|business\s*case|ide\s*bisnis|inovasi\s*bisnis",
     r"bisnis|business|manajemen|ekonomi|inovasi"),
    ("Q16", "magang keuangan akuntansi", "magang", False,
     "Magang di bidang finance, akuntansi, atau perbankan",
     r"keuangan|finance|akuntansi|accounting|perbankan|banking|audit|perpajakan|\btax\b|investasi|aktuaria",
     r"bisnis|administrasi|ekonomi|manajemen"),
    ("Q17", "beasiswa bantuan biaya kuliah mahasiswa kurang mampu", "beasiswa", False,
     "Beasiswa/bantuan UKT dan biaya hidup",
     r"kurang\s*mampu|prasejahtera|tidak\s*mampu|\bkip\b|bidikmisi|bantuan\s*biaya|bantuan\s*ukt|biaya\s*hidup|keringanan\s*ukt",
     r"biaya\s*pendidikan|biaya\s*kuliah|bantuan\s*dana|mahasiswa\s*aktif"),
    ("Q18", "lomba analisis data", "lomba", False,
     "Kompetisi data science, analisis data, atau data mining",
     r"analisis\s*data|data\s*analy|data\s*scien|satria\s*data|big\s*data|data\s*mining|visualisasi\s*data|machine\s*learning|statistik",
     r"\bdata\b|\bai\b|kecerdasan\s*buatan|informatika|teknologi"),
    ("Q19", "beasiswa teknik informatika", "beasiswa", False,
     "Beasiswa terbuka untuk mahasiswa informatika/ilmu komputer/STEM",
     r"informatika|teknologi\s*informasi|sistem\s*informasi|ilmu\s*komputer|computer\s*science|teknik|engineering|\bstem\b",
     r"semua\s*jurusan|seluruh\s*jurusan|sains|teknologi"),
    ("Q20", "beasswa s3 hongkong", "beasiswa", False,
     "Beasiswa S3 di Hong Kong (uji koreksi ejaan salah ketik)",
     r"(?:hong\s*kong|hkpfs).*(?:\bs3\b|doktor|doctoral|\bphd\b)|(?:\bs3\b|doktor|doctoral|\bphd\b).*(?:hong\s*kong|hkpfs)",
     r"hong\s*kong|hkpfs|\bs3\b|doktor|\bphd\b"),
]


def load_data():
    df = tambah_status(muat_dataset(DB_PATH), date.today())
    return df, df.to_dict("records")


def filter_izin(df, jenis, only_open):
    m = df["jenis"] == jenis
    if only_open:
        m &= df["status"] == "Masih dibuka"
    return set(df.index[m])


def nilai_otomatis(row, qid, rx2, rx1):
    if qid == "Q14":
        if row["status"] == "Masih dibuka":
            return 2
        return 1 if row["status"] == "Belum diketahui" else 0
    teks = f"{row['judul']} {row['penyelenggara']} {row['teks']}".lower()
    if re.search(rx2, teks, re.S):
        return 2
    if re.search(rx1, teks, re.S):
        return 1
    return 0


def cmd_pool():
    df, docs = load_data()
    eng = engine.SearchEngine(docs)
    rows = []
    for qid, query, jenis, only_open, kriteria, rx2, rx1 in QUERIES:
        izin = filter_izin(df, jenis, only_open)
        kandidat, terlihat = [], set()
        for model in ("bm25", "tfidf"):
            res = eng.cari(query, model=model, izin=izin, koreksi=True, top_k=10).hasil
            for h in res:
                idx = h["idx"]
                if idx not in terlihat:
                    terlihat.add(idx)
                    kandidat.append(idx)
        for idx in kandidat:
            r = df.loc[idx]
            rel = nilai_otomatis(r, qid, rx2, rx1)
            rows.append({
                "qid": qid,
                "query": query,
                "kriteria_relevan": kriteria,
                "doc_id": r["id"],
                "jenis": r["jenis"],
                "status_tenggat": r["status"],
                "tenggat": r["tenggat"].strftime("%Y-%m-%d") if pd.notna(r["tenggat"]) else "-",
                "judul": r["judul"],
                "ringkasan": r["teks"][:180].replace("\n", " "),
                "relevansi": str(rel),
            })

    fieldnames = ["qid", "query", "kriteria_relevan", "doc_id", "jenis",
                  "status_tenggat", "tenggat", "judul", "ringkasan", "relevansi"]
    POOL_CSV.parent.mkdir(parents=True, exist_ok=True)
    with POOL_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print(f"Otomatis membuat & menilai {POOL_CSV} ({len(rows)} kandidat dari {len(QUERIES)} query).")


# ---------------- Metrik Evaluasi (Bab 13) ----------------
def p_at_k(ranked, rel, k):
    return sum(rel.get(d, 0) > 0 for d in ranked[:k]) / k


def recall_at_k(ranked, rel, k):
    n = sum(v > 0 for v in rel.values())
    return sum(rel.get(d, 0) > 0 for d in ranked[:k]) / n if n else 0.0


def ap(ranked, rel):
    n = sum(v > 0 for v in rel.values())
    hits = s = 0
    for i, d in enumerate(ranked, 1):
        if rel.get(d, 0) > 0:
            hits += 1
            s += hits / i
    return s / n if n else 0.0


def ndcg_at_k(ranked, rel, k):
    dcg = sum(rel.get(d, 0) / math.log2(i + 1) for i, d in enumerate(ranked[:k], 1))
    ideal = sorted(rel.values(), reverse=True)[:k]
    idcg = sum(g / math.log2(i + 1) for i, g in enumerate(ideal, 1))
    return dcg / idcg if idcg else 0.0


def build_engine_variant(docs, mode):
    orig_preprocess = engine.preprocess
    if mode == "no_stem":
        def fn(teks, hapus_stopword: bool = True):
            tokens_norm = [engine.normalisasi_token(t) for t in engine.tokenisasi(teks)]
            if hapus_stopword:
                filtered = [t for t in tokens_norm if t not in engine.STOPWORDS]
                if not filtered:
                    filtered = [t for t in tokens_norm if t not in engine._STOP_SASTRAWI]
            else:
                filtered = tokens_norm
            return [t for t in filtered if len(t) >= 2]
        engine.preprocess = fn
    elif mode == "no_stop":
        def fn(teks, hapus_stopword: bool = True):
            return orig_preprocess(teks, hapus_stopword=False)
        engine.preprocess = fn
    return engine.SearchEngine(docs), orig_preprocess

def cmd_run():
    if not POOL_CSV.exists():
        cmd_pool()

    qrels = defaultdict(dict)
    terisi = 0
    with POOL_CSV.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            val = row["relevansi"].strip()
            if val in ("0", "1", "2"):
                qrels[row["qid"]][row["doc_id"]] = int(val)
                terisi += 1

    df, docs = load_data()
    runs = [
        ("R0 (Baseline TF-IDF)", "default", "tfidf", False),
        ("R1 (Tanpa Stemming)", "no_stem", "tfidf", False),
        ("R2 (Tanpa Stopword)", "no_stop", "tfidf", False),
        ("R4 (BM25)", "default", "bm25", False),
        ("R5 (BM25 + Tolerant)", "default", "bm25", True),
    ]

    print(f"\nEvaluasi pada {len(qrels)} query ({terisi} pasangan query-dokumen):\n")
    print(f"{'Run':<24} {'P@5':>7} {'P@10':>7} {'R@10':>7} {'MAP':>7} {'nDCG@10':>9}")
    print("-" * 65)

    ap_per_query_r5 = []
    for label, prep_mode, model, koreksi in runs:
        eng, orig = build_engine_variant(docs, prep_mode)
        try:
            skor_baris = []
            for qid, query, jenis, only_open, *_ in QUERIES:
                if qid not in qrels:
                    continue
                izin = filter_izin(df, jenis, only_open)
                res = eng.cari(query, model=model, izin=izin, koreksi=koreksi).hasil
                ranked = [df.at[h["idx"], "id"] for h in res]
                rel = qrels[qid]
                q_ap = ap(ranked, rel)
                skor_baris.append([
                    p_at_k(ranked, rel, 5),
                    p_at_k(ranked, rel, 10),
                    recall_at_k(ranked, rel, 10),
                    q_ap,
                    ndcg_at_k(ranked, rel, 10),
                ])
                if label.startswith("R5"):
                    ap_per_query_r5.append((q_ap, qid, query, ranked[:3]))
            rata = [sum(c) / len(c) for c in zip(*skor_baris)]
            print(f"{label:<24} {rata[0]:>7.3f} {rata[1]:>7.3f} {rata[2]:>7.3f} {rata[3]:>7.3f} {rata[4]:>9.3f}")
        finally:
            engine.preprocess = orig

    print("\n3 Query dengan AP Terendah pada R5 (untuk Analisis Kesalahan):")
    for q_ap, qid, query, top3 in sorted(ap_per_query_r5)[:3]:
        print(f"  - {qid} ('{query}'): AP = {q_ap:.3f} | Top-3 ID: {top3}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("aksi", nargs="?", default="auto", choices=["auto", "pool", "run"])
    args = ap.parse_args()
    if args.aksi == "auto":
        cmd_pool()
        cmd_run()
    elif args.aksi == "pool":
        cmd_pool()
    else:
        cmd_run()


if __name__ == "__main__":
    main()
