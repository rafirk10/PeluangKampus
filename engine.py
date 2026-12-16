"""pre-processing, inverted index, TF-IDF, BM25, tolerant retrieval.
Sastrawi dipakai untuk stemming dan stopword bahasa Indonesia.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache

from kamus import (
    KAMUS_TYPO,
    KOSAKATA_VALID,
    STOP_DOMAIN,
    normalisasi_token,
    terapkan_frasa,
)

try:  # stemming + stopword bahasa Indonesia
    from Sastrawi.Stemmer.StemmerFactory import StemmerFactory
    from Sastrawi.StopWordRemover.StopWordRemoverFactory import StopWordRemoverFactory

    _STEMMER = StemmerFactory().create_stemmer()
    _STOP_SASTRAWI: set[str] = set(StopWordRemoverFactory().get_stop_words())
    SASTRAWI_AKTIF = True
except Exception:  # pragma: no cover - fallback bila Sastrawi tidak ada
    _STEMMER = None
    _STOP_SASTRAWI = set()
    SASTRAWI_AKTIF = False

STOPWORDS: set[str] = _STOP_SASTRAWI | STOP_DOMAIN

_URL = re.compile(r"https?://\S+|www\.\S+")
_TOKEN_DOC = re.compile(r"[a-z0-9]+")
_TOKEN_QUERY = re.compile(r"[a-z0-9*]+")


def _bersihkan(teks: str) -> str:
    bersih = _URL.sub(" ", (teks or "").lower())
    return terapkan_frasa(bersih)


@lru_cache(maxsize=50_000)
def _stem(kata: str) -> str:
    if _STEMMER is None or any(c.isdigit() for c in kata) or len(kata) < 4:
        return kata
    return _STEMMER.stem(kata)


_stem_kata = _stem  # alias kompatibilitas


def tokenisasi(teks: str) -> list[str]:
    """Case folding, hapus URL, normalisasi frasa, dan tokenisasi regex."""
    return _TOKEN_DOC.findall(_bersihkan(teks))


def proses_token(tokens: list[str], hapus_stopword: bool = True) -> list[str]:
    """Normalisasi istilah, buang stopword, lalu stemming."""
    tokens_norm = [normalisasi_token(t) for t in tokens]
    if hapus_stopword:
        filtered = [t for t in tokens_norm if t not in STOPWORDS]
        if not filtered:
            filtered = [t for t in tokens_norm if t not in _STOP_SASTRAWI]
    else:
        filtered = tokens_norm
    return [_stem(t) for t in filtered if len(t) >= 2]


def preprocess(teks: str, hapus_stopword: bool = True) -> list[str]:
    """Pipeline lengkap: pembersihan, frasa, normalisasi token, stopword, stemming."""
    return proses_token(tokenisasi(teks), hapus_stopword=hapus_stopword)


# ----------------------------------------------------------------- tolerant retrieval
def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a or not b:
        return max(len(a), len(b))
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def kgram(term: str, k: int = 2) -> set[str]:
    t = f"${term}$"
    return {t[i : i + k] for i in range(len(t) - k + 1)}


@dataclass
class HasilCari:
    hasil: list[dict]  # [{"idx", "skor", "cocok"}] urut skor menurun
    info: dict = field(default_factory=dict)


class SearchEngine:
    """Inverted index dengan dua field (judul dan teks+jenis) dan dua model ranking."""

    def __init__(self, docs: list[dict], title_boost: float = 2.0,
                 k1: float = 1.5, b: float = 0.75):
        self.docs = docs
        self.N = len(docs)
        self.title_boost = title_boost
        self.k1, self.b = k1, b

        self.postings: dict[str, dict[int, float]] = defaultdict(dict)
        self.doc_len = [0.0] * self.N
        self.raw_vocab: Counter = Counter()

        for i, d in enumerate(docs):
            judul = d.get("judul") or ""
            teks_dan_jenis = f"{d.get('teks') or ''} {d.get('jenis') or ''}"

            tf_judul = Counter(preprocess(judul))
            tf_teks = Counter(preprocess(teks_dan_jenis))
            tf = Counter()
            for t, c in tf_teks.items():
                tf[t] += c
            for t, c in tf_judul.items():
                tf[t] += c * title_boost  # judul dibobot lebih
            for t, c in tf.items():
                self.postings[t][i] = float(c)
            self.doc_len[i] = float(sum(tf.values()))
            self.raw_vocab.update(set(tokenisasi(f"{judul} {teks_dan_jenis}")))

        self.avgdl = (sum(self.doc_len) / self.N) if self.N else 0.0
        self.df = {t: len(p) for t, p in self.postings.items()}

        # bobot dan norma dokumen untuk TF-IDF (cosine)
        self.doc_norm = [0.0] * self.N
        for t, plist in self.postings.items():
            idf = self._idf_tfidf(t)
            for i, tf in plist.items():
                self.doc_norm[i] += ((1 + math.log10(tf)) * idf) ** 2
        self.doc_norm = [math.sqrt(x) for x in self.doc_norm]

        # indeks k-gram (bigram) atas kosakata korpus + kamus domain valid
        self.vocab_valid = set(self.raw_vocab) | KOSAKATA_VALID | set(KAMUS_TYPO.values())
        self.kgram_index: dict[str, set[str]] = defaultdict(set)
        for term in self.vocab_valid:
            for g in kgram(term):
                self.kgram_index[g].add(term)

    # ---------------------------------------------------------------- idf
    def _idf_tfidf(self, t: str) -> float:
        df = self.df.get(t, 0)
        return math.log10(self.N / df) if df else 0.0

    def _idf_bm25(self, t: str) -> float:
        df = self.df.get(t, 0)
        return math.log((self.N - df + 0.5) / (df + 0.5) + 1)

    # ------------------------------------------------------ tolerant retrieval
    def saran_ejaan(self, token: str) -> str | None:
        """Koreksi typo lewat kamus eksplisit, lalu k-gram + jarak Levenshtein."""
        if token in KAMUS_TYPO:
            return KAMUS_TYPO[token]
        if len(token) < 4 or any(c.isdigit() for c in token):
            return None

        maks = 1 if len(token) <= 5 else 2
        g = kgram(token)
        kandidat = Counter()
        for gram in g:
            for term in self.kgram_index.get(gram, ()):
                kandidat[term] += 1

        terbaik = None
        for term, share in kandidat.items():
            jaccard = share / (len(g) + len(kgram(term)) - share)
            if jaccard < 0.3:
                continue
            d = levenshtein(token, term)
            if d == 0 or d > maks:
                continue
            kunci = (d, -self.raw_vocab[term], -jaccard)
            if terbaik is None or kunci < terbaik[0]:
                terbaik = (kunci, term)
        return terbaik[1] if terbaik else None

    def ekspansi_wildcard(self, pola: str, batas: int = 20) -> list[str]:
        rx = re.compile("^" + ".*".join(re.escape(p) for p in pola.split("*")) + "$")
        cocok = [t for t in self.raw_vocab if rx.match(t)]
        cocok.sort(key=lambda t: -self.raw_vocab[t])
        return cocok[:batas]

    def analisis_query(self, query: str, koreksi: bool = True) -> tuple[list[str], dict]:
        raw = _TOKEN_QUERY.findall(_bersihkan(query))
        dipakai, saran, wildcard = [], [], {}
        dikenal = self.vocab_valid | STOPWORDS

        for tok in raw:
            if "*" in tok:
                exp = self.ekspansi_wildcard(tok)
                wildcard[tok] = exp
                dipakai.extend(exp)
                continue

            if tok in KAMUS_TYPO:
                s = KAMUS_TYPO[tok]
            elif tok not in dikenal:
                s = self.saran_ejaan(tok)
            else:
                s = None

            if s and s != tok:
                saran.append((tok, s))
                dipakai.append(s if koreksi else tok)
            else:
                dipakai.append(tok)

        query_dipakai = " ".join(dipakai)
        info = {
            "saran_ejaan": saran,
            "koreksi_diterapkan": bool(koreksi and saran),
            "wildcard": wildcard,
            "query_dipakai": query_dipakai,
        }
        return preprocess(query_dipakai), info

    # ----------------------------------------------------------------- ranking
    def cari(self, query: str, model: str = "bm25", izin: set[int] | None = None,
             koreksi: bool = True, top_k: int | None = None) -> HasilCari:
        """Cari dan urutkan. `izin` = himpunan indeks dokumen yang lolos filter
        (filter diterapkan pada kandidat sebelum diurutkan)."""
        terms, info = self.analisis_query(query, koreksi)
        info["terms"] = terms
        info["model"] = model
        uniq = [t for t in dict.fromkeys(terms) if t in self.postings]
        if not uniq:
            return HasilCari([], info)

        skor: dict[int, float] = defaultdict(float)
        cocok: dict[int, list[str]] = defaultdict(list)

        if model == "tfidf":
            qtf = Counter(terms)
            qw = {t: (1 + math.log10(qtf[t])) * self._idf_tfidf(t) for t in uniq}
            qnorm = math.sqrt(sum(w * w for w in qw.values())) or 1.0
            for t in uniq:
                idf = self._idf_tfidf(t)
                for i, tf in self.postings[t].items():
                    if izin is not None and i not in izin:
                        continue
                    skor[i] += qw[t] * (1 + math.log10(tf)) * idf
                    cocok[i].append(t)
            for i in skor:
                skor[i] /= (qnorm * (self.doc_norm[i] or 1.0))
        else:  # bm25
            for t in uniq:
                idf = self._idf_bm25(t)
                for i, tf in self.postings[t].items():
                    if izin is not None and i not in izin:
                        continue
                    norm = 1 - self.b + self.b * self.doc_len[i] / (self.avgdl or 1.0)
                    skor[i] += idf * tf * (self.k1 + 1) / (tf + self.k1 * norm)
                    cocok[i].append(t)

        urut = sorted(skor, key=lambda i: (-skor[i], i))
        if top_k:
            urut = urut[:top_k]
        hasil = [{"idx": i, "skor": skor[i], "cocok": cocok[i]} for i in urut]
        return HasilCari(hasil, info)

    def statistik(self) -> dict:
        return {
            "dokumen": self.N,
            "kosakata": len(self.postings),
            "rata_rata_panjang": round(self.avgdl, 1),
            "stemming": "Sastrawi" if SASTRAWI_AKTIF else "tidak aktif",
        }
