from __future__ import annotations

import re

# 1. Koreksi instan untuk kesalahan ketik (typo) yang paling sering terjadi
KAMUS_TYPO: dict[str, str] = {
    # Jenis peluang
    "beasswa": "beasiswa",
    "beasiwa": "beasiswa",
    "beasisw": "beasiswa",
    "beasiswwa": "beasiswa",
    "biasiswa": "beasiswa",
    "besiswa": "beasiswa",
    "schollarship": "beasiswa",
    "scholaship": "beasiswa",
    "scolarship": "beasiswa",
    "magan": "magang",
    "maggang": "magang",
    "mgang": "magang",
    "intership": "magang",
    "internsip": "magang",
    "internhsip": "magang",
    "intrenship": "magang",
    "lomb": "lomba",
    "lobma": "lomba",
    "lomab": "lomba",
    "komptisi": "lomba",
    "kompetis": "lomba",
    "competiton": "lomba",

    "hakathon": "hackathon",
    "hackaton": "hackathon",
    "hackthon": "hackathon",
    "hackathn": "hackathon",
    "cyberscurity": "cybersecurity",
    "cybersecurty": "cybersecurity",
    "keamnan": "keamanan",
    "informatka": "informatika",
    "inforamtika": "informatika",
    "sistim": "sistem",
    "teknolgi": "teknologi",
    "progammer": "programmer",
    "programer": "programmer",
    "developr": "developer",
    "enginer": "engineer",
    "enginering": "engineering",
    "analis": "analisis",
    "analitics": "analytics",
    "scince": "science",
    "desin": "desain",
    "disain": "desain",
    "desian": "desain",

    "akuntnsi": "akuntansi",
    "akuntasi": "akuntansi",
    "keuagan": "keuangan",
    "keuagnan": "keuangan",
    "mahasiwa": "mahasiswa",
    "mahsiswa": "mahasiswa",
    "kementrian": "kementerian",
    "kementerin": "kementerian",
    "pemerinth": "pemerintah",
    "hongkog": "hongkong",
    "jepng": "jepang",
    "jepan": "jepang",
    "erop": "eropa",
    "amerka": "amerika",
    "kora": "korea",
}

# 2. Normalisasi frasa multi-kata (diproses sebelum pemecahan token)
NORMALISASI_FRASA: dict[str, str] = {
    "capture the flag": "ctf",
    "cyber security": "siber",
    "information security": "siber",
    "keamanan siber": "siber",
    "keamanan informasi": "siber",
    "software engineer": "developer",
    "software engineering": "developer",
    "software developer": "developer",
    "web developer": "developer",
    "mobile developer": "developer",
    "app development": "hackathon",
    "application development": "hackathon",
    "lomba coding": "hackathon",
    "competitive programming": "hackathon",
    "ui ux": "uiux",
    "user interface": "uiux",
    "user experience": "uiux",
    "product design": "uiux",
    "product designer": "uiux",
    "data science": "datascience",
    "data scientist": "datascience",
    "data analyst": "dataanalyst",
    "data analytics": "dataanalyst",
    "analisis data": "dataanalyst",
    "machine learning": "ml",
    "deep learning": "ml",
    "artificial intelligence": "ai",
    "kecerdasan buatan": "ai",
    "business plan": "businessplan",
    "business case": "businesscase",
    "karya tulis ilmiah": "kti",
    "karya tulis": "kti",
    "paper ilmiah": "kti",
    "luar negeri": "luarnegeri",
    "hong kong": "hongkong",
    "kurang mampu": "kip",
    "bantuan biaya": "kip",
    "kerja praktik": "magang",
    "kerja praktek": "magang",
    "studi independen": "msib",
}

