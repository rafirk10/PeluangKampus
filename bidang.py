"""Taksonomi bidang peminatan untuk mahasiswa Sistem Informasi.

Setiap pengumuman diberi satu atau lebih label bidang lewat aturan kata kunci
(regex dengan batas kata). Aturan ini sengaja sederhana dan transparan supaya
mudah dijelaskan saat presentasi dan mudah diuji akurasinya pada sampel
berlabel manual (sama seperti ekstraksi jenis/tenggat/penyelenggara).

Untuk mengubah atau menambah bidang, cukup edit kamus BIDANG di bawah.
"""
import re

UMUM = "Umum (lintas bidang)"

# nama bidang -> daftar pola kata kunci (huruf kecil, boleh regex)
BIDANG = {
    "Machine Learning & AI": [
        r"machine learning", r"deep learning", r"kecerdasan buatan",
        r"artificial intelligence", r"\bai\b", r"\bml\b", r"\bnlp\b",
        r"computer vision", r"\bllm\b", r"generative", r"data scientist",
        r"neural", r"pembelajaran mesin",
    ],
    "Data & Analitik": [
        r"\bdata\b", r"data science", r"data analyst", r"analisis data",
        r"big data", r"data mining", r"business intelligence", r"\bbi\b",
        r"basis data", r"database", r"\bsql\b", r"data engineer",
        r"analytics", r"analitik", r"visualisasi",
    ],
    "Jaringan & Infrastruktur": [
        r"jaringan", r"network", r"networking", r"\bcloud\b", r"devops",
        r"\bserver\b", r"infrastruktur", r"telekomunikasi", r"\biot\b",
        r"internet of things", r"\bccna\b", r"\bcisco\b", r"\b5g\b",
        r"sistem operasi",
    ],
    "Keamanan Siber": [
        r"keamanan siber", r"cyber ?security", r"\bsiber\b", r"\bctf\b",
        r"penetration", r"pentest", r"keamanan informasi", r"kaspersky",
        r"hacknusa",
    ],
    "Software & Web": [
        r"software", r"developer", r"programmer", r"backend", r"frontend",
        r"full ?stack", r"\bweb\b", r"mobile", r"android", r"\bios\b",
        r"aplikasi", r"coding", r"pemrograman", r"programming",
        r"hackathon", r"rekayasa perangkat lunak", r"\bapi\b",
    ],
    "UI/UX & Desain": [
        r"ui ?/ ?ux", r"\bux\b", r"user interface", r"user experience",
        r"desain produk", r"product design", r"figma",
    ],
    "Bisnis & Manajemen SI": [
        r"sistem informasi", r"\berp\b", r"bisnis", r"business", r"startup",
        r"kewirausahaan", r"manajemen", r"keuangan", r"finance",
        r"akuntansi", r"perbankan", r"product manager", r"konsultan",
        r"transformasi digital", r"digital transformation", r"b2b",
    ],
}

_COMPILED = {
    nama: [re.compile(p) for p in pola] for nama, pola in BIDANG.items()
}

SEMUA_BIDANG = list(BIDANG.keys()) + [UMUM]


def tag_bidang(teks: str) -> list[str]:
    """Kembalikan daftar bidang yang cocok untuk sebuah teks.

    Bila tidak ada yang cocok, dokumen dilabeli UMUM (misalnya beasiswa
    pendanaan umum yang terbuka untuk semua jurusan).
    """
    t = (teks or "").lower()
    hasil = [nama for nama, pola in _COMPILED.items() if any(p.search(t) for p in pola)]
    return hasil or [UMUM]
