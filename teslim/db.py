"""SQLite tabanlı basit stok ve hasar kaydı."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

SEMA = """
CREATE TABLE IF NOT EXISTS sevkiyat (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    irsaliye_no TEXT,
    tir_plaka TEXT,
    olusturma TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS arac (
    vin TEXT PRIMARY KEY,
    sevkiyat_id INTEGER REFERENCES sevkiyat(id),
    aciklama TEXT,
    durum TEXT NOT NULL DEFAULT 'BEKLENIYOR',  -- BEKLENIYOR | TESLIM_ALINDI | HASARLI | IRSALIYE_DISI
    teslim_zamani TEXT
);
CREATE TABLE IF NOT EXISTS hasar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vin TEXT REFERENCES arac(vin),
    aci TEXT,            -- on / arka / sol / sag / ...
    sinif TEXT,          -- cizik / gocuk / ...
    guven REAL,
    bbox TEXT,           -- json [x1,y1,x2,y2]
    foto_yolu TEXT,
    foto_sha256 TEXT,
    zaman TEXT NOT NULL,
    onay TEXT NOT NULL DEFAULT 'BEKLIYOR',  -- BEKLIYOR | ONAYLANDI | REDDEDILDI (insan kontrolü)
    panel TEXT,          -- ön tampon / sol ön kapı / ...
    boyut TEXT,          -- küçük / orta / büyük (tahmini)
    siddet TEXT,         -- hafif / orta / ağır (tahmini)
    islem TEXT,          -- önerilen onarım işlemi
    alan_orani REAL,     -- kutu / fotoğraf alanı (%)
    notlar TEXT
);
CREATE TABLE IF NOT EXISTS musteri_arac (
    vin TEXT PRIMARY KEY,
    sahip TEXT,
    aciklama TEXT,           -- model / donanım / motor
    renk TEXT,
    satis_tarihi TEXT,
    satis_km INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS servis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vin TEXT NOT NULL,
    km INTEGER,
    zaman TEXT NOT NULL,
    veri TEXT NOT NULL,      -- ServisKaydi json
    puan INTEGER
);
"""


def _simdi() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Depo:
    def __init__(self, yol: str | Path = "teslim.db"):
        self.yol = str(yol)
        with self._baglan() as c:
            c.executescript(SEMA)
            # eski veritabanlarına yeni hasar alanlarını ekle
            mevcut = {r["name"] for r in c.execute("PRAGMA table_info(hasar)")}
            for kolon, tip in (("panel", "TEXT"), ("boyut", "TEXT"), ("siddet", "TEXT"), ("islem", "TEXT"),
                               ("alan_orani", "REAL"), ("notlar", "TEXT")):
                if kolon not in mevcut:
                    c.execute(f"ALTER TABLE hasar ADD COLUMN {kolon} {tip}")

    @contextmanager
    def _baglan(self):
        con = sqlite3.connect(self.yol)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        finally:
            con.close()

    # --- sevkiyat / irsaliye ---
    def sevkiyat_olustur(self, irsaliye_no: str | None, tir_plaka: str | None,
                         kalemler: list[tuple[str, str]]) -> int:
        with self._baglan() as c:
            cur = c.execute("INSERT INTO sevkiyat(irsaliye_no, tir_plaka, olusturma) VALUES (?,?,?)",
                            (irsaliye_no, tir_plaka, _simdi()))
            sid = cur.lastrowid
            c.executemany(
                "INSERT OR IGNORE INTO arac(vin, sevkiyat_id, aciklama) VALUES (?,?,?)",
                [(v, sid, a) for v, a in kalemler])
            return sid

    def teslim_al(self, vin: str, sevkiyat_id: int | None = None) -> str:
        """Aracı teslim alındı olarak işaretler. İrsaliyede yoksa IRSALIYE_DISI kaydeder."""
        with self._baglan() as c:
            row = c.execute("SELECT durum FROM arac WHERE vin=?", (vin,)).fetchone()
            if row is None:
                c.execute("INSERT INTO arac(vin, sevkiyat_id, durum, teslim_zamani) VALUES (?,?,?,?)",
                          (vin, sevkiyat_id, "IRSALIYE_DISI", _simdi()))
                return "IRSALIYE_DISI"
            onayli = c.execute("SELECT COUNT(*) n FROM hasar WHERE vin=? AND onay='ONAYLANDI'",
                               (vin,)).fetchone()["n"]
            yeni = "HASARLI" if onayli else "TESLIM_ALINDI"
            c.execute("UPDATE arac SET durum=?, teslim_zamani=COALESCE(teslim_zamani, ?) WHERE vin=?",
                      (yeni, _simdi(), vin))
            return yeni

    # --- hasar ---
    def hasar_ekle(self, vin: str, aci: str, sinif: str, guven: float, bbox, foto_yolu: str,
                   foto_sha256: str, detay=None, notlar: str = "") -> int:
        """detay: teslim.detay.HasarDetay (panel, boyut, şiddet, işlem)."""
        d = detay
        with self._baglan() as c:
            cur = c.execute(
                "INSERT INTO hasar(vin, aci, sinif, guven, bbox, foto_yolu, foto_sha256, zaman,"
                " panel, boyut, siddet, islem, alan_orani, notlar) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (vin, aci, sinif, guven, json.dumps(list(bbox)) if bbox else None, foto_yolu, foto_sha256, _simdi(),
                 d.panel if d else None, d.boyut if d else None, d.siddet if d else None,
                 d.islem if d else None, d.alan_orani if d else None, notlar))
            return cur.lastrowid

    def hasar_onayla(self, hasar_id: int, onay: bool) -> None:
        with self._baglan() as c:
            c.execute("UPDATE hasar SET onay=? WHERE id=?",
                      ("ONAYLANDI" if onay else "REDDEDILDI", hasar_id))
            vin = c.execute("SELECT vin FROM hasar WHERE id=?", (hasar_id,)).fetchone()["vin"]
            onayli = c.execute("SELECT COUNT(*) n FROM hasar WHERE vin=? AND onay='ONAYLANDI'",
                               (vin,)).fetchone()["n"]
            durum = c.execute("SELECT durum FROM arac WHERE vin=?", (vin,)).fetchone()
            # teslim alınmamış araç "bekleniyor"da kalır; hasar durumu teslimde yansır
            if durum and durum["durum"] in ("TESLIM_ALINDI", "HASARLI"):
                c.execute("UPDATE arac SET durum=? WHERE vin=?",
                          ("HASARLI" if onayli else "TESLIM_ALINDI", vin))

    def hasarlar(self, vin: str | None = None) -> list[dict]:
        with self._baglan() as c:
            q = "SELECT * FROM hasar" + (" WHERE vin=?" if vin else "") + " ORDER BY id"
            rows = c.execute(q, (vin,) if vin else ()).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["bbox"] = json.loads(d["bbox"]) if d["bbox"] else None
            out.append(d)
        return out

    # --- servis ---
    def servis_kaydet(self, kayit: dict, puan: int) -> int:
        with self._baglan() as c:
            cur = c.execute("INSERT INTO servis(vin, km, zaman, veri, puan) VALUES (?,?,?,?,?)",
                            (kayit["vin"], kayit["km"], _simdi(), json.dumps(kayit, ensure_ascii=False), puan))
            return cur.lastrowid

    def servis_gecmisi(self, vin: str) -> list[dict]:
        with self._baglan() as c:
            rows = c.execute("SELECT * FROM servis WHERE vin=? ORDER BY km", (vin,)).fetchall()
        return [{**dict(r), "veri": json.loads(r["veri"])} for r in rows]

    # --- satış sonrası: müşteri araçları ---
    def musteri_arac_ekle(self, vin: str, sahip: str, aciklama: str, renk: str, satis_tarihi: str,
                          satis_km: int = 0) -> None:
        with self._baglan() as c:
            c.execute("INSERT OR REPLACE INTO musteri_arac VALUES (?,?,?,?,?,?)",
                      (vin, sahip, aciklama, renk, satis_tarihi, satis_km))

    def musteri_araclari(self) -> list[dict]:
        with self._baglan() as c:
            return [dict(r) for r in c.execute("SELECT * FROM musteri_arac ORDER BY satis_tarihi DESC")]

    # --- sorgular ---
    def araclar(self, sevkiyat_id: int | None = None) -> list[dict]:
        with self._baglan() as c:
            q = "SELECT * FROM arac" + (" WHERE sevkiyat_id=?" if sevkiyat_id else "") + " ORDER BY rowid"
            return [dict(r) for r in c.execute(q, (sevkiyat_id,) if sevkiyat_id else ())]

    def sevkiyat(self, sevkiyat_id: int) -> dict | None:
        with self._baglan() as c:
            r = c.execute("SELECT * FROM sevkiyat WHERE id=?", (sevkiyat_id,)).fetchone()
            return dict(r) if r else None

    def stok_ozeti(self) -> dict[str, int]:
        with self._baglan() as c:
            return {r["durum"]: r["n"] for r in
                    c.execute("SELECT durum, COUNT(*) n FROM arac GROUP BY durum")}
