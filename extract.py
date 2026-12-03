"""
Ekstraksi atribut dasar dari teks pengumuman: jenis, tenggat, penyelenggara.
Berbasis aturan (regex dan kata kunci) agar mudah dijelaskan dan diuji akurasinya.
"""
import re
from datetime import date, timedelta

BULAN = {
    "januari": 1, "jan": 1, "februari": 2, "feb": 2, "maret": 3, "mar": 3,
    "april": 4, "apr": 4, "mei": 5, "juni": 6, "jun": 6, "juli": 7, "jul": 7,
    "agustus": 8, "agu": 8, "ags": 8, "september": 9, "sep": 9, "sept": 9,
    "oktober": 10, "okt": 10, "november": 11, "nov": 11, "desember": 12, "des": 12,
    "january": 1, "february": 2, "march": 3, "may": 5, "june": 6, "july": 7,
    "august": 8, "october": 10, "december": 12,
    "dec": 12, "oct": 10, "aug": 8, "agust": 8, "agt": 8,  # singkatan yang dipakai situs sungguhan
}
_BLN = "|".join(sorted((re.escape(b) for b in BULAN), key=len, reverse=True))


def _mk(d, m, y):
    try:
        y = int(y)
        if 2000 <= y <= 2100:
            return date(y, BULAN[m.lower().rstrip(".")], int(d))
    except (ValueError, KeyError):
        pass
    return None


def parse_tanggal(teks):
    """'17 November 2026' atau '2026-11-17T09:00' menjadi 'YYYY-MM-DD'; selain itu None."""
    if not teks:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", teks)
    if m:
        return m.group(0)
    m = re.search(rf"(\d{{1,2}})\s*({_BLN})\.?,?\s*(\d{{4}})", teks, re.I)
    if m:
        d = _mk(m.group(1), m.group(2), m.group(3))
        return d.isoformat() if d else None
    return None


# ---------------- tenggat ----------------
_DATE = re.compile(rf"(?<!\d)(\d{{1,2}})\s*({_BLN})\.?,?\s*(\d{{4}})(?!\d)", re.I)
_SEP = r"(?:-|–|—|s\.?\s?d\.?|s/d|sampai(?:\s+dengan)?|hingga|to)"
_RANGE = re.compile(
    rf"(?<!\d)(\d{{1,2}})\s*(?:({_BLN})\.?,?\s*(?:\d{{4}}\s*)?)?{_SEP}\s*(\d{{1,2}})\s*({_BLN})\.?,?\s*(\d{{4}})(?!\d)",
    re.I)
_NOYEAR = re.compile(
    rf"(?:hingga|sampai|s\.?\s?d\.?|deadline|paling\s+lambat)\s+(\d{{1,2}})\s*({_BLN})\b(?!\.?,?\s*\d{{4}})", re.I)
CLOSE_STRONG = r"(?:deadline|closes?(?:\s+on)?|batas\s+(?:akhir|waktu|pendaftaran|lamar)|tenggat|paling\s+lambat|penutupan(?:\s+lamaran)?|ditutup|closing|last\s+day|due\s+date|apply\s+before)"
CLOSE_WEAK = r"(?:\bhingga\b|\bsampai\b|\bs\.?\s?d\b\.?|s/d|\bsebelum\b|\buntil\b|\bbefore\b)"
SKIP = r"(?:pengumuman|wawancara|interview|\bfinal\b|pelaksanaan|training|penempatan|technical\s+meeting|workshop|webinar|seleksi)"


def _prio(ctx):
    ctx = ctx.lower()

    def last(p):
        ms = list(re.finditer(p, ctx))
        return ms[-1].end() if ms else -1

    s, w, k = last(CLOSE_STRONG), last(CLOSE_WEAK), last(SKIP)
    best = max(s, w)
    if best < 0 or k > best:
        return 0
    return 3 if s >= 0 and s >= w else 2


