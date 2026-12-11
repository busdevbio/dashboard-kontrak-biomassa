# Dashboard Kontrak Biomassa (versi online)

Dashboard Portofolio Kontrak yang tayang di GitHub Pages. Data diperbarui otomatis setiap hari dari Google Sheet.

```
Google Sheet ──(06.00 WIB setiap hari / tombol manual)──► GitHub Actions
   sync.py: unduh → parse "Terkontrak YYYY" → validasi → enkripsi
        └─► GitHub Pages: index.html + data/kontrak.enc.json (terenkripsi)
               └─► pengguna memasukkan kode → data dibuka di browser
```

- **Tampilan dan data terpisah.** `index.html` tidak berisi data. Data ada di `data/kontrak.enc.json` dan terenkripsi (AES-256-GCM, kunci dari kode akses via PBKDF2-SHA256 600.000 iterasi).
- **Repo boleh publik.** Repo hanya berisi kode tampilan dan skrip. File data **tidak pernah di-commit**: data di-deploy langsung sebagai artefak Pages.
- **Monitoring TOR** belum diaktifkan (menu sudah disiapkan).

## Isi folder

| File | Fungsi |
|---|---|
| `web/index.html` | Tampilan dashboard (login kode, Ringkasan, Per PLTU, Per Jenis Biomassa, Per Nama Mitra) |
| `web/style.css` | Sistem desain (warna PLN, huruf Barlow, tema terang/gelap). Urutan: variabel tema → dasar → komponen → kerangka → per halaman → cetak |
| `web/contoh_komponen.html` | Halaman contoh semua komponen di kedua tema (tanpa data) |
| `scripts/sync.py` | Ambil Google Sheet, validasi, enkripsi, tulis `kontrak.enc.json` |
| `scripts/parser_kontrak.py` | Aturan parsing dari dashboard lama (CIF/FOB, harga, Genco), tidak diubah |
| `_github/workflows/sync.yml` → ganti nama jadi `.github/...` | Jadwal harian + tombol "Run workflow" + deploy ke Pages |
| `status/last_sync.json` | Waktu sinkron terakhir saja (tanpa angka). Di-commit tiap hari agar jadwal tidak dimatikan GitHub |
| `apps_script/cermin_rekap.gs` | Skrip Sheet cermin (Jalur 2), dipasang di Google Apps Script, bukan di GitHub |
| `uji_lokal.bat` | Uji tampilan di komputer sendiri memakai Excel lokal |

---

## Langkah setup (sekali saja, berurutan)

Metode yang dipakai: **Sheet cermin**. Data disalin dari Sheet sumber (Anda Viewer) ke Sheet milik Anda, lalu GitHub membaca Sheet milik Anda.

```
Sheet sumber ──04.00 WIB──► Sheet cermin (milik Anda) ──06.00 WIB──► GitHub ──► dashboard
```

### Langkah 1 — Buat Sheet cermin
1. Login ke Google dengan akun yang punya akses Viewer ke Sheet sumber, lalu buat **Google Sheet baru** bernama `Cermin Rekap Kontrak Biomassa`.
2. Di Sheet itu, buka **Extensions → Apps Script**. Hapus isi `Code.gs`, tempel seluruh isi file `apps_script/cermin_rekap.gs`, lalu klik **Save**.
3. Di toolbar Apps Script, pilih fungsi **`sinkronCermin`**, lalu klik **Run**. Saat diminta izin: **Review permissions** → pilih akun → **Advanced** → **Go to … (unsafe)** → **Allow**. Peringatan ini normal untuk skrip buatan sendiri.
4. Kembali ke Sheet cermin. Sheet `Terkontrak 2024–2027` dan `_log` harus muncul, dengan status **OK** di `_log`.
5. Kembali ke Apps Script, pilih fungsi **`pasangJadwal`**, lalu klik **Run**. Jadwal harian terpasang.
6. Catat **ID Sheet cermin**, yaitu bagian URL di antara `/d/` dan `/edit`.

### Langkah 2 — Buat service account Google
1. Buka <https://console.cloud.google.com> dengan akun yang sama, lalu buat project baru bernama `dashboard-kontrak`.
2. Buka **APIs & Services → Library**, cari **Google Drive API**, lalu klik **Enable**.
3. Buka **IAM & Admin → Service Accounts → Create service account**, beri nama `dashboard-sync`, lalu klik **Done**. Peran tidak perlu diisi.
4. Klik service account tersebut, buka **Keys → Add key → Create new key → JSON**. File `.json` akan terunduh. File ini setara password, jadi jangan disebar.
5. Buka file `.json` dengan Notepad, lalu salin alamat di `client_email`.

### Langkah 3 — Share Sheet cermin ke service account
1. Buka Sheet cermin dan klik **Share**.
2. Tempel email `client_email` dari Langkah 2.5, pilih **Viewer**, hapus centang *Notify people*, lalu klik **Share**.

### Langkah 4 — Buat repo GitHub
1. Ganti nama folder **`_github`** menjadi **`.github`**. Di Windows Explorer ketik `.github.` (dengan titik di akhir), lalu Windows otomatis menyimpannya sebagai `.github`.
2. Di GitHub, buat repo baru bernama `dashboard-kontrak-biomassa` dengan visibilitas **Public**. Repo ini tidak berisi data.
3. Buka **GitHub Desktop → File → Add local repository**, pilih folder `dashboard-online`, lalu **Publish repository** ke repo tadi.

