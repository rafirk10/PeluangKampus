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
STATUS_DEFAULT = 1  # 0 = Semua, 1 = Masih dibuka
PER_HALAMAN = 10    # 5 baris x 2 kolom per halaman
CONTOH_QUERY = ["magang data science", "lomba keamanan siber", "beasswa s3 hongkong",
                "intern*", "hackathon"]
JENIS_LABEL = {"beasiswa": "Beasiswa", "lomba": "Lomba", "magang": "Magang"}

st.set_page_config(page_title="Cari Peluang Kampus", page_icon=None, layout="wide")

st.markdown(
    """
<style>
.kartu{
  background:#fff;
  border:1px solid #DDE2EC;
  border-radius:12px;
  padding:18px 22px;
  margin:0 0 14px 0;
  min-height:185px;
  display:flex;
  flex-direction:column;
  justify-content:space-between;
}
.kartu .judul{font-size:1.05rem;font-weight:600;line-height:1.4;margin:10px 0 6px 0;color:#1F2430}
.kartu .meta{font-size:.86rem;color:#4A5266;line-height:1.6}
.kartu .skor{font-size:.82rem;color:#4A5266;margin-top:6px}
.kartu a{font-size:.88rem;font-weight:600;color:#2B4BC7;text-decoration:none}
.kartu a:hover{text-decoration:underline}
.chip{display:inline-block;font-size:.74rem;font-weight:600;padding:3px 10px;border-radius:999px;margin:0 6px 4px 0}
.c-jenis{background:#E3E9FF;color:#1B3399}
.c-hijau{background:#DDF3EA;color:#0A5A43}
.c-abu{background:#E8EBF1;color:#3B4358}
.c-kuning{background:#FFF0CF;color:#6B4500}
.c-bidang{background:#EEE7FB;color:#4A2A9B}
.c-dup{background:#FDE4E1;color:#8A1F11}
</style>
""",
    unsafe_allow_html=True,
)


# ------------------------------------------------------------------ data
@st.cache_data(show_spinner=False)
def _muat_default(path: str, mtime: float) -> pd.DataFrame:
    return muat_dataset(path)


@st.cache_resource(show_spinner=False)
def _bangun_engine(kunci: str, _docs: list[dict]) -> SearchEngine:
    return SearchEngine(_docs)


def esc(x) -> str:
    return html.escape(str(x), quote=True)


# --------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Pengaturan")
    path = DATA_DEFAULT if DATA_DEFAULT.exists() else DATA_SAMPLE
    df_raw = _muat_default(str(path), path.stat().st_mtime)
    nama_data = path.name

    acuan = st.date_input("Tanggal acuan (hari ini)", value=date.today(),
                          help="Status tenggat dihitung terhadap tanggal ini.")
    model_label = st.radio("Model ranking", ["BM25", "TF-IDF (VSM)"], index=0)
    model = "bm25" if model_label == "BM25" else "tfidf"
    koreksi = st.checkbox("Koreksi ejaan otomatis", value=True)

    st.subheader("Filter")
    jenis_pilih = st.multiselect("Jenis peluang", list(JENIS_LABEL), default=list(JENIS_LABEL),
                                 format_func=lambda j: JENIS_LABEL[j])
    status_pilih = st.radio(
        "Tenggat",
        ["Semua (termasuk yang sudah lewat)", "Masih dibuka", "Rentang tenggat"],
        index=STATUS_DEFAULT,
    )
    rentang = None
    if status_pilih == "Rentang tenggat":
        rentang = st.date_input("Dari - sampai", value=(acuan, acuan + timedelta(days=60)))
    sertakan_unknown = st.checkbox("Sertakan yang tenggatnya belum diketahui", value=True,
                                   disabled=status_pilih.startswith("Semua"))

df = tambah_status(df_raw, acuan)
docs = df.to_dict("records")
kunci = nama_data + hashlib.md5((df["judul"] + df["teks"]).str.cat().encode()).hexdigest()
engine = _bangun_engine(kunci, docs)

with st.sidebar:
    st.divider()
    s = engine.statistik()
    st.caption(f"Dataset: {nama_data}  \n{s['dokumen']} dokumen, {s['kosakata']} kata unik  \n"
               f"Stemming: {s['stemming']}")


