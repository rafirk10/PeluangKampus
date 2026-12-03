#!/usr/bin/env python3
"""
Crawler etis CampusOpp-IR: mengambil pengumuman dan menyimpannya ke database SQLite.

Alur per sumber:
  halaman daftar -> tautan artikel -> (artikel baru) unduh -> ekstrak atribut
  -> label STI -> simpan/upsert ke database -> catat log putaran

Etika bawaan: cek robots.txt, jeda >= 2 detik, User-Agent jelas, anonimisasi email/telepon.

Pemakaian:
  pip install -r requirements.txt
  python crawler.py --config sources.json --limit 3     # uji coba
  python crawler.py --config sources.json               # putaran mingguan (hanya artikel baru)
  python crawler.py --config sources.json --refresh     # unduh ulang semua untuk deteksi perubahan
  python manage.py stats                                # lihat hasil di database
"""
import argparse
import csv
import hashlib
import json
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

import db
import extract
import sti

DEFAULT_UA = "CampusOppIR-StudentProject/0.1 (proyek kuliah; kontak: ISI-EMAIL-ANDA)"
MIN_DELAY = 2.0

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
TELEPON = re.compile(r"(?<!\d)(?:\+62|62|0)[\s-]?8\d{1,3}[\s-]?\d{3,4}[\s-]?\d{2,5}(?!\d)")


def anonimkan(teks: str) -> str:
    return TELEPON.sub("[TELEPON]", EMAIL.sub("[EMAIL]", teks))


class Fetcher:
    """Pengambil halaman yang sopan: cek robots.txt, jeda, dan penanganan error."""

    def __init__(self, user_agent, delay, max_crawl_delay=5.0):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = user_agent
        self.user_agent = user_agent
        self.delay = delay
        self.max_crawl_delay = max_crawl_delay
        self.last_request = 0.0
        self.robots = {}

    @staticmethod
    def _origin(url):
        p = urlparse(url)
        return f"{p.scheme}://{p.netloc}"

    def robots_for(self, url):
        origin = self._origin(url)
        if origin not in self.robots:
            rp = RobotFileParser()
            try:
                r = self.session.get(origin + "/robots.txt", timeout=15)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                    cd = rp.crawl_delay(self.user_agent)
                    status = f"robots.txt dibaca (crawl-delay: {cd if cd is not None else 0}s)"
                elif r.status_code in (401, 403):
                    rp.disallow_all = True
                    status = f"robots.txt {r.status_code}: dianggap semua dilarang"
                else:
                    rp.allow_all = True
                    status = f"tidak ada robots.txt ({r.status_code})"
            except requests.RequestException as e:
                rp.disallow_all = True
                status = f"gagal mengambil robots.txt ({type(e).__name__}): dilewati"
            self.robots[origin] = (rp, status)
        return self.robots[origin]

    def _tunggu(self, crawl_delay):
        cd_efektif = min(crawl_delay or 0, self.max_crawl_delay)
        sisa = max(self.delay, cd_efektif) - (time.time() - self.last_request)
        if sisa > 0:
            time.sleep(sisa)

    def get(self, url):
        """Mengembalikan (html, alasan). html = None bila tidak diambil."""
        rp, _ = self.robots_for(url)
        if not rp.can_fetch(self.user_agent, url):
            return None, "diblokir_robots"
        crawl_delay = rp.crawl_delay(self.user_agent)
        for percobaan in range(2):
            self._tunggu(crawl_delay)
            try:
                r = self.session.get(url, timeout=20)
            except requests.RequestException as e:
                self.last_request = time.time()
                return None, f"gagal:{type(e).__name__}"
            self.last_request = time.time()
            if r.status_code in (429, 503) and percobaan == 0:
                try:
                    time.sleep(min(int(r.headers.get("Retry-After", "30")), 120))
                except ValueError:
                    time.sleep(30)
                continue
            if r.status_code != 200:
                return None, f"gagal:HTTP{r.status_code}"
            if "html" not in r.headers.get("Content-Type", "").lower():
                return None, "bukan_html"
            if not r.encoding or r.encoding.lower() == "iso-8859-1":
                r.encoding = r.apparent_encoding
            return r.text, "ok"
        return None, "gagal:dibatasi_server"


def teks_dari(soup, selector):
    node = soup.select_one(selector) if selector else None
    return node.get_text(" ", strip=True) if node else ""


def ekstrak_artikel(html, src, url=""):
    soup = BeautifulSoup(html, "html.parser")
    judul = teks_dari(soup, src.get("title_selector", "h1")) or (soup.title.get_text(strip=True) if soup.title else "")
    tanggal = None
    meta = soup.find("meta", attrs={"property": "article:published_time"})
    if meta and meta.get("content"):
        tanggal = extract.parse_tanggal(meta["content"])
    if not tanggal:
        t = soup.find("time")
        if t:
            tanggal = extract.parse_tanggal(t.get("datetime") or t.get_text(" ", strip=True))
    if not tanggal and src.get("date_selector"):
        tanggal = extract.parse_tanggal(teks_dari(soup, src["date_selector"]))
    if not tanggal:  # situs WordPress sering memuat tanggal di URL: /2026/07/23/judul/
        m = re.search(r"/(20\d{2})/(\d{2})/(\d{2})/", url)
        if m:
            tanggal = extract.parse_tanggal("-".join(m.groups()))
    node = soup.select_one(src.get("content_selector", "article")) or soup.body or soup
    for tag in node(["script", "style", "nav", "footer", "form", "aside", "noscript"]):
        tag.decompose()
    teks = re.sub(r"\n\s*\n+", "\n", node.get_text("\n", strip=True))
    return {"judul": anonimkan(judul), "teks": anonimkan(teks), "tanggal_posting": tanggal}