### Langkah 5 — Isi Secrets
Buka repo, lalu **Settings → Secrets and variables → Actions → New repository secret**. Buat tiga secret:

| Nama | Isi |
|---|---|
| `DASHBOARD_CODE` | Kode akses dashboard, **11 karakter acak** huruf besar/kecil + angka (pola: `q7Rm2xKp9Lw`) |
| `GOOGLE_SA_JSON` | Seluruh isi file `.json` dari Langkah 2.4 |
| `SHEET_FILE_ID` | ID **Sheet cermin** dari Langkah 1.6 |

### Langkah 6 — Aktifkan Pages dan jalankan
1. Buka **Settings → Pages → Source**, lalu pilih **GitHub Actions**.
2. Buka **Actions → Sync Dashboard Kontrak → Run workflow**.
3. Setelah muncul centang hijau, buka `https://<username>.github.io/dashboard-kontrak-biomassa/` dan masukkan kode.
4. Hapus file `.json` service account dari folder Downloads.
5. Bagikan link dan kode ke tim EPI lewat saluran internal.

### Opsional — Uji tampilan di komputer sebelum Langkah 4
Letakkan folder `dashboard-online` di dalam folder `dashboard kontrak`, klik dua kali `uji_lokal.bat`, masukkan kode uji apa saja (minimal 10 karakter), lalu masukkan kode yang sama di browser.

### Catatan Sheet cermin
- Kalau penyalinan gagal (misalnya akses Viewer dicabut), Sheet cermin tidak diubah dan dashboard tetap menampilkan data terakhir. Agar email kegagalan langsung terkirim: Apps Script → **Triggers** → ikon pensil → *Notify me immediately*.
- Kalau pemilik mengaktifkan larangan download/salin untuk Viewer, skrip mungkin terblokir. Hasilnya terlihat di Langkah 1.4.
- Kalau nanti pemilik mau share langsung ke service account, cukup ganti `SHEET_FILE_ID` ke ID Sheet sumber.

## Operasional

| Kebutuhan | Caranya |
|---|---|
| Update rutin | Otomatis setiap hari pukul 06.00 WIB (jadwal GitHub bisa terlambat beberapa menit sampai sekitar 1 jam) |
| Update segera setelah Sheet diubah | Actions → Sync Dashboard Kontrak → **Run workflow** |
| Ganti kode akses | Ubah secret `DASHBOARD_CODE`, lalu Run workflow. Kode lama langsung tidak berlaku untuk data baru |
| Sinkron gagal | GitHub mengirim email ke pemilik repo. **Data lama tetap tayang**. Penyebab ada di log Actions (baris `::error::`) |
| Jumlah kontrak memang turun lebih dari 20% | Run workflow dengan centang **force** |
| Melihat catatan kualitas data | Arahkan kursor ke tulisan "… catatan data" di header dashboard |

### Validasi otomatis sebelum publish
- Hanya sheet bernama persis `Terkontrak YYYY` yang dibaca. Sheet lain seperti `Copy of Terkontrak 2026` diabaikan dan dicatat.
- Kalau ada dua sheet untuk tahun yang sama, publish **dibatalkan** supaya data tidak terhitung ganda.
- Kalau terbaca kurang dari 50 kontrak, publish dibatalkan.
- Kalau jumlah kontrak turun lebih dari 20% dibanding data yang sedang tayang, publish dibatalkan (kecuali pakai force).

### Aturan perhitungan (sama dengan dashboard lama)
- **CIF:** harga paket. Harga Transportasi tidak dihitung terpisah.
- **FOB:** Harga Molekul dan Harga Transportasi terpisah.
- **Harga Transport Rata-rata** hanya dari kontrak FOB.
- Semua rata-rata harga dan GCV **tertimbang volume**, hanya dari baris yang nilainya tersedia. Harga dalam Rp/ton exc PPN.
- **Durasi** mengikuti kolom Jangka Waktu: nilai ≤ 12 dibaca tahun, > 12 dibaca hari. Ditampilkan dalam format *tahun,bulan* (1,1 = 1 tahun 1 bulan). Tanda **!** berarti Jangka Waktu berbeda dari selisih Tgl Efektif–Tgl Berakhir.
- **Due Date** dihitung di browser terhadap tanggal hari ini: `>1` (≤ 31 hari), `>3` (≤ 92 hari), `expired`, `-` (> 92 hari / tanggal kosong).

## Batas keamanan yang perlu dipahami
- Siapa pun yang memegang kode bisa membuka seluruh data. Kode tidak bisa dicabut per orang; satu-satunya cara adalah mengganti kode.
- Tidak ada log siapa yang membuka dashboard.
- File terenkripsi bisa diunduh siapa saja. Keamanannya bergantung pada **kode yang acak**. Kode 11 karakter acak (huruf + angka) praktis tidak bisa ditebak. Kode berupa kata atau tahun bisa ditebak.
- Bagikan kode hanya lewat saluran internal EPI, dan ganti setiap 3–6 bulan atau saat ada anggota yang keluar.
- Kalau file JSON service account bocor: hapus key di Google Cloud (Service Accounts → Keys), buat key baru, lalu perbarui secret `GOOGLE_SA_JSON`.
- Google Sheet sumber ada di akun pribadi. Aktifkan 2FA dan beri akses Editor ke satu rekan sebagai cadangan.
