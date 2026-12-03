"""Tes dasar mesin pencari dan pelabelan bidang. Jalankan: python -m unittest -v"""
import unittest
from datetime import date

from bidang import UMUM, tag_bidang
from data import muat_dataset, tambah_status
from engine import SearchEngine, levenshtein


class TesMesin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = tambah_status(muat_dataset("data/sample_dataset.csv"), date(2026, 11, 28))
        cls.eng = SearchEngine(cls.df.to_dict("records"))

    def id_teratas(self, q, model="bm25", n=2):
        return [self.df.at[h["idx"], "id"] for h in self.eng.cari(q, model).hasil[:n]]

    def test_magang_data_science(self):
        for m in ("bm25", "tfidf"):
            self.assertEqual(set(self.id_teratas("magang data science", m)), {"M01", "M02"})

    def test_koreksi_ejaan(self):
        info = self.eng.cari("beasswa s3 hongkong").info
        self.assertIn(("beasswa", "beasiswa"), info["saran_ejaan"])
        self.assertTrue(info["koreksi_diterapkan"])

    def test_wildcard(self):
        self.assertIn("intern", self.eng.cari("intern*").info["wildcard"]["intern*"])

    def test_filter_diterapkan_sebelum_ranking(self):
        izin = {i for i in self.df.index if self.df.at[i, "jenis"] == "lomba"}
        hasil = self.eng.cari("data", izin=izin).hasil
        self.assertTrue(hasil and all(self.df.at[h["idx"], "jenis"] == "lomba" for h in hasil))

    def test_status_tenggat(self):
        s = dict(zip(self.df["id"], self.df["status"]))
        self.assertEqual(s["B03"], "Masih dibuka")
        self.assertEqual(s["L01"], "Lewat")      # 27 Nov < 28 Nov
        self.assertEqual(s["M01"], "Ditutup")

    def test_bidang(self):
        self.assertIn("Keamanan Siber", tag_bidang("hackathon keamanan siber"))
        self.assertIn("Machine Learning & AI", tag_bidang("magang bidang AI"))
        self.assertEqual(tag_bidang("beasiswa S2 luar negeri"), [UMUM])

    def test_levenshtein(self):
        self.assertEqual(levenshtein("beasswa", "beasiswa"), 1)


if __name__ == "__main__":
    unittest.main()