# --------------------------------------------------------------- filter
def hitung_izin(bidang_pilih: list[str], jenis: list[str]) -> set[int]:
    m = df["jenis"].isin(jenis)
    if bidang_pilih:
        m &= df["bidang"].apply(lambda b: any(x in bidang_pilih for x in b))
    if status_pilih == "Masih dibuka":
        ok = df["status"] == "Masih dibuka"
        if sertakan_unknown:
            ok |= df["status"] == "Belum diketahui"
        m &= ok
    elif status_pilih == "Rentang tenggat" and rentang and len(rentang) == 2:
        a, b = pd.Timestamp(rentang[0]), pd.Timestamp(rentang[1])
        ok = (df["tenggat"] >= a) & (df["tenggat"] <= b) & ~df["tutup"]
        if sertakan_unknown:
            ok |= df["status"] == "Belum diketahui"
        m &= ok
    return set(df.index[m])


# ---------------------------------------------------------------- kartu
def kartu(i: int, skor: float | None = None, cocok: list[str] | None = None) -> None:
    r = df.loc[i]
    st_ = r["status"]
    if st_ == "Masih dibuka":
        n = int(r["sisa_hari"])
        sisa = "hari ini" if n == 0 else f"{n} hari lagi"
        status_html = f'<span class="chip c-hijau">Masih dibuka, {esc(sisa)}</span>'
    elif st_ == "Belum diketahui":
        status_html = '<span class="chip c-kuning">Tenggat belum diketahui</span>'
    else:
        status_html = f'<span class="chip c-abu">{esc(st_)}</span>'

    chips = f'<span class="chip c-jenis">{esc(JENIS_LABEL.get(r["jenis"], r["jenis"]))}</span>' + status_html
    chips += "".join(f'<span class="chip c-bidang">{esc(b)}</span>' for b in r["bidang"] if b != UMUM)
    if r["duplikat_dari"]:
        chips += f'<span class="chip c-dup">Duplikat dari {esc(r["duplikat_dari"])}</span>'

    meta = []
    if r["penyelenggara"]:
        meta.append(f"Penyelenggara: {esc(r['penyelenggara'])}")
    if r["tenggat_ket"]:
        meta.append(f"Tenggat: {esc(r['tenggat_ket'])}")
    if r["sumber"]:
        meta.append(f"Sumber: {esc(r['sumber'])}")
    skor_html = ""
    if skor is not None:
        skor_html = f'<div class="skor">Skor {skor:.3f} &middot; kata cocok: {esc(", ".join(cocok or []))}</div>'
    url = str(r["url"])
    link = (f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">Buka sumber</a>'
            if url.startswith(("http://", "https://")) else "")
    st.markdown(
        f'<div class="kartu">'
        f'<div><div>{chips}</div><div class="judul">{esc(r["judul"])}</div>'
        f'<div class="meta">{" &middot; ".join(meta)}</div>{skor_html}</div>'
        f'<div style="margin-top:10px">{link}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def tampilkan_berhalaman(
    daftar: list[tuple[int, float | None, list[str] | None]],
    prefix: str,
    filter_sig: tuple,
    per_halaman: int = PER_HALAMAN,
) -> None:
    """Menampilkan kartu dalam 2 kolom bersampingan beserta navigasi halaman di bawah."""
    if not daftar:
        return

    sig_key = f"{prefix}_last_sig"
    page_key = f"{prefix}_page"
    jump_key = f"{prefix}_jump"

    if st.session_state.get(sig_key) != filter_sig:
        st.session_state[sig_key] = filter_sig
        st.session_state[page_key] = 1

    total_item = len(daftar)
    total_hal = max(1, math.ceil(total_item / per_halaman))
    hal = max(1, min(st.session_state.get(page_key, 1), total_hal))
    st.session_state[page_key] = hal
    st.session_state[jump_key] = hal

    mulai = (hal - 1) * per_halaman
    akhir = min(mulai + per_halaman, total_item)
    potongan = daftar[mulai:akhir]

    for idx in range(0, len(potongan), 2):
        kol1, kol2 = st.columns(2, gap="medium")
        with kol1:
            kartu(*potongan[idx])
        if idx + 1 < len(potongan):
            with kol2:
                kartu(*potongan[idx + 1])

    st.divider()
    c_prev, c_info, c_jump, c_next = st.columns([1.2, 2.4, 1.3, 1.2], vertical_alignment="center")
    with c_prev:
        st.button(
            "← Sebelumnya",
            key=f"{prefix}_prev",
            disabled=(hal <= 1),
            width="stretch",
            on_click=lambda: st.session_state.update({page_key: hal - 1}),
        )
    with c_info:
        st.markdown(
            f"<div style='text-align:center;font-size:.9rem;color:#4A5266;'>"
            f"Halaman <b>{hal}</b> dari <b>{total_hal}</b> "
            f"(menampilkan {mulai + 1}–{akhir} dari {total_item} hasil)</div>",
            unsafe_allow_html=True,
        )
    with c_jump:
        st.selectbox(
            "Pilih halaman",
            options=list(range(1, total_hal + 1)),
            format_func=lambda x: f"Halaman {x}",
            label_visibility="collapsed",
            key=jump_key,
            on_change=lambda: st.session_state.update({page_key: st.session_state[jump_key]}),
        )
    with c_next:
        st.button(
            "Berikutnya →",
            key=f"{prefix}_next",
            disabled=(hal >= total_hal),
            width="stretch",
            on_click=lambda: st.session_state.update({page_key: hal + 1}),
        )


