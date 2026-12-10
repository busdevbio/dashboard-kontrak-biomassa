# -*- coding: utf-8 -*-
"""
Sinkronisasi Dashboard Kontrak Biomassa.

Alur:
  1. Ambil workbook dari Google Drive (Google Sheet di-export ke .xlsx) memakai
     service account, ATAU baca file .xlsx lokal (--excel) untuk uji coba.
  2. Parse sheet "Terkontrak YYYY" dengan aturan bisnis yang sama seperti dashboard lama.
  3. Validasi (jumlah baris, sheet ganda, penurunan drastis dibanding data yang sedang tayang).
  4. Enkripsi data (gzip -> AES-256-GCM, kunci dari kode akses via PBKDF2-SHA256).
  5. Tulis <out>/kontrak.enc.json  (data terenkripsi, untuk GitHub Pages)
     dan status/last_sync.json      (hanya waktu sinkron, tanpa angka apa pun).

Variabel lingkungan (di GitHub Actions diisi dari Secrets):
  DASHBOARD_CODE   kode akses dashboard (wajib)
  GOOGLE_SA_JSON   isi file JSON service account Google (wajib bila tidak memakai --excel)
  SHEET_FILE_ID    ID file Google Sheet (bagian di antara /d/ dan /edit pada URL)
  PAGES_URL        URL dashboard yang sedang tayang (opsional, untuk cek penurunan baris)
  FORCE            "true" untuk melewati cek penurunan jumlah baris

Contoh uji lokal:
  set DASHBOARD_CODE=kodeUji12345
  python scripts/sync.py --excel "Rekap Kontrak Biomassa.xlsx" --out web/data
"""

from __future__ import annotations

import argparse
import base64
import gzip
import io
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl  # type: ignore
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parser_kontrak import parse_terkontrak_sheet  # noqa: E402

WIB = timezone(timedelta(hours=7))
PBKDF2_ITER = 600_000
MIN_ROWS = 50                 # di bawah ini dianggap data rusak
MAX_DROP_RATIO = 0.20         # turun >20% dibanding data tayang -> batal publish
SHEET_PATTERN = re.compile(r"^\s*Terkontrak\s+(20\d{2})\s*$", re.I)
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Kolom yang dikirim ke browser. Kolom teknis (source_sheet, source_row, kode, catatan_*) tidak dikirim.
KEEP_FIELDS = [
    "tahun", "unit", "genco", "genco_group", "mitra", "jenis", "gcv", "volume",
    "h_molekul", "h_transport", "h_exppn", "nilai", "nilai_inc", "skema_kontrak",
    "moda", "ring", "jarak", "tgl_kontrak", "tgl_efektif", "tgl_berakhir", "jangka",
    "durasi_bulan", "metode", "no_kontrak", "status",
]


class SyncError(RuntimeError):
    pass


# ---------------------------------------------------------------- sumber data
def fetch_from_drive(file_id: str, sa_json: str) -> Tuple[bytes, Dict[str, Any]]:
    """Unduh workbook dari Google Drive sebagai bytes .xlsx."""
    from google.auth.transport.requests import AuthorizedSession  # type: ignore
    from google.oauth2 import service_account  # type: ignore

    try:
        info = json.loads(sa_json)
    except json.JSONDecodeError as e:
        raise SyncError("GOOGLE_SA_JSON bukan JSON yang valid. Tempel isi file .json service account apa adanya.") from e
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/drive.readonly"])
    s = AuthorizedSession(creds)
    base = f"https://www.googleapis.com/drive/v3/files/{file_id}"

    r = s.get(base, params={"fields": "id,name,mimeType,modifiedTime", "supportsAllDrives": "true"}, timeout=60)
    if r.status_code == 404:
        raise SyncError(
            "File tidak ditemukan. Cek SHEET_FILE_ID, dan pastikan Sheet sudah di-share (Viewer) "
            f"ke email service account: {info.get('client_email')}")
    r.raise_for_status()
    meta = r.json()

    if meta.get("mimeType") == "application/vnd.google-apps.spreadsheet":
        r = s.get(base + "/export", params={"mimeType": XLSX_MIME}, timeout=180)
    else:  # file .xlsx yang diunggah tanpa dikonversi
        r = s.get(base, params={"alt": "media", "supportsAllDrives": "true"}, timeout=180)
    r.raise_for_status()
    return r.content, {"name": meta.get("name"), "modified": meta.get("modifiedTime")}