def extract_tenggat(teks, ref_date=None):
    """Tanggal tutup pendaftaran (YYYY-MM-DD) atau None. ref_date: tanggal posting/akses (untuk tahun yang hilang)."""
    cands, spans = [], []  # (prioritas, -posisi, tanggal)
    for m in _RANGE.finditer(teks):
        d = _mk(m.group(3), m.group(4), m.group(5))
        spans.append((m.start(), m.end()))
        if d and not re.search(SKIP, teks[max(0, m.start() - 30):m.start()].lower()):
            cands.append((2, -m.start(), d))
    for m in _DATE.finditer(teks):
        if any(a <= m.start() < b for a, b in spans):
            continue
        d = _mk(m.group(1), m.group(2), m.group(3))
        p = _prio(teks[max(0, m.start() - 45):m.start()])
        if d and p:
            cands.append((p, -m.start(), d))
    if cands:
        return max(cands)[2].isoformat()
    # cadangan: "hingga 30 November" tanpa tahun
    ref = date.fromisoformat(ref_date) if ref_date else date.today()
    for m in _NOYEAR.finditer(teks):
        d = _mk(m.group(1), m.group(2), ref.year)
        if d:
            if d < ref - timedelta(days=30):
                d = _mk(m.group(1), m.group(2), ref.year + 1) or d
            return d.isoformat()
    return None


# ---------------- jenis ----------------
JENIS_KW = {
    "beasiswa": [r"beasiswa", r"scholarship", r"fellowship", r"bantuan biaya (?:kuliah|pendidikan)", r"tuition"],
    "lomba": [r"lomba", r"kompetisi", r"competition", r"hackathon", r"contest", r"olimpiade", r"kejuaraan", r"\bctf\b"],
    "magang": [r"magang", r"internship", r"\binterns?\b", r"praktik kerja", r"kerja praktik", r"apprenticeship", r"studi independen"],
    "lowongan": [r"lowongan kerja", r"\bloker\b", r"full[- ]?time", r"karyawan tetap", r"new graduate"],
}


def detect_jenis(judul, teks, jenis_default=None):
    """beasiswa | lomba | magang | lainnya. Judul berbobot lebih besar daripada isi."""
    jl, tl = judul.lower(), teks.lower()
    skor = {}
    for jenis, pats in JENIS_KW.items():
        s = 0
        for p in pats:
            if re.search(p, jl):
                s += 4
            s += min(len(re.findall(p, tl)), 3)
        skor[jenis] = s
    best = max(skor, key=skor.get)
    if skor[best] < 2:
        return jenis_default or "lainnya"
    if list(skor.values()).count(skor[best]) > 1 and jenis_default in skor and skor[jenis_default] == skor[best]:
        best = jenis_default
    return "lainnya" if best == "lowongan" else best


# ---------------- penyelenggara ----------------
_STOP = re.compile(r"\s+(?:yang|untuk|dengan|pada|di|tahun|periode|bagi|kepada|dalam|guna|dan\s+(?:dibuka|terbuka))\b", re.I)
_PATTERNS = [
    re.compile(r"(?:diselenggarakan|diadakan|dibuka|diumumkan|ditawarkan|dikelola)\s+oleh\s+([^\n.;,:()]{3,80})", re.I),
    re.compile(r"(?:penyelenggara|organizer|organi[sz]ed\s+by|perusahaan|company|instansi)\s*[:\-]\s*([^\n.;,()]{2,80})", re.I),
]
_ORG = re.compile(
    r"\b(?:PT\.?|CV\.?|Universitas|Institut|Politeknik|Kementerian|Badan|Bank|Yayasan|Lembaga|Dinas|Pemerintah|Himpunan)"
    r"\s+[A-Z][\w&.\-]*(?:\s+[A-Z][\w&.\-]*){0,4}")


def _bersih(o):
    o = _STOP.split(o, 1)[0].strip(" -–:,")
    return o if 3 <= len(o) <= 80 and o[0].isupper() else None


def extract_penyelenggara(judul, teks):
    for p in _PATTERNS:
        m = p.search(teks)
        if m and _bersih(m.group(1)):
            return _bersih(m.group(1))
    for sumber in (judul, teks[:600]):
        m = _ORG.search(sumber)
        if m and _bersih(m.group(0)):
            return _bersih(m.group(0))
    return None