def urut_tenggat(idxs: list[int]) -> list[int]:
    """Yang masih dibuka dulu (tenggat terdekat), lalu belum diketahui, lalu yang lewat."""
    rank = {"Masih dibuka": 0, "Belum diketahui": 1, "Lewat": 2, "Ditutup": 2}
    return sorted(idxs, key=lambda i: (rank[df.at[i, "status"]],
                                       df.at[i, "tenggat"] if pd.notna(df.at[i, "tenggat"]) else pd.Timestamp.max))


# ------------------------------------------------------------------ tabs
tab_cari, tab_ringkas, tab_banding, tab_rekom = st.tabs(
    ["Pencarian", "Ringkasan data", "Bandingkan model", "Rekomendasi untuk saya"]
)

cnt_bidang = {b: int(df["bidang"].apply(lambda x, b=b: b in x).sum()) for b in SEMUA_BIDANG}

with tab_cari:
    st.title("Cari Peluang Kampus")
    st.caption("Beasiswa, lomba, dan magang untuk mahasiswa Sistem Informasi, dari berbagai sumber dalam satu tempat.")

    if "q" not in st.session_state:
        st.session_state["q"] = ""
    st.text_input("Kata kunci pencarian", key="q", label_visibility="collapsed",
                  placeholder="Contoh: magang data science, beasiswa S2 luar negeri, lomba CTF")
    kolom_contoh = st.columns(len(CONTOH_QUERY))
    for kol, ex in zip(kolom_contoh, CONTOH_QUERY):
        kol.button(ex, key=f"ex_{ex}", width="stretch",
                   on_click=lambda v=ex: st.session_state.update(q=v))

    bidang_pilih = st.pills("Bidang peminatan", SEMUA_BIDANG, selection_mode="multi",
                            format_func=lambda b: f"{b} ({cnt_bidang[b]})", key="bidang_cari") or []
    urut = st.radio("Urutkan", ["Relevansi", "Tenggat terdekat"], horizontal=True)

    izin = hitung_izin(bidang_pilih, jenis_pilih)
    q = st.session_state["q"].strip()

    if q:
        h = engine.cari(q, model=model, izin=izin, koreksi=koreksi)
        info = h.info
        for asal, saran in info["saran_ejaan"]:
            if info["koreksi_diterapkan"]:
                st.info(f"Menampilkan hasil untuk **{saran}** (bukan *{asal}*).")
            else:
                st.info(f"Maksud Anda **{saran}**? Aktifkan koreksi ejaan di sidebar.")
        for pola, exp in info["wildcard"].items():
            st.caption(f"Wildcard `{pola}` diperluas menjadi: {', '.join(exp) if exp else '(tidak ada kata cocok)'}")
        hasil = h.hasil
        if urut == "Tenggat terdekat":
            peta = {x["idx"]: x for x in hasil}
            hasil = [peta[i] for i in urut_tenggat(list(peta))]
        total, aktif = len(hasil), sum(df.at[x["idx"], "status"] == "Masih dibuka" for x in hasil)
        daftar = [(x["idx"], x["skor"], x["cocok"]) for x in hasil]
    else:
        idxs = urut_tenggat(sorted(izin))
        total, aktif = len(idxs), sum(df.at[i, "status"] == "Masih dibuka" for i in idxs)
        daftar = [(i, None, None) for i in idxs]
        st.caption("Belum ada kata kunci: menampilkan semua peluang sesuai filter, tenggat terdekat dulu.")

    m1, m2, m3 = st.columns(3)
    m1.metric("Hasil ditemukan", total)
    m2.metric("Masih dibuka", aktif)
    m3.metric("Model", model_label)

    if not daftar:
        st.warning("Tidak ada hasil. Coba longgarkan filter bidang atau tenggat, atau ganti kata kunci.")
    else:
        sig_cari = (
            q.lower(),
            model,
            koreksi,
            tuple(sorted(jenis_pilih)),
            status_pilih,
            str(rentang),
            sertakan_unknown,
            tuple(sorted(bidang_pilih)),
            urut,
            str(acuan),
        )
        tampilkan_berhalaman(daftar, prefix="cari", filter_sig=sig_cari)