# ---------------------------------------------------------------- parsing
def months_from_jangka(raw: Any) -> Optional[int]:
    """Sama dengan toMonths() di dashboard lama: <=12 dibaca tahun, >12 dibaca hari."""
    if raw is None or raw == "":
        return None
    s = str(raw).lower()
    m = re.search(r"[\d.,]+", s)
    if not m:
        return None
    try:
        num = float(m.group(0).replace(",", "."))
    except ValueError:
        return None
    if "tahun" in s:
        return round(num * 12)
    if "bulan" in s:
        return round(num)
    if num <= 12:
        return round(num * 12)
    return round(num / 30.4375)


def parse_workbook(xlsx: bytes) -> Tuple[List[Dict[str, Any]], List[str], List[str]]:
    wb = openpyxl.load_workbook(io.BytesIO(xlsx), data_only=True, read_only=True)
    warnings: List[str] = []
    by_year: Dict[int, List[str]] = {}
    for name in wb.sheetnames:
        m = SHEET_PATTERN.match(name)
        if m:
            by_year.setdefault(int(m.group(1)), []).append(name)
        elif re.search(r"terkontrak", name, re.I):
            warnings.append(f"Sheet '{name}' diabaikan (nama bukan format 'Terkontrak YYYY').")
    dup = {y: n for y, n in by_year.items() if len(n) > 1}
    if dup:
        raise SyncError(f"Ada lebih dari satu sheet untuk tahun yang sama: {dup}. Rapikan dulu agar tidak terhitung ganda.")
    if not by_year:
        raise SyncError("Tidak ada sheet bernama 'Terkontrak YYYY'.")

    records: List[Dict[str, Any]] = []
    used: List[str] = []
    for year in sorted(by_year):
        name = by_year[year][0]
        rows = parse_terkontrak_sheet(wb, name)
        if not rows:
            warnings.append(f"Sheet '{name}' tidak berisi baris kontrak valid (header 'Unit PLTU' & 'Mitra Pemasok' tidak ditemukan?).")
            continue
        records.extend(rows)
        used.append(name)
    wb.close()

    out = []
    for r in records:
        r["durasi_bulan"] = months_from_jangka(r.get("jangka"))
        try:  # "147.0" -> 147 agar tampil rapi
            j = float(str(r.get("jarak")).replace(",", "."))
            r["jarak"] = int(j) if j.is_integer() else j
        except (TypeError, ValueError):
            pass
        out.append({k: r.get(k) for k in KEEP_FIELDS})
    out.sort(key=lambda r: (r["tahun"] or 0, r["unit"] or "", r["mitra"] or ""))

    # Durasi tampil mengikuti kolom Jangka Waktu (sama seperti dashboard lama).
    # Selisih Tgl Efektif–Tgl Berakhir dicatat terpisah untuk menandai data yang tidak konsisten.
    mismatch = 0
    for r in out:
        r["durasi_tgl_bulan"] = None
        try:
            a = datetime.fromisoformat(r["tgl_efektif"]).date()
            b = datetime.fromisoformat(r["tgl_berakhir"]).date()
            r["durasi_tgl_bulan"] = round(((b - a).days + 1) / 30.4375)
        except (TypeError, ValueError):
            continue
        if r["durasi_bulan"] is not None and abs(r["durasi_tgl_bulan"] - r["durasi_bulan"]) > 1:
            mismatch += 1
    if mismatch:
        warnings.append(f"{mismatch} kontrak: Jangka Waktu berbeda >1 bulan dari selisih Tgl Efektif–Tgl Berakhir (cek adendum/isian).")

    no_end = sum(1 for r in out if not r["tgl_berakhir"])
    if no_end:
        warnings.append(f"{no_end} kontrak tanpa Tgl Berakhir (Due Date tampil '-').")
    return out, used, warnings


# ---------------------------------------------------------------- kriptografi
def derive_key(code: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=PBKDF2_ITER)
    return kdf.derive(code.encode("utf-8"))


def encrypt_payload(payload: Dict[str, Any], code: str) -> Dict[str, Any]:
    raw = gzip.compress(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), mtime=0)
    salt, iv = os.urandom(16), os.urandom(12)
    ct = AESGCM(derive_key(code, salt)).encrypt(iv, raw, b"dashboard-kontrak-v1")
    b64 = lambda b: base64.b64encode(b).decode("ascii")  # noqa: E731
    return {"v": 1, "kdf": "PBKDF2-SHA256", "iter": PBKDF2_ITER, "aad": "dashboard-kontrak-v1",
            "salt": b64(salt), "iv": b64(iv), "ct": b64(ct)}


