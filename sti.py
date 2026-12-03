"""
Penanda relevansi jurusan Sistem dan Teknologi Informasi (STI).

Pendekatan: skor berbasis kamus kata kunci (mudah dijelaskan dan diuji).
  label 'sti'     : pengumuman jelas terkait STI
  label 'umum'    : terbuka untuk semua jurusan (tetap ditampilkan, diberi label Umum)
  label 'non_sti' : bidang lain (disimpan di database, disembunyikan di dashboard)

Kamus di bawah adalah titik awal. Sesuaikan dengan prodi Anda, lalu jalankan
`python manage.py reclassify` untuk menerapkan ulang tanpa crawling ulang.
"""
import re

STRONG = [
    "informatika", "teknologi informasi", "sistem informasi", "ilmu komputer", "computer science",
    "software", "perangkat lunak", "rekayasa perangkat lunak", "programmer", "pemrograman",
    "programming", "developer", "pengembang aplikasi", "frontend", "front-end", "backend",
    "back-end", "full stack", "fullstack", "web developer", "mobile developer", "game developer",
    "android", "data scientist", "data science", "data analyst", "analis data", "analisis data",
    "analitik data", "data analytics", "data engineer", "big data", "data mining", "machine learning",
    "deep learning", "kecerdasan buatan", "artificial intelligence", "ai", "nlp", "computer vision",
    "cyber security", "cybersecurity", "keamanan siber", "keamanan informasi", "siber", "ctf",
    "hackathon", "devops", "cloud", "jaringan komputer", "basis data", "database", "ui/ux", "ux",
    "ui designer", "qa engineer", "quality assurance", "it audit", "business intelligence",
    "blockchain", "internet of things", "iot", "coding", "sistem cerdas",
]
MEDIUM = [
    "teknologi", "digital", "data", "aplikasi", "sistem", "analytics", "analitik", "startup",
    "robotik", "sql", "python", "java", "algoritma", "komputer", "informasi", "website", "web",
    "internet", "otomasi",
]
NON_STI = [
    "kedokteran", "keperawatan", "farmasi", "kesehatan masyarakat", "pertanian", "peternakan",
    "perikanan", "kehutanan", "hukum", "akuntansi", "accounting", "perpajakan", "aktuaria",
    "actuarial", "finance", "inventory", "agribisnis", "gizi", "psikologi",
]
ALL_MAJORS = [
    "semua jurusan", "seluruh jurusan", "semua program studi", "seluruh program studi", "semua prodi",
    "seluruh prodi", "segala jurusan", "semua fakultas", "seluruh fakultas", "lintas jurusan",
    "lintas disiplin", "all majors", "all disciplines", "all fields", "terbuka untuk semua",
    "tanpa batasan jurusan", "berbagai jurusan",
    "mahasiswa aktif", "mahasiswa s1", "mahasiswa d3", "mahasiswa d4", "mahasiswa diploma",
    "mahasiswa sarjana", "mahasiswa indonesia", "perguruan tinggi", "jenjang s1", "jenjang d3",
]


def _re(terms):
    alt = "|".join(sorted((re.escape(t) for t in terms), key=len, reverse=True))
    return re.compile(rf"(?<![a-z0-9])({alt})(?![a-z0-9])")


STRONG_RE, MEDIUM_RE, NON_RE, ALL_RE = _re(STRONG), _re(MEDIUM), _re(NON_STI), _re(ALL_MAJORS)
IT_RE = re.compile(r"(?<![A-Za-z0-9])IT(?![A-Za-z0-9])")  # 'IT' huruf besar saja


def _hits(rx, text):
    return {m.group(1) for m in rx.finditer(text)}


def klasifikasi_sti(judul, teks):
    """Mengembalikan (label, skor, terms)."""
    jl, tl = judul.lower(), teks.lower()
    it_title, it_text = bool(IT_RE.search(judul)), bool(IT_RE.search(teks))

    s_title = _hits(STRONG_RE, jl) | ({"IT"} if it_title else set())
    s_all = _hits(STRONG_RE, tl) | ({"IT"} if it_text else set())
    s_text = s_all - s_title
    # hapus kata kunci kuat sebelum menghitung kata kunci sedang (hindari hitung ganda)
    m_title = _hits(MEDIUM_RE, STRONG_RE.sub(" ", jl))
    m_text = _hits(MEDIUM_RE, STRONG_RE.sub(" ", tl)) - m_title
    non_title = _hits(NON_RE, jl)
    non_all = _hits(NON_RE, jl + "\n" + tl)

    raw = 3 * len(s_title) + 2 * min(len(s_text), 5) + 2 * len(m_title) + min(len(m_text), 5)
    skor = round(min(1.0, raw / 10), 2)
    terms = sorted(s_title) + sorted(s_text)[:5]

    if s_title or len(s_all) >= 2:
        label = "sti"
    elif raw >= 5 and not non_title:
        label = "sti"
    elif ALL_RE.search(jl + "\n" + tl) and not non_title and not non_all:
        label = "umum"
    else:
        label = "non_sti"
    return label, skor, ", ".join(terms[:8])