# 3. Normalisasi sinonim, terjemahan Inggris-Indonesia, & singkatan per domain
NORMALISASI_KATA: dict[str, str] = {
    # Jenis peluang
    "internship": "magang",
    "internships": "magang",
    "intern": "magang",
    "interns": "magang",
    "ojt": "magang",
    "pkl": "magang",
    "kp": "magang",
    "apprentice": "magang",
    "apprenticeship": "magang",
    "trainee": "magang",
    "scholarship": "beasiswa",
    "scholarships": "beasiswa",
    "fellowship": "beasiswa",
    "grant": "beasiswa",
    "grants": "beasiswa",
    "bursary": "beasiswa",
    "funding": "beasiswa",
    "competition": "lomba",
    "competitions": "lomba",
    "contest": "lomba",
    "championship": "lomba",
    "tournament": "lomba",
    "olympiad": "lomba",
    "olimpiade": "lomba",
    "kompetisi": "lomba",
    "sayembara": "lomba",

    # Software engineering & pemrograman (perbaikan Q04 & Q07)
    "engineer": "developer",
    "engineering": "developer",
    "programmer": "developer",
    "coder": "developer",
    "dev": "developer",
    "backend": "developer",
    "frontend": "developer",
    "fullstack": "developer",
    "devops": "developer",
    "sysadmin": "developer",
    "software": "developer",
    "coding": "hackathon",
    "pemrograman": "hackathon",
    "aplikasi": "hackathon",

    # Keamanan siber (perbaikan Q08)
    "cybersecurity": "siber",
    "cyber": "siber",
    "infosec": "siber",
    "security": "siber",
    "keamanan": "siber",
    "pentest": "siber",
    "pentesting": "siber",
    "hacking": "siber",
    "forensik": "siber",
    "forensics": "siber",

    # Data, AI & analitik
    "analytics": "dataanalyst",
    "analitik": "dataanalyst",
    "statistik": "dataanalyst",
    "statistika": "dataanalyst",
    "tableau": "dataanalyst",
    "powerbi": "dataanalyst",
    "nlp": "ai",
    "llm": "ai",

    # UI/UX & desain
    "ui": "uiux",
    "ux": "uiux",
    "designer": "desain",
    "design": "desain",
    "figma": "uiux",
    "prototype": "uiux",
    "prototyping": "uiux",
    "wireframe": "uiux",

    # Bisnis, keuangan & karya tulis
    "accounting": "akuntansi",
    "finance": "keuangan",
    "financial": "keuangan",
    "fintech": "keuangan",
    "ekonomi": "keuangan",
    "perbankan": "keuangan",
    "banking": "keuangan",
    "startup": "businessplan",
    "kewirausahaan": "businessplan",
    "entrepreneurship": "businessplan",
    "esai": "kti",
    "essay": "kti",
    "lkti": "kti",
    "lkts": "kti",
    "artikel": "kti",
    "jurnal": "kti",

    # Instansi, jenjang & negara
    "kementerian": "pemerintah",
    "lembaga": "pemerintah",
    "instansi": "pemerintah",
    "pemda": "pemerintah",
    "asn": "pemerintah",
    "sarjana": "s1",
    "undergraduate": "s1",
    "bachelor": "s1",
    "magister": "s2",
    "master": "s2",
    "masters": "s2",
    "pascasarjana": "s2",
    "postgraduate": "s2",
    "doktor": "s3",
    "doktoral": "s3",
    "phd": "s3",
    "doctoral": "s3",
    "doctorate": "s3",
    "overseas": "luarnegeri",
    "abroad": "luarnegeri",
    "international": "luarnegeri",
    "internasional": "luarnegeri",
    "japan": "jepang",
    "korea": "korsel",
    "southkorea": "korsel",
    "europe": "eropa",
    "usa": "amerika",
    "uk": "inggris",
    "singapore": "singapura",
    "china": "tiongkok",
    "ti": "informatika",
    "ilkom": "informatika",
    "si": "sisteminformasi",
    "sti": "sisteminformasi",
}

# 4. Stopword domain
STOP_DOMAIN: set[str] = {
    "mahasiswa",
    "program",
    "kegiatan",
    "peserta",
    "info",
    "informasi",
    "pendaftaran",
    "daftar",
    "peluang",
    "kesempatan",
    "nasional",
    "tahun",
    "periode",
    "batch",
    "2025",
    "2026",
    "2027",
}

# 5. Gabungan seluruh kosakata domain yang sah (agar kata teknis valid tidak salah dikoreksi)
KOSAKATA_VALID: set[str] = (
    set(KAMUS_TYPO.values())
    | set(NORMALISASI_FRASA.values())
    | set(NORMALISASI_KATA.keys())
    | set(NORMALISASI_KATA.values())
    | {
        "ctf", "uiux", "bumn", "msib", "kip", "ukt", "python", "sql", "java",
        "javascript", "react", "flutter", "cloud", "aws", "gcp", "azure",
        "docker", "linux", "jaringan", "mikrotik", "cisco", "iot", "esp32",
        "robotik", "bisnis", "manajemen", "produk", "analis", "riset",
    }
)

_POLA_FRASA = [
    (re.compile(r"\b" + re.escape(frasa) + r"\b"), pengganti)
    for frasa, pengganti in sorted(NORMALISASI_FRASA.items(), key=lambda x: -len(x[0]))
]


def terapkan_frasa(teks: str) -> str:
    """Mengganti frasa multi-kata domain menjadi token kanonik sebelum tokenisasi."""
    hasil = teks.lower()
    hasil = hasil.replace("ui/ux", "uiux").replace("s1/s2", "s1 s2").replace("s2/s3", "s2 s3")
    for pola, pengganti in _POLA_FRASA:
        hasil = pola.sub(pengganti, hasil)
    return hasil


def normalisasi_token(token: str) -> str:
    """Memperbaiki typo eksplisit lalu memetakan sinonim ke bentuk kanonik."""
    t = KAMUS_TYPO.get(token, token)
    return NORMALISASI_KATA.get(t, t)