def decrypt_payload(env: Dict[str, Any], code: str) -> Dict[str, Any]:
    d = lambda s: base64.b64decode(s)  # noqa: E731
    key = derive_key(code, d(env["salt"]))
    raw = AESGCM(key).decrypt(d(env["iv"]), d(env["ct"]), env.get("aad", "").encode())
    return json.loads(gzip.decompress(raw))


def previous_row_count(pages_url: Optional[str], code: str) -> Optional[int]:
    """Baca jumlah baris dari data yang sedang tayang (untuk deteksi penurunan drastis)."""
    if not pages_url:
        return None
    try:
        import requests
        r = requests.get(pages_url.rstrip("/") + "/data/kontrak.enc.json", timeout=30)
        if r.status_code != 200:
            return None
        return len(decrypt_payload(r.json(), code)["rows"])
    except Exception as e:  # kode diganti / belum pernah tayang
        print(f"[info] Tidak bisa membaca data tayang sebelumnya ({type(e).__name__}); cek penurunan dilewati.")
        return None


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description="Sinkronisasi Dashboard Kontrak Biomassa")
    ap.add_argument("--excel", help="Pakai file .xlsx lokal (uji coba), bukan Google Drive")
    ap.add_argument("--out", default="web/data", help="Folder output kontrak.enc.json")
    ap.add_argument("--status", default="status/last_sync.json", help="File status publik (tanpa data)")
    ap.add_argument("--dump-plain", help="(uji lokal) simpan juga JSON polos ke path ini. JANGAN dipakai di Actions.")
    args = ap.parse_args()

    code = os.environ.get("DASHBOARD_CODE", "")
    if len(code) < 10:
        raise SyncError("DASHBOARD_CODE kosong atau kurang dari 10 karakter.")

    if args.excel:
        xlsx = Path(args.excel).read_bytes()
        source = {"name": Path(args.excel).name, "modified": None}
    else:
        file_id, sa = os.environ.get("SHEET_FILE_ID"), os.environ.get("GOOGLE_SA_JSON")
        if not file_id or not sa:
            raise SyncError("SHEET_FILE_ID dan GOOGLE_SA_JSON wajib diisi (atau pakai --excel).")
        xlsx, source = fetch_from_drive(file_id, sa)

    rows, used, warnings = parse_workbook(xlsx)
    n = len(rows)
    print(f"Sheet terbaca : {', '.join(used)}")
    print(f"Jumlah kontrak: {n}")
    for w in warnings:
        print(f"[peringatan] {w}")

    if n < MIN_ROWS:
        raise SyncError(f"Hanya {n} baris terbaca (minimum {MIN_ROWS}). Publish dibatalkan; data lama tetap tayang.")
    prev = previous_row_count(os.environ.get("PAGES_URL"), code)
    force = os.environ.get("FORCE", "").lower() == "true"
    if prev and n < prev * (1 - MAX_DROP_RATIO) and not force:
        raise SyncError(
            f"Jumlah kontrak turun dari {prev} ke {n} (>{int(MAX_DROP_RATIO*100)}%). Publish dibatalkan. "
            "Jika memang benar, jalankan ulang workflow secara manual dengan opsi 'force'.")

    now = datetime.now(WIB)
    payload = {"generated_at": now.isoformat(timespec="minutes"), "source": source,
               "sheets": used, "warnings": warnings, "prev_rows": prev, "rows": rows}

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "kontrak.enc.json").write_text(json.dumps(encrypt_payload(payload, code)), encoding="utf-8")

    # cek balik: pastikan file benar-benar bisa dibuka dengan kode yang sama
    check = decrypt_payload(json.loads((out_dir / "kontrak.enc.json").read_text()), code)
    assert len(check["rows"]) == n

    status = Path(args.status)
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text(json.dumps({"last_sync": now.isoformat(timespec="minutes"), "ok": True}, indent=1) + "\n")

    if args.dump_plain:
        Path(args.dump_plain).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Selesai: {out_dir / 'kontrak.enc.json'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SyncError as e:
        print(f"::error::{e}")
        sys.exit(1)