def buat_dokumen(dok, url, src, hari_ini):
    """Lengkapi atribut (jenis, tenggat, penyelenggara, label STI) dan siapkan baris database."""
    ref = dok["tanggal_posting"] or hari_ini
    label, skor, terms = sti.klasifikasi_sti(dok["judul"], dok["teks"])
    return {
        "doc_key": f"{src['name']}-{hashlib.sha1(url.encode()).hexdigest()[:8]}",
        "url": url,
        "sumber": src["name"],
        "jenis_default": src.get("jenis_default"),
        "jenis": extract.detect_jenis(dok["judul"], dok["teks"], src.get("jenis_default")),
        "judul": dok["judul"],
        "teks": dok["teks"],
        "penyelenggara": extract.extract_penyelenggara(dok["judul"], dok["teks"]),
        "tenggat": extract.extract_tenggat(dok["judul"] + "\n" + dok["teks"], ref_date=ref),
        "tanggal_posting": dok["tanggal_posting"],
        "sti_label": label,
        "sti_score": skor,
        "sti_terms": terms,
        "content_hash": hashlib.sha1((dok["judul"] + "\n" + dok["teks"]).encode()).hexdigest(),
    }


def kumpulkan_tautan(fetcher, src, limit):
    tautan, terlihat = [], set()
    list_url = src["list_url"]
    berhalaman = "{page}" in list_url
    for hal in range(1, (src.get("max_pages", 1) if berhalaman else 1) + 1):
        url = list_url.format(page=hal) if berhalaman else list_url
        print(f"  -> mengambil halaman daftar {hal}...", flush=True)
        html, alasan = fetcher.get(url)
        if html is None:
            print(f"  [!] halaman daftar {url} tidak diambil: {alasan}")
            break
        baru = 0
        for a in BeautifulSoup(html, "html.parser").select(src["link_selector"]):
            href = a.get("href")
            if not href:
                continue
            penuh = urljoin(url, href).split("#")[0]
            must = src.get("link_must_contain")
            if must and must not in penuh:
                continue
            if penuh not in terlihat:
                terlihat.add(penuh)
                tautan.append(penuh)
                baru += 1
        if baru == 0 or (limit and len(tautan) >= limit):
            break
    return tautan[:limit] if limit else tautan

def kumpulkan_kartu(fetcher, src, limit):
    """Ekstrak item langsung dari halaman katalog berbasis kartu (tanpa buka halaman detail)."""
    html, alasan = fetcher.get(src["list_url"])
    if html is None:
        print(f"  [!] halaman katalog {src['list_url']} tidak diambil: {alasan}")
        return []
    cards = BeautifulSoup(html, "html.parser").select(src["card_selector"])
    if limit:
        cards = cards[:limit]
    hasil, terlihat = [], set()
    for i, card in enumerate(cards, 1):
        judul = teks_dari(card, src.get("title_selector", "h3"))
        if not judul:
            continue
        a = card.select_one(src.get("link_selector", "a[href^='http']"))
        url = urljoin(src["list_url"], a["href"]).split("#")[0] if a and a.get("href") else src["list_url"]
        cid = card.get("data-id") or str(i)
        if url in terlihat or url == src["list_url"]:
            url = f"{url}#{cid}"
        terlihat.add(url)

        teks = re.sub(r"\n\s*\n+", "\n", card.get_text("\n", strip=True))
        ps = [p.get_text(" ", strip=True) for p in card.select("p") if p.get_text(strip=True)]
        instansi = ps[0] if ps and 2 <= len(ps[0]) <= 80 else None
        tenggat_attr = extract.parse_tanggal(card.get("data-end", ""))
        hasil.append({
            "url": url,
            "dok": {"judul": anonimkan(judul), "teks": anonimkan(teks), "tanggal_posting": None},
            "instansi_hint": instansi,
            "tenggat_hint": tenggat_attr,
        })
    return hasil

def tulis_log_csv(path, baris):
    baru = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(baris.keys()))
        if baru:
            w.writeheader()
        w.writerow(baris)