with tab_ringkas:
    st.subheader("Ringkasan dataset")
    lengkap = ((df["jenis"] != "") & (df["penyelenggara"] != "") & (df["tenggat"].notna() | df["tutup"])).mean()
    segar = (df["status"] == "Masih dibuka").mean()
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total dokumen", len(df))
    k2.metric("Jumlah sumber", df["sumber"].replace("", pd.NA).nunique())
    k3.metric("Masih dibuka (kesegaran)", f"{segar:.0%}")
    k4.metric("Atribut lengkap", f"{lengkap:.0%}")
    akses = pd.to_datetime(df["tanggal_akses"], errors="coerce").max()
    st.caption(f"Tanggal pengambilan terakhir: {akses.date() if pd.notna(akses) else 'tidak diketahui'}. "
               f"Tanggal acuan: {acuan}.")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Per jenis**")
        st.bar_chart(df["jenis"].map(lambda j: JENIS_LABEL.get(j, j)).value_counts(),
                     horizontal=True, color="#2B4BC7")
        st.markdown("**Per status tenggat**")
        st.bar_chart(df["status"].value_counts(), horizontal=True, color="#2B4BC7")
    with c2:
        st.markdown("**Per bidang** (satu dokumen bisa punya lebih dari satu bidang)")
        st.bar_chart(pd.Series(cnt_bidang), horizontal=True, color="#2B4BC7")
        st.markdown("**Per sumber**")
        st.bar_chart(df["sumber"].value_counts(), horizontal=True, color="#2B4BC7")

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

    def tabel(m: str) -> pd.DataFrame:
        return pd.DataFrame(
            [{"Peringkat": n, "ID": df.at[x["idx"], "id"], "Judul": df.at[x["idx"], "judul"], "Skor": round(x["skor"], 3)}
             for n, x in enumerate(hb[m].hasil[:10], 1)]
        )

    ca, cb = st.columns(2)
    with ca:
        st.markdown("**BM25**")
        st.dataframe(tabel("bm25"), hide_index=True, width="stretch")
    with cb:
        st.markdown("**TF-IDF (VSM)**")
        st.dataframe(tabel("tfidf"), hide_index=True, width="stretch")
    a5 = {x["idx"] for x in hb["bm25"].hasil[:5]}
    b5 = {x["idx"] for x in hb["tfidf"].hasil[:5]}
    st.caption(f"Irisan 5 teratas: {len(a5 & b5)} dokumen yang sama. Skor kedua model tidak sebanding "
               "(skala berbeda), yang dibandingkan adalah urutannya.")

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
    query_profil = " ".join(x for x in [kata_minat, "" if jenjang == "Semua" else jenjang.lower()] if x).strip()
    if query_profil:
        rek = [(x["idx"], x["skor"], x["cocok"]) for x in
               engine.cari(query_profil, model="bm25", izin=izin_r, koreksi=koreksi).hasil]
    else:
        rek = [(i, None, None) for i in urut_tenggat(sorted(izin_r))]
    if not rek:
        st.warning("Belum ada peluang yang cocok dengan profil ini. Coba tambah bidang, ubah kata kunci, "
                   "atau matikan 'Hanya yang masih dibuka'.")
    else:
        sig_rekom = (
            tuple(sorted(jenis_pilih)),
            tuple(sorted(bidang_minat)),
            jenjang,
            kata_minat.strip().lower(),
            hanya_aktif,
            koreksi,
            str(acuan),
        )
        tampilkan_berhalaman(rek, prefix="rekom", filter_sig=sig_rekom)