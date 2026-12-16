"""Dashboard pencarian peluang (beasiswa, lomba, magang) untuk mahasiswa Sistem Informasi.
Jalankan:  python -m streamlit run app.py
"""
from __future__ import annotations

import hashlib
import html
import math
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from bidang import SEMUA_BIDANG, UMUM
from data import muat_dataset, tambah_status
from engine import SearchEngine

DATA_DEFAULT = Path(__file__).parent / "data" / "campusopp.db"
DATA_SAMPLE = Path(__file__).parent / "data" / "sample_dataset.csv"
PER_HALAMAN = 10
CONTOH_QUERY = ["magang data science", "lomba keamanan siber", "beasswa s3 hongkong", "intern*", "hackathon"]
JENIS_LABEL = {"beasiswa": "Beasiswa", "lomba": "Lomba", "magang": "Magang"}

st.set_page_config(page_title="Cari Peluang Kampus", layout="wide")


@st.cache_data(show_spinner=False)
def _muat_data(path: str, mtime: float) -> pd.DataFrame:
    return muat_dataset(path)


@st.cache_resource(show_spinner=False)
def _bangun_engine(kunci: str, _docs: list[dict]) -> SearchEngine:
    return SearchEngine(_docs)


def esc(x) -> str:
    return html.escape(str(x), quote=True)


# --------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Pengaturan")
    dark_mode = st.toggle("Mode gelap", value=False, key="dark_mode")

    path = DATA_DEFAULT if DATA_DEFAULT.exists() else DATA_SAMPLE
    df_raw = _muat_data(str(path), path.stat().st_mtime)

    acuan = st.date_input("Tanggal acuan (hari ini)", value=date.today(),
                          help="Status tenggat dihitung terhadap tanggal ini.")
    model_label = st.radio("Model ranking", ["BM25", "TF-IDF (VSM)"], index=0)
    model = "bm25" if model_label == "BM25" else "tfidf"
    koreksi = st.checkbox("Koreksi ejaan otomatis", value=True)

    st.subheader("Filter")
    with st.container():
        st.markdown('<span class="jenis-bullet"></span><div style="font-size:.875rem;margin-bottom:2px;">Jenis peluang</div>',
                    unsafe_allow_html=True)
        jenis_pilih = [k for k, lbl in JENIS_LABEL.items() if st.checkbox(lbl, value=True, key=f"jenis_{k}")]

    status_pilih = st.radio("Tenggat", ["Semua (termasuk yang sudah lewat)", "Masih dibuka", "Rentang tenggat"], index=1)
    rentang = st.date_input("Dari - sampai", value=(acuan, acuan + timedelta(days=60))) if status_pilih == "Rentang tenggat" else None
    sertakan_unknown = st.checkbox("Sertakan yang tenggatnya belum diketahui", value=True,
                                   disabled=status_pilih.startswith("Semua"))


# ------------------------------------------------------------- tema & css
VARS = (
    """color-scheme:dark;--bg-app:#0E1117;--bg-side:#161B22;--bg-card:#1C212B;--bg-alert:#232936;
       --border:#333C4D;--text:#F1F5F9;--muted:#94A3B8;--accent:#6B8AFF;
       --c-jenis-bg:#1E2E5C;--c-jenis-fg:#93B4FF;--c-hijau-bg:#0F3D2E;--c-hijau-fg:#6EE7B7;
       --c-abu-bg:#283040;--c-abu-fg:#CBD5E1;--c-kun-bg:#422E08;--c-kun-fg:#FCD34D;
       --c-bid-bg:#2E1D52;--c-bid-fg:#C4B5FD;--c-dup-bg:#4A1814;--c-dup-fg:#FCA5A5;"""
    if dark_mode else
    """color-scheme:light;--bg-app:#F8FAFC;--bg-side:#F1F5F9;--bg-card:#FFFFFF;--bg-alert:#FFFBEB;
       --border:#DDE2EC;--text:#1F2430;--muted:#4A5266;--accent:#2B4BC7;
       --c-jenis-bg:#E3E9FF;--c-jenis-fg:#1B3399;--c-hijau-bg:#DDF3EA;--c-hijau-fg:#0A5A43;
       --c-abu-bg:#E8EBF1;--c-abu-fg:#3B4358;--c-kun-bg:#FFF0CF;--c-kun-fg:#6B4500;
       --c-bid-bg:#EEE7FB;--c-bid-fg:#4A2A9B;--c-dup-bg:#FDE4E1;--c-dup-fg:#8A1F11;"""
)