def main():
    ap = argparse.ArgumentParser(description="Crawler etis CampusOpp-IR (ke database SQLite)")
    ap.add_argument("--config", default="sources.json")
    ap.add_argument("--db", default=db.DEFAULT_DB)
    ap.add_argument("--log", default="data/crawl_log.csv", help="log CSV untuk docs/sources.md")
    ap.add_argument("--source", help="hanya jalankan sumber dengan nama ini")
    ap.add_argument("--limit", type=int, default=0, help="maksimum tautan per sumber (0 = semua)")
    ap.add_argument("--refresh", action="store_true", help="unduh ulang artikel yang sudah ada untuk deteksi perubahan")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    ua = cfg.get("user_agent", DEFAULT_UA)
    if "ISI-EMAIL" in ua:
        sys.exit("Isi 'user_agent' di sources.json dengan kontak Anda (mis. email kampus) sebelum menjalankan crawler.")
    delay = float(cfg.get("delay", MIN_DELAY))
    if delay < MIN_DELAY:
        print(f"[peringatan] delay {delay}s di bawah anjuran {MIN_DELAY}s; pakai hanya untuk uji lokal.")

    conn = db.connect(args.db)
    fetcher = Fetcher(ua, delay)
    hari_ini = date.today().isoformat()

    for src in cfg["sources"]:
        if args.source and src["name"] != args.source:
            continue
        mulai = db.now_iso()
        print(f"\n== {src['name']} ({src['list_url']})")
        _, robots_status = fetcher.robots_for(src["list_url"])
        print(f"  robots.txt: {robots_status}")
        if src.get("card_selector"):
            kartu_list = kumpulkan_kartu(fetcher, src, args.limit)
            print(f"  {len(kartu_list)} kartu ditemukan")
            baru = berubah = sama = diblokir = gagal = 0
            for item in kartu_list:
                row = buat_dokumen(item["dok"], item["url"], src, hari_ini)
                if not row["penyelenggara"] and item["instansi_hint"]:
                    row["penyelenggara"] = item["instansi_hint"]
                if item["tenggat_hint"]:
                    row["tenggat"] = item["tenggat_hint"]
                status = db.upsert_document(conn, row, hari_ini)
                baru += status == "new"
                berubah += status == "updated"
                sama += status == "unchanged"
                tanda = {"new": "+", "updated": "~", "unchanged": "="}[status]
                print(f"  [{tanda}] {row['jenis']:<8} {row['sti_label']:<7} {row['tenggat'] or '-':<10} {row['judul'][:55]}")
            db.log_run(conn, started_at=mulai, finished_at=db.now_iso(), sumber=src["name"], list_url=src["list_url"],
                       robots_status=robots_status, tautan_ditemukan=len(kartu_list), dokumen_baru=baru,
                       dokumen_berubah=berubah, dokumen_sama=sama, diblokir_robots=0, gagal=0)
            conn.commit()
            print(f"  selesai: {baru} baru, {berubah} berubah, {sama} sama")
            continue
        tautan = kumpulkan_tautan(fetcher, src, args.limit)
        print(f"  {len(tautan)} tautan ditemukan")
        sudah = db.known_urls(conn)
        baru = berubah = sama = diblokir = gagal = 0
        disentuh = []
        try:
            for i, url in enumerate(tautan, 1):
                if url in sudah and not args.refresh:
                    disentuh.append(url)
                    sama += 1
                    continue
                html, alasan = fetcher.get(url)
                if html is None:
                    if alasan == "diblokir_robots":
                        diblokir += 1
                    else:
                        gagal += 1
                    print(f"  [-] {url} ({alasan})")
                    continue
                dok = ekstrak_artikel(html, src, url)
                if len(dok["teks"]) < src.get("min_chars", 80):
                    gagal += 1
                    print(f"  [-] {url} (teks terlalu pendek; cek content_selector)")
                    continue
                row = buat_dokumen(dok, url, src, hari_ini)
                status = db.upsert_document(conn, row, hari_ini)
                baru += status == "new"
                berubah += status == "updated"
                sama += status == "unchanged"
                tanda = {"new": "+", "updated": "~", "unchanged": "="}[status]
                print(f"  [{tanda}] {row['jenis']:<8} {row['sti_label']:<7} {row['tenggat'] or '-':<10} {row['judul'][:55]}")
                if i % 10 == 0:
                    conn.commit()
        finally:
            db.touch_urls(conn, disentuh, hari_ini)
            db.log_run(conn, started_at=mulai, finished_at=db.now_iso(), sumber=src["name"], list_url=src["list_url"],
                       robots_status=robots_status, tautan_ditemukan=len(tautan), dokumen_baru=baru,
                       dokumen_berubah=berubah, dokumen_sama=sama, diblokir_robots=diblokir, gagal=gagal)
            conn.commit()
        tulis_log_csv(Path(args.log), {
            "tanggal_akses": hari_ini, "sumber": src["name"], "list_url": src["list_url"], "robots_status": robots_status,
            "tautan_ditemukan": len(tautan), "dokumen_baru": baru, "dokumen_berubah": berubah,
            "dokumen_sama": sama, "diblokir_robots": diblokir, "gagal": gagal,
        })
        print(f"  selesai: {baru} baru, {berubah} berubah, {sama} sama, {diblokir} diblokir robots.txt, {gagal} gagal")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[dihentikan] Proses crawler dibatalkan oleh pengguna.")