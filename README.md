# Dashboard Pencarian Peluang Kampus (Beasiswa, Lomba, Magang)

Mesin pencari dan dashboard Streamlit untuk mahasiswa Sistem Informasi.
Tugas Project Temu Kembali Informasi, Topik 5.

## Cara menjalankan

```bash
pip install -r requirements.txt
streamlit run app.py
```

Tes: `python -m unittest -v`

Aplikasi memuat `data/dataset.jsonl` (keluaran crawler) bila ada, jika tidak memakai
`data/sample_dataset.csv` (16 sampel Lampiran A). File lain juga bisa diunggah dari sidebar.

## Fitur

- **Pencarian** dengan inverted index buatan sendiri (judul dan isi sebagai dua field, judul dibobot 2x),
  dua model ranking: TF-IDF (cosine) dan BM25 (k1 = 1.5, b = 0.75).
- **Tolerant retrieval:** koreksi ejaan (indeks k-gram bigram + jarak Levenshtein) dan wildcard (`intern*`).
- **Filter:** jenis, bidang peminatan, dan tenggat (masih dibuka / rentang tanggal). Filter diterapkan
  pada kandidat sebelum diurutkan.
- **Bidang peminatan** (`bidang.py`): Machine Learning & AI, Data & Analitik, Jaringan & Infrastruktur,
  Keamanan Siber, Software & Web, UI/UX & Desain, Bisnis & Manajemen SI, dan Umum. Dilabeli otomatis
  lewat aturan kata kunci; satu dokumen bisa punya beberapa bidang. Edit kamus `BIDANG` untuk mengubahnya.
- **Ringkasan data:** jumlah dokumen dan sumber, kesegaran data, kelengkapan atribut, sebaran per jenis/bidang/status/sumber.
- **Bandingkan model:** query yang sama di TF-IDF dan BM25, berdampingan.
- **Rekomendasi:** pencocokan profil minat (bidang, jenjang, kata kunci) ke peluang yang masih dibuka.

## Skema dataset (keluaran crawler)

`id, jenis, judul, penyelenggara, tenggat, tenggat_ket, tutup, tanggal_posting, teks, url, sumber, tanggal_akses, duplikat_dari`

- `tenggat` format `YYYY-MM-DD` (tenggat pendaftaran); `tenggat_ket` teks aslinya.
- `tutup` = `true` bila sudah ditutup tetapi tanggalnya tidak diketahui.
- Kolom `bidang` opsional (dipisah `|`); bila tidak ada, dihitung dari judul + teks.
- Pada `sample_dataset.csv`, kolom `teks` hanya berisi judul dan metadata. Crawler akan mengisi teks lengkap.

## Catatan

- Tanggal acuan default hari ini; status tenggat dihitung terhadap tanggal itu.
- Default filter tenggat "Semua" supaya sampel yang hampir semua sudah lewat tetap tampil.
  Ubah `STATUS_DEFAULT = 1` di `app.py` bila dataset sudah segar.
- Isi dokumen dari web dianggap tidak tepercaya: semua teks di-escape sebelum ditampilkan.