st.markdown(f"""<style>
:root {{ {VARS} }}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"], .main {{
  background-color: var(--bg-app) !important; color: var(--text) !important;
}}
[data-testid="stSidebar"] {{
  background-color: var(--bg-side) !important; border-right: 1px solid var(--border);
}}
:is(h1, h2, h3, h4, p, label, [data-testid="stSidebar"] *, [data-testid="stMetricValue"], [data-testid="stAlert"] *) {{
  color: var(--text) !important;
}}
:is([data-testid="stCaptionContainer"] p, [data-testid="stMetricLabel"] p) {{ color: var(--muted) !important; }}
:is([data-testid="stAlert"], [data-testid="stAlertContainer"]) {{
  background-color: var(--bg-alert) !important; border: 1px solid var(--border) !important;
}}

/* Bullet bulat berderet ke bawah khusus filter Jenis Peluang */
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]:has(.jenis-bullet) {{ gap: 0.3rem !important; }}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]:has(.jenis-bullet) > :first-child {{ display: none !important; }}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]:has(.jenis-bullet) [data-testid="stCheckbox"] label > :first-child {{
  border-radius: 50% !important; width: 16px !important; height: 16px !important;
  border: 2px solid var(--accent) !important; background: transparent !important;
}}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]:has(.jenis-bullet) [data-testid="stCheckbox"]:has(input:checked) label > :first-child {{
  background: var(--accent) !important;
}}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]:has(.jenis-bullet) [data-testid="stCheckbox"] svg {{ display: none !important; }}

/* Input, date picker (tanggal acuan & rentang), selectbox, kalender & pills */
:is([data-testid="stSidebar"], [data-testid="stAppViewContainer"]) [data-testid="stDateInput"] :is(div, input),
[data-testid="stAppViewContainer"] [data-testid="stTextInput"] :is(div, input),
[data-testid="stAppViewContainer"] div[data-baseweb="select"] > div,
[data-testid="stAppViewContainer"] div[data-baseweb="select"] > div > div {{
  background-color: var(--bg-card) !important; border-color: var(--border) !important;
  color: var(--text) !important; -webkit-text-fill-color: var(--text) !important;
}}
.stApp input::placeholder {{ color: var(--muted) !important; -webkit-text-fill-color: var(--muted) !important; opacity: 1 !important; }}
:is([data-testid="stDateInput"], [data-baseweb="select"]) svg {{ fill: var(--muted) !important; color: var(--muted) !important; }}
:is([data-baseweb="popover"] > div, [data-baseweb="calendar"], ul[role="listbox"], li[role="option"]) {{
  background-color: var(--bg-card) !important; color: var(--text) !important;
}}
:is([data-baseweb="calendar"] *, li[role="option"] *) {{ color: var(--text) !important; }}
li[role="option"]:is(:hover, [aria-selected="true"]) {{ background-color: var(--border) !important; }}

[data-testid="stAppViewContainer"] :is(.stButton > button, [data-testid="stButtonGroup"] button, [data-testid="stPills"] button, button[data-testid^="stBaseButton-pills"]) {{
  background-color: var(--bg-card) !important; color: var(--text) !important; border: 1px solid var(--border) !important;
}}
[data-testid="stAppViewContainer"] :is([data-testid="stButtonGroup"], [data-testid="stPills"], button[data-testid^="stBaseButton-pills"]) :is(button *, p, span) {{ color: var(--text) !important; }}
[data-testid="stAppViewContainer"] :is(.stButton > button, [data-testid="stButtonGroup"] button, [data-testid="stPills"] button, button[data-testid^="stBaseButton-pills"]):hover {{
  border-color: var(--accent) !important;
}}
[data-testid="stAppViewContainer"] :is([data-testid="stButtonGroup"] button[aria-pressed="true"], [data-testid="stPills"] button[aria-pressed="true"], button[data-testid="stBaseButton-pillsActive"]) {{
  background-color: #2B4BC7 !important; border-color: var(--accent) !important; color: #FFF !important;
}}
[data-testid="stAppViewContainer"] :is([data-testid="stButtonGroup"] button[aria-pressed="true"], [data-testid="stPills"] button[aria-pressed="true"], button[data-testid="stBaseButton-pillsActive"]) * {{ color: #FFF !important; }}
.stButton > button:disabled {{ opacity: 0.45 !important; }}

/* Kartu peluang & chip */
.kartu {{
  background: var(--bg-card); border: 1px solid var(--border); border-radius: 12px;
  padding: 18px 22px; margin-bottom: 14px; min-height: 185px;
  display: flex; flex-direction: column; justify-content: space-between;
}}
.kartu .judul {{ font-size: 1.05rem; font-weight: 600; line-height: 1.4; margin: 10px 0 6px; color: var(--text); }}
.kartu .meta {{ font-size: .86rem; color: var(--muted); line-height: 1.6; }}
.kartu .skor {{ font-size: .82rem; color: var(--muted); margin-top: 6px; }}
.kartu a {{ font-size: .88rem; font-weight: 600; color: var(--accent); text-decoration: none; }}
.kartu a:hover {{ text-decoration: underline; }}
.chip {{ display: inline-block; font-size: .74rem; font-weight: 600; padding: 3px 10px; border-radius: 999px; margin: 0 6px 4px 0; }}
.c-jenis {{ background: var(--c-jenis-bg); color: var(--c-jenis-fg); }}
.c-hijau {{ background: var(--c-hijau-bg); color: var(--c-hijau-fg); }}
.c-abu {{ background: var(--c-abu-bg); color: var(--c-abu-fg); }}
.c-kuning {{ background: var(--c-kun-bg); color: var(--c-kun-fg); }}
.c-bidang {{ background: var(--c-bid-bg); color: var(--c-bid-fg); }}
.c-dup {{ background: var(--c-dup-bg); color: var(--c-dup-fg); }}
</style>""", unsafe_allow_html=True)

df = tambah_status(df_raw, acuan)
kunci = path.name + hashlib.md5((df["judul"] + df["teks"]).str.cat().encode()).hexdigest()
engine = _bangun_engine(kunci, df.to_dict("records"))

with st.sidebar:
    st.divider()
    s = engine.statistik()
    st.caption(f"Dataset: {path.name}  \n{s['dokumen']} dokumen, {s['kosakata']} kata unik  \nStemming: {s['stemming']}")


# --------------------------------------------------------------- helpers
def hitung_izin(bidang_pilih: list[str], jenis: list[str]) -> set[int]:
    m = df["jenis"].isin(jenis)
    if bidang_pilih:
        m &= df["bidang"].apply(lambda b: any(x in bidang_pilih for x in b))
    if status_pilih != "Semua (termasuk yang sudah lewat)":
        if status_pilih == "Masih dibuka":
            ok = df["status"] == "Masih dibuka"
        elif rentang and len(rentang) == 2:
            a, b = pd.Timestamp(rentang[0]), pd.Timestamp(rentang[1])
            ok = (df["tenggat"] >= a) & (df["tenggat"] <= b) & ~df["tutup"]
        else:
            ok = pd.Series(True, index=df.index)
        if sertakan_unknown:
            ok |= df["status"] == "Belum diketahui"
        m &= ok
    return set(df.index[m])


def urut_tenggat(idxs: list[int]) -> list[int]:
    rank = {"Masih dibuka": 0, "Belum diketahui": 1, "Lewat": 2, "Ditutup": 2}
    return sorted(idxs, key=lambda i: (rank[df.at[i, "status"]],
                                       df.at[i, "tenggat"] if pd.notna(df.at[i, "tenggat"]) else pd.Timestamp.max))


def kartu(i: int, skor: float | None = None, cocok: list[str] | None = None) -> None:
    r = df.loc[i]
    st_ = r["status"]
    if st_ == "Masih dibuka":
        n = int(r["sisa_hari"])
        status_html = f'<span class="chip c-hijau">Masih dibuka, {"hari ini" if n == 0 else f"{n} hari lagi"}</span>'
    elif st_ == "Belum diketahui":
        status_html = '<span class="chip c-kuning">Tenggat belum diketahui</span>'
    else:
        status_html = f'<span class="chip c-abu">{esc(st_)}</span>'

    chips = (f'<span class="chip c-jenis">{esc(JENIS_LABEL.get(r["jenis"], r["jenis"]))}</span>{status_html}'
             + "".join(f'<span class="chip c-bidang">{esc(b)}</span>' for b in r["bidang"] if b != UMUM)
             + (f'<span class="chip c-dup">Duplikat dari {esc(r["duplikat_dari"])}</span>' if r["duplikat_dari"] else ""))

    meta = [f"{lbl}: {esc(r[col])}" for lbl, col in [("Penyelenggara", "penyelenggara"), ("Tenggat", "tenggat_ket"), ("Sumber", "sumber")] if r[col]]
    skor_html = f'<div class="skor">Skor {skor:.3f} &middot; kata cocok: {esc(", ".join(cocok or []))}</div>' if skor is not None else ""
    url = str(r["url"])
    link = f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">Buka sumber</a>' if url.startswith(("http://", "https://")) else ""

    st.markdown(
        f'<div class="kartu"><div><div>{chips}</div><div class="judul">{esc(r["judul"])}</div>'
        f'<div class="meta">{" &middot; ".join(meta)}</div>{skor_html}</div>'
        f'<div style="margin-top:10px">{link}</div></div>',
        unsafe_allow_html=True,
    )


def tampilkan_berhalaman(daftar: list[tuple[int, float | None, list[str] | None]], prefix: str) -> None:
    if not daftar:
        return
    sig_key, page_key, jump_key = f"{prefix}_sig", f"{prefix}_page", f"{prefix}_jump"
    sig = tuple(x[0] for x in daftar)
    if st.session_state.get(sig_key) != sig:
        st.session_state[sig_key] = sig
        st.session_state[page_key] = 1

    total_item = len(daftar)
    total_hal = max(1, math.ceil(total_item / PER_HALAMAN))
    hal = max(1, min(st.session_state.get(page_key, 1), total_hal))
    st.session_state[page_key] = st.session_state[jump_key] = hal

    mulai = (hal - 1) * PER_HALAMAN
    potongan = daftar[mulai : mulai + PER_HALAMAN]
    for idx in range(0, len(potongan), 2):
        kol = st.columns(2, gap="medium")
        with kol[0]:
            kartu(*potongan[idx])
        if idx + 1 < len(potongan):
            with kol[1]:
                kartu(*potongan[idx + 1])

    st.divider()
    c_prev, c_info, c_jump, c_next = st.columns([1.2, 2.4, 1.3, 1.2], vertical_alignment="center")
    c_prev.button("← Sebelumnya", key=f"{prefix}_prev", disabled=hal <= 1, width="stretch",
                  on_click=lambda: st.session_state.update({page_key: hal - 1}))
    c_info.markdown(f"<div style='text-align:center;font-size:.9rem;color:var(--muted);'>Halaman <b>{hal}</b> dari <b>{total_hal}</b> "
                    f"(menampilkan {mulai + 1}–{mulai + len(potongan)} dari {total_item} hasil)</div>", unsafe_allow_html=True)
    c_jump.selectbox("Pilih halaman", range(1, total_hal + 1), format_func=lambda x: f"Halaman {x}",
                     label_visibility="collapsed", key=jump_key,
                     on_change=lambda: st.session_state.update({page_key: st.session_state[jump_key]}))
    c_next.button("Berikutnya →", key=f"{prefix}_next", disabled=hal >= total_hal, width="stretch",
                  on_click=lambda: st.session_state.update({page_key: hal + 1}))


