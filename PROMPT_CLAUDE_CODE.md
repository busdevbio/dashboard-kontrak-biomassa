Saya ingin memublikasikan Dashboard Kontrak Biomassa ke GitHub Pages. Kerjakan di folder ini:
C:\Users\RenstraBio-02\Documents\dashboard kontrak\dashboard-online

KONTEKS
- Dashboard statis (web/index.html). Data diambil setiap hari 06.00 WIB oleh GitHub Actions (.github/workflows/sync.yml -> scripts/sync.py) dari Google Sheet cermin lewat service account, lalu dienkripsi (AES-GCM, kunci dari kode akses) dan di-deploy ke Pages sebagai artefak. File data tidak pernah di-commit.
- Akun GitHub: busdevbio. Nama repo: dashboard-kontrak-biomassa (Public).
- Panduan lengkap ada di README.md.

ATURAN PENTING
- Jangan pernah membaca, menampilkan, atau menulis isi kredensial: kode akses dashboard, file JSON service account, atau token. Secrets diisi oleh saya sendiri. Berikan saja perintahnya.
- Jangan commit file .xlsx, .csv, file JSON service account, folder web/data/, atau folder apps_script/. Cek dengan `git status` sebelum commit, dan berhenti lalu laporkan kalau file seperti itu ikut ter-stage.
- Jangan ubah logika scripts/sync.py, scripts/parser_kontrak.py, atau web/index.html kecuali saya minta.

LANGKAH
1. Cek prasyarat: git, GitHub CLI (`gh`), dan Python 3 terpasang, lalu `gh auth status` sudah login sebagai busdevbio. Kalau belum login, minta saya menjalankan `gh auth login` sendiri.
2. Ganti nama folder `_github` menjadi `.github`. Pastikan file `.github/workflows/sync.yml` ada.
3. (Uji lokal) Install requirements.txt, lalu jalankan:
   python scripts/sync.py --excel "..\Rekap Kontrak Biomassa 30112026.xlsx" --out web/data --status status/last_sync_lokal.json
   dengan environment variable DASHBOARD_CODE berisi kode uji sementara, misalnya UjiLokal12345 (bukan kode asli). Hasil yang diharapkan: 768 kontrak dari sheet Terkontrak 2024–2027. Setelah itu hapus folder web/data.
4. `git init -b main`, add, lalu commit dengan pesan "Dashboard Kontrak Biomassa: versi awal". Pastikan isi commit hanya: .github/, .gitignore, README.md, requirements.txt, scripts/, status/last_sync.json, uji_lokal.bat, web/index.html (PROMPT_CLAUDE_CODE.md boleh ikut).
5. Buat repo dan push: `gh repo create busdevbio/dashboard-kontrak-biomassa --public --source . --push`
6. Aktifkan Pages dari GitHub Actions:
   gh api -X POST repos/busdevbio/dashboard-kontrak-biomassa/pages -f build_type=workflow
   Kalau Pages sudah ada, pakai `-X PUT` dengan parameter yang sama.
7. Pantau run otomatis dari push pertama (`gh run list`, `gh run watch`). Run ini seharusnya hijau, dengan peringatan "Secrets ... belum lengkap. Sinkron dilewati". Itu normal.
8. Berikan saya tiga perintah untuk mengisi Secrets yang saya jalankan sendiri (jangan dijalankan untuk saya):
   gh secret set DASHBOARD_CODE -R busdevbio/dashboard-kontrak-biomassa          (diketik saat diminta, 11 karakter acak)
   gh secret set GOOGLE_SA_JSON -R busdevbio/dashboard-kontrak-biomassa < "PATH\ke\file-service-account.json"
   gh secret set SHEET_FILE_ID  -R busdevbio/dashboard-kontrak-biomassa          (ID Sheet cermin)
   Lalu tunggu sampai saya bilang sudah.
9. Setelah saya konfirmasi, cek `gh secret list` (hanya nama, bukan isi). Jalankan `gh workflow run sync.yml -R busdevbio/dashboard-kontrak-biomassa`, pantau sampai selesai, lalu laporkan:
   - jumlah kontrak dan peringatan data dari log step "Ambil Google Sheet, validasi, enkripsi"
   - URL dashboard: https://busdevbio.github.io/dashboard-kontrak-biomassa/
10. Kalau gagal, baca log (`gh run view --log-failed`), jelaskan penyebabnya dalam bahasa sederhana, dan sarankan perbaikan. Penyebab yang paling mungkin:
    - 404 file tidak ditemukan: Sheet cermin belum di-share (Viewer) ke client_email service account, atau SHEET_FILE_ID salah.
    - 403 Drive API: Google Drive API belum di-Enable di project Google Cloud.
    - "GOOGLE_SA_JSON bukan JSON": isi secret terpotong.
    - Error deploy Pages: Settings -> Pages -> Source belum diset ke GitHub Actions.

Balas dalam Bahasa Indonesia, singkat, dan tandai dengan jelas langkah mana yang harus saya kerjakan sendiri.
