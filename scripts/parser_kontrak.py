# -*- coding: utf-8 -*-
"""
Parser sheet "Terkontrak YYYY" (Rekap Kontrak Biomassa).

Diambil dari python/update_dashboard_data.py (dashboard lokal) agar aturan bisnis
tetap sama: CIF/FOB, harga molekul/transport, pengelompokan Genco, dsb.
Hanya fungsi parsing yang dipertahankan; bagian pemilihan file/HTML dibuang.
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import openpyxl  # type: ignore
# =========================================================
# HELPER NORMALISASI
# =========================================================
def norm_text(value: Any) -> str:
    if value is None:
        return ""
    s = str(value).replace("\u00a0", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def norm_header(value: Any) -> str:
    s = norm_text(value).lower()
    s = re.sub(r"[\n\r]+", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def text_val(value: Any) -> Optional[str]:
    s = norm_text(value)
    if not s or s in {"-", "—", "None", "none", "nan", "NaN"}:
        return None
    return s


def num_val(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    s = norm_text(value)
    if not s or s in {"-", "—", "#DIV/0!", "#N/A", "#VALUE!"}:
        return None
    # Ambil angka dari format Indonesia/Excel: Rp 1.234.567,89 atau 1,234.56.
    s = s.replace("Rp", "").replace("rp", "").replace("IDR", "").strip()
    s = re.sub(r"[^0-9,.-]", "", s)
    if not s:
        return None
    # Jika ada koma dan titik, asumsikan titik ribuan dan koma desimal bila koma muncul setelah titik terakhir.
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        # Jika satu koma dengan 1-2 digit akhir, perlakukan sebagai desimal. Selain itu pemisah ribuan.
        parts = s.split(",")
        if len(parts[-1]) in (1, 2):
            s = s.replace(",", ".")
        else:
            s = s.replace(",", "")
    try:
        return float(s)
    except Exception:
        return None


def clean_number(value: Optional[float]) -> Optional[float | int]:
    if value is None:
        return None
    if math.isnan(value) or math.isinf(value):
        return None
    if abs(value - round(value)) < 1e-9:
        return int(round(value))
    return value


def date_val(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return None
    # Excel serial date, jika openpyxl belum mengonversi.
    if isinstance(value, (int, float)) and 20000 <= float(value) <= 60000:
        try:
            d = openpyxl.utils.datetime.from_excel(value)
            if isinstance(d, datetime):
                return d.date().isoformat()
        except Exception:
            pass
    s = text_val(value)
    if not s:
        return None
    # Jika sudah yyyy-mm-dd.
    if re.match(r"^20\d{2}-\d{2}-\d{2}$", s):
        return s
    # Format umum Indonesia dd/mm/yyyy atau dd-mm-yyyy.
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](20\d{2})$", s)
    if m:
        dd, mm, yy = map(int, m.groups())
        try:
            return date(yy, mm, dd).isoformat()
        except Exception:
            return s
    # Format yyyy/mm/dd.
    m = re.match(r"^(20\d{2})[/-](\d{1,2})[/-](\d{1,2})$", s)
    if m:
        yy, mm, dd = map(int, m.groups())
        try:
            return date(yy, mm, dd).isoformat()
        except Exception:
            return s
    return s


def map_genco_group(genco: Optional[str]) -> str:
    g = norm_text(genco).lower()
    if "indonesia power" in g:
        return "PLN IP"
    if "nusantara power" in g:
        return "PLN NP"
    if "uik" in g:
        return "UIK"
    if "uiw" in g:
        return "UIW"
    if "persero" in g:
        return "UIW"
    return genco or "Tidak tersedia"


# Pemetaan kode fallback bila kolom Kode kosong.
UNIT_CODE_MAP = {
    "Paiton": "UPTN", "Indramayu": "UPID", "Tenayan": "UPTY", "Pulang Pisau": "UPPS",
    "Rembang": "UPRB", "Labuan Banten": "BLB", "Pacitan": "UPCT", "Tanjung Awar-Awar": "UPTA",
    "Suralaya 1-7": "SLA 1-7", "Suralaya 8": "SLA 8", "Ombilin": "OMB", "Bengkayang": "BKY",
    "Berau": "BEU", "Teluk Sirih": "TIR", "Labuhan Angin": "LBA", "Barru": "BRU",
    "Anggrek": "UPGT", "Bolok": "BLK", "Punagaya": "UPPY", "Teluk Balikpapan": "UPKT",
    "Ketapang": "UPKS", "Air Anyir": "ANY", "Nii Tanasa 3": "UPKD EXT", "Tanjung Balai Karimun": "TBK",
    "Sanggau": "SGU", "Sintang": "STG", "Holtekamp": "HTK", "Nii Tanasa": "UPKD",
    "Tembilahan": "UPTBH", "Bukit Asam": "UPBA", "Sebalang": "UPSB", "Amurang": "UPMH",
    "Nagan Raya": "UPNR", "Sumbawa Barat": "SBW", "Ropa": "RPA", "Malinau": "MLN",
    "Tidore": "TDR", "Suge": "SGE", "Lontar": "BLT", "Adipala": "ADP", "Tarahan": "UPTH",
}


def find_header_row(rows: Sequence[Sequence[Any]]) -> int:
    for i, row in enumerate(rows[:12]):
        joined = "|".join(norm_header(v) for v in row)
        if "unit pltu" in joined and "mitra pemasok" in joined:
            return i
    return -1


class HeaderLookup:
    def __init__(self, header: Sequence[Any]):
        self.idx: Dict[str, int] = {}
        for i, h in enumerate(header):
            k = norm_header(h)
            if k and k not in self.idx:
                self.idx[k] = i

    def find(self, candidates: Iterable[str]) -> int:
        normalized = [norm_header(c) for c in candidates]
        for c in normalized:
            if c in self.idx:
                return self.idx[c]
        for k, i in self.idx.items():
            if any(c and c in k for c in normalized):
                return i
        return -1


def pick(row: Sequence[Any], H: HeaderLookup, candidates: Iterable[str]) -> Any:
    i = H.find(candidates)
    return row[i] if i >= 0 and i < len(row) else None


def extract_year(sheet_name: str, row_data: Dict[str, Any]) -> Optional[int]:
    m = re.search(r"20\d{2}", sheet_name)
    if m:
        return int(m.group(0))
    for k in ("tgl_kontrak", "tgl_efektif"):
        d = date_val(row_data.get(k))
        if d and re.match(r"^20\d{2}", d):
            return int(d[:4])
    return None


def ws_to_rows(ws: Any) -> List[List[Any]]:
    return [list(row) for row in ws.iter_rows(values_only=True)]


def parse_terkontrak_sheet(wb: Any, sheet_name: str) -> List[Dict[str, Any]]:
    ws = wb[sheet_name]
    rows = ws_to_rows(ws)
    header_row = find_header_row(rows)
    if header_row < 0:
        return []

    H = HeaderLookup(rows[header_row])
    m_year = re.search(r"20\d{2}", sheet_name)
    sheet_year = int(m_year.group(0)) if m_year else None

    out: List[Dict[str, Any]] = []
    for r_idx in range(header_row + 1, len(rows)):
        row = rows[r_idx]
        unit = text_val(pick(row, H, ["Unit PLTU"]))
        mitra = text_val(pick(row, H, ["Mitra Pemasok"]))
        volume = clean_number(num_val(pick(row, H, ["Volume"])))
        if not unit or not mitra or volume is None or float(volume) <= 0:
            continue

        kode = text_val(pick(row, H, ["Kode"])) or UNIT_CODE_MAP.get(unit)
        genco = text_val(pick(row, H, ["Genco"])) or "Tidak tersedia"
        ring = text_val(pick(row, H, ["Ring"]))
        ring_raw = ring

        harga_satuan = clean_number(num_val(pick(row, H, [
            "Harga Satuan Exc PPN", "Harga Satuan Exc. PPN", "Harga Satuan Kontrak Exc PPN",
            "Harga Satuan Kontrak (exc PPN)", "Harga Satuan (exc PPN)", "Harga Satuan (exc. PPN)"
        ])))
        h_mol = clean_number(num_val(pick(row, H, ["Harga Satuan Molekul", "Harga Molekul", "Harga Molekul (FOB) / Harga CIF"])))
        h_trans = clean_number(num_val(pick(row, H, [
            "Harga Satuan Transport", "Harga Satuan Transportasi", "Harga Transportasi", "Harga Transport",
            "Harga Transportasi (FOB)"
        ])))
        nilai_exc = clean_number(num_val(pick(row, H, [
            "Nilai Pekerjaan (exc PPN)", "Nilai Pekerjaan exc PPN", "Nilai Pekerjaan (exc. PPN)",
            "Nilai Pekerjaan Exc PPN", "Nilai Pekerjaan Exc. PPN"
        ])))
        nilai_inc = clean_number(num_val(pick(row, H, [
            "Nilai Pekerjaan (inc PPN)", "Nilai Pekerjaan inc PPN", "Nilai Pekerjaan (inc. PPN)",
            "Nilai Pekerjaan Inc PPN", "Nilai Pekerjaan Inc. PPN"
        ])))
        nilai_generic = clean_number(num_val(pick(row, H, ["Nilai Pekerjaan"])))
        harga_inc = clean_number(num_val(pick(row, H, ["Harga Satuan Inc PPN", "Harga Satuan Inc. PPN"])))

        if nilai_exc is None and nilai_generic is not None and harga_satuan is not None and harga_inc is not None:
            nilai_inc = nilai_generic
        elif nilai_exc is None and nilai_generic is not None and harga_satuan is not None and harga_inc is None:
            nilai_exc = nilai_generic
        if nilai_exc is None and harga_satuan is not None and volume is not None:
            nilai_exc = clean_number(float(harga_satuan) * float(volume))
        if nilai_inc is None and harga_inc is not None and volume is not None:
            nilai_inc = clean_number(float(harga_inc) * float(volume))

        h_exppn = harga_satuan
        has_split_transport = h_trans is not None and float(h_trans) > 0
        ring_s = norm_text(ring_raw).upper()

        # Business rule:
        # - CIF = harga molekul dan transport tergabung sebagai harga paket.
        # - FOB = harga molekul dan transport dipisah.
        # - Sheet 2024 diasumsikan CIF/bundled karena sumber tidak memisahkan molekul & transport.
        skema = "FOB"
        if sheet_year == 2024 or ring_s == "CIF" or (not has_split_transport and h_exppn is not None):
            skema = "CIF"

        if skema == "CIF":
            if h_mol is None and h_exppn is not None:
                h_mol = h_exppn
            h_trans = None
            if not ring or ring_s == "CIF":
                ring = "Tidak tersedia"
        else:
            if h_exppn is None and h_mol is not None and h_trans is not None:
                h_exppn = clean_number(float(h_mol) + float(h_trans))
            if not ring:
                ring = "Tidak tersedia"

        tgl_kontrak_raw = pick(row, H, ["Tgl Kontrak", "Tanggal Kontrak"])
        tgl_efektif_raw = pick(row, H, ["Tgl Efektif", "Tanggal Efektif"])

        record = {
            "tahun": sheet_year or extract_year(sheet_name, {"tgl_kontrak": tgl_kontrak_raw, "tgl_efektif": tgl_efektif_raw}),
            "source_sheet": sheet_name,
            "source_row": r_idx + 1,
            "kode": kode,
            "unit": unit,
            "genco": genco,
            "mitra": mitra,
            "no_kontrak": text_val(pick(row, H, ["No Kontrak/ SPK", "No Kontrak SPK", "No Kontrak", "No. Kontrak"])),
            "tgl_kontrak": date_val(tgl_kontrak_raw),
            "tgl_efektif": date_val(tgl_efektif_raw),
            "jangka": text_val(pick(row, H, ["Jangka Waktu", "Jangka"])),
            "tgl_berakhir": date_val(pick(row, H, ["Tgl Berakhir Kontrak", "Tanggal Berakhir Kontrak", "Tgl Berakhir"])),
            "jenis": text_val(pick(row, H, ["Jenis Biomassa", "Biomassa"])) or "Tidak tersedia",
            "gcv": clean_number(num_val(pick(row, H, ["GCV"]))),
            "volume": volume,
            "h_molekul": h_mol,
            "h_transport": h_trans,
            "h_exppn": h_exppn,
            "nilai": nilai_exc,
            "nilai_inc": nilai_inc,
            "moda": text_val(pick(row, H, ["Moda Transportasi", "Moda"])) or "Tidak tersedia",
            "ring": ring or "Tidak tersedia",
            "jarak": text_val(pick(row, H, ["Jarak (km)", "Jarak", "Jarak km"])),
            "metode": text_val(pick(row, H, ["Metode Pengadaan", "Metode"])) or "Tidak tersedia",
            "status": text_val(pick(row, H, ["Keterangan/Progres", "Keterangan", "Status"])) or "Tidak tersedia",
            "harga_skema": "CIF / harga paket" if skema == "CIF" else "Split Molekul + Transport",
            "catatan_harga": "Harga molekul dan transport tergabung sebagai harga CIF/paket pada harga satuan kontrak exc. PPN" if skema == "CIF" else None,
            "skema_kontrak": skema,
            "catatan_skema": "CIF: harga molekul dan transport menjadi satu harga paket pada harga satuan kontrak exc. PPN" if skema == "CIF" else "FOB: harga molekul dan harga transportasi dipisahkan",
            "genco_group": map_genco_group(genco),
        }
        if record["tahun"] and record["unit"] and record["mitra"] and record["volume"] is not None:
            out.append(record)
    return out