# ------------------------------------------------------------------ tabs
tab_cari, tab_ringkas, tab_banding, tab_rekom = st.tabs(
    ["Pencarian", "Ringkasan data", "Bandingkan model", "Rekomendasi untuk saya"]
)
cnt_bidang = {b: int(df["bidang"].apply(lambda x, b=b: b in x).sum()) for b in SEMUA_BIDANG}
warna_grafik = "#6B8AFF" if dark_mode else "#2B4BC7"

with tab_cari:
    st.title("Cari Peluang Kampus")
    st.caption("Beasiswa, lomba, dan magang untuk mahasiswa Sistem Informasi, dari berbagai sumber dalam satu tempat.")

    st.session_state.setdefault("q", "")
    st.text_input("Kata kunci pencarian", key="q", label_visibility="collapsed",
                  placeholder="Contoh: magang data science, beasiswa S2 luar negeri, lomba CTF")
    for kol, ex in zip(st.columns(len(CONTOH_QUERY)), CONTOH_QUERY):
        kol.button(ex, key=f"ex_{ex}", width="stretch", on_click=lambda v=ex: st.session_state.update(q=v))

    bidang_pilih = st.pills("Bidang peminatan", SEMUA_BIDANG, selection_mode="multi",
                            format_func=lambda b: f"{b} ({cnt_bidang[b]})", key="bidang_cari") or []
    urut = st.radio("Urutkan", ["Relevansi", "Tenggat terdekat"], horizontal=True)

    izin = hitung_izin(bidang_pilih, jenis_pilih)
    q = st.session_state["q"].strip()

    if q:
        h = engine.cari(q, model=model, izin=izin, koreksi=koreksi)
        for asal, saran in h.info["saran_ejaan"]:
            st.info(f"Menampilkan hasil untuk **{saran}** (bukan *{asal}*)." if h.info["koreksi_diterapkan"]
                    else f"Maksud Anda **{saran}**? Aktifkan koreksi ejaan di sidebar.")
        for pola, exp in h.info["wildcard"].items():
            st.caption(f"Wildcard `{pola}` diperluas menjadi: {', '.join(exp) or '(tidak ada kata cocok)'}")
        hasil = h.hasil
        if urut == "Tenggat terdekat":
            peta = {x["idx"]: x for x in hasil}
            hasil = [peta[i] for i in urut_tenggat(list(peta))]
        daftar = [(x["idx"], x["skor"], x["cocok"]) for x in hasil]
    else:
        daftar = [(i, None, None) for i in urut_tenggat(sorted(izin))]
        st.caption("Belum ada kata kunci: menampilkan semua peluang sesuai filter, tenggat terdekat dulu.")

    m1, m2, m3 = st.columns(3)
    m1.metric("Hasil ditemukan", len(daftar))
    m2.metric("Masih dibuka", sum(df.at[x[0], "status"] == "Masih dibuka" for x in daftar))
    m3.metric("Model", model_label)

    if not daftar:
        st.warning("Tidak ada hasil. Coba longgarkan filter bidang atau tenggat, atau ganti kata kunci.")
    else:
        tampilkan_berhalaman(daftar, prefix="cari")

with tab_ringkas:
    st.subheader("Ringkasan dataset")
    lengkap = ((df["jenis"] != "") & (df["penyelenggara"] != "") & (df["tenggat"].notna() | df["tutup"])).mean()
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total dokumen", len(df))
    k2.metric("Jumlah sumber", df["sumber"].replace("", pd.NA).nunique())
    k3.metric("Masih dibuka (kesegaran)", f"{(df['status'] == 'Masih dibuka').mean():.0%}")
    k4.metric("Atribut lengkap", f"{lengkap:.0%}")

    akses = pd.to_datetime(df["tanggal_akses"], errors="coerce").max()
    st.caption(f"Tanggal pengambilan terakhir: {akses.date() if pd.notna(akses) else 'tidak diketahui'}. Tanggal acuan: {acuan}.")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Per jenis**")
        st.bar_chart(df["jenis"].map(lambda j: JENIS_LABEL.get(j, j)).value_counts(), horizontal=True, color=warna_grafik)
        st.markdown("**Per status tenggat**")
        st.bar_chart(df["status"].value_counts(), horizontal=True, color=warna_grafik)
    with c2:
        st.markdown("**Per bidang** (satu dokumen bisa punya lebih dari satu bidang)")
        st.bar_chart(pd.Series(cnt_bidang), horizontal=True, color=warna_grafik)
        st.markdown("**Per sumber**")
        st.bar_chart(df["sumber"].value_counts(), horizontal=True, color=warna_grafik)

    st.markdown("**Seluruh dokumen**")
    tampil = df[["id", "jenis", "judul", "penyelenggara", "tenggat", "status", "bidang", "url"]].copy()
    tampil["bidang"] = tampil["bidang"].apply(", ".join)
    st.dataframe(tampil, hide_index=True, width="stretch",
                 column_config={"url": st.column_config.LinkColumn("Sumber", display_text="Buka"),
                                "tenggat": st.column_config.DateColumn("Tenggat", format="DD MMM YYYY")})

with tab_banding:
    st.subheader("Bandingkan TF-IDF dan BM25")
    st.caption("Query yang sama dijalankan di dua model dengan filter yang sedang aktif. Berguna untuk demo dan analisis.")
    qb = st.text_input("Query", value=st.session_state.get("q", "") or "magang data science", key="q_banding")
    izin_b = hitung_izin(st.session_state.get("bidang_cari") or [], jenis_pilih)
    hb = {m: engine.cari(qb, model=m, izin=izin_b, koreksi=koreksi) for m in ("bm25", "tfidf")}

    for kol, m, judul in zip(st.columns(2), ("bm25", "tfidf"), ("BM25", "TF-IDF (VSM)")):
        with kol:
            st.markdown(f"**{judul}**")
            st.dataframe(pd.DataFrame([
                {"Peringkat": n, "ID": df.at[x["idx"], "id"], "Judul": df.at[x["idx"], "judul"], "Skor": round(x["skor"], 3)}
                for n, x in enumerate(hb[m].hasil[:10], 1)
            ]), hide_index=True, width="stretch")

    a5, b5 = ({x["idx"] for x in hb[m].hasil[:5]} for m in ("bm25", "tfidf"))
    st.caption(f"Irisan 5 teratas: {len(a5 & b5)} dokumen yang sama. Skor kedua model tidak sebanding (skala berbeda), yang dibandingkan adalah urutannya.")

with tab_rekom:
    st.subheader("Rekomendasi berdasarkan profil minat")
    st.caption("Pilih bidang dan kata kunci minat. Sistem mencocokkannya ke pengumuman yang masih relevan.")
    r1, r2 = st.columns(2)
    bidang_minat = r1.multiselect("Bidang minat", [b for b in SEMUA_BIDANG if b != UMUM])
    jenjang = r2.selectbox("Jenjang", ["Semua", "S1", "S2", "S3"])
    kata_minat = st.text_input("Kata kunci minat (opsional)", placeholder="contoh: python, analisis data, cloud")
    hanya_aktif = st.checkbox("Hanya yang masih dibuka", value=True)

    m = df["jenis"].isin(jenis_pilih)
    if bidang_minat:
        m &= df["bidang"].apply(lambda b: any(x in bidang_minat for x in b))
    if hanya_aktif:
        m &= df["status"].isin(["Masih dibuka", "Belum diketahui"])
    izin_r = set(df.index[m])

    q_profil = " ".join(x for x in [kata_minat, "" if jenjang == "Semua" else jenjang.lower()] if x).strip()
    rek = ([(x["idx"], x["skor"], x["cocok"]) for x in engine.cari(q_profil, model="bm25", izin=izin_r, koreksi=koreksi).hasil]
           if q_profil else [(i, None, None) for i in urut_tenggat(sorted(izin_r))])

    if not rek:
        st.warning("Belum ada peluang yang cocok dengan profil ini. Coba tambah bidang, ubah kata kunci, atau matikan 'Hanya yang masih dibuka'.")
    else:
        tampilkan_berhalaman(rek, prefix="rekom")
