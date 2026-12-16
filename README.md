# Presensi & Logbook Asisten Lab

Tugas Besar UAS Cloud Computing & Containerization.

Topik nomor 5, Presensi & Logbook Asisten Lab. Asisten mencatat kehadiran per sesi modul, lalu mengisi logbook berisi materi dan kendala. Logbook diajukan untuk diperiksa, dan bisa dikembalikan dengan catatan koreksi.

## Anggota

Akun GitHub: npratama2005-cloud (Naufal), keyzard90-ctrl (Keyzard), dan PINKSANTIN0 (Patar).

| Nama | NIM | Peran | Bagian |
|---|---|---|---|
| Naufal Pratama | 101012300039 | Backend | `backend/` |
| Keyzard Nashbun Manangkali | 101012300367 | Frontend dan Jenkins CI/CD | `frontend/`, `jenkins/`, `Jenkinsfile`, dokumentasi |
| Patar Idaon Situmorang | 101012300016 | Docker, Nginx, k6 | `docker-compose.yml`, `nginx/`, `tests/`, `results/` |

## Arsitektur

```
 Browser / curl
       |
       |  localhost:8088
       v
+---------------------- app-net (bridge) ----------------------+
|                                                              |
|   nginx  (frontend + load balancer round robin)              |
|     |                                                        |
|     +------------------+------------------+                  |
|     v                  v                  v                  |
|  backend-1          backend-2          backend-N             |
|  Flask :5000        Flask :5000        Flask :5000           |
|     |                  |                  |                  |
+-----|------------------|------------------|------------------+
      +------------------+------------------+
                         v
           volume assistant-log-data
             /data/logbook.db (SQLite)
```

Hanya Nginx yang membuka port ke laptop. Backend cuma bisa diakses dari dalam `app-net` lewat nama service `backend`, jadi jumlah replikanya bebas ditambah tanpa bentrok port. Semua replika memakai volume yang sama.

Setiap backend dibatasi 1 CPU di `docker-compose.yml`. Tujuannya supaya kapasitas satu replika jelas batasnya dan pengaruh menambah replika bisa terlihat saat diuji di satu laptop.

## Menjalankan

Yang dibutuhkan: Docker Desktop dan Git, ditambah Python 3.10 ke atas untuk skrip pengujian. Perintah di bawah ditulis untuk PowerShell di Windows.

```powershell
git clone https://github.com/npratama2005-cloud/uas-presensi-logbook-lab.git
cd uas-presensi-logbook-lab
docker compose up -d --build --scale backend=2
```

Buka http://localhost:8088. Kalau port itu sudah terpakai, jalankan `$env:APP_PORT=8089` dulu, lalu ulangi perintah `docker compose up`.

Untuk berhenti: `docker compose down`. Datanya tetap ada di volume. Jangan menambahkan `-v`, karena itu menghapus volumenya.

## Mengubah jumlah replika

```powershell
docker compose up -d --scale backend=3
docker compose exec nginx nginx -s reload
```

Reload diperlukan karena Nginx hanya mencari alamat IP replika saat start atau reload. Tanpa itu, replika yang baru tidak kebagian request. Kedua langkah ini sudah digabung di skrip pengujian:

```powershell
python tests/uji.py scale 3
```

Untuk melihat pembagian bebannya secara manual:

```powershell
1..6 | ForEach-Object { (Invoke-WebRequest -UseBasicParsing http://localhost:8088/health).Headers["X-Handled-By"] }
```

## API

| Method | Alamat | Fungsi |
|---|---|---|
| GET | `/logs` | Daftar logbook beserta presensinya. Opsional: `?status=`, `?limit=`, `?offset=` |
| GET | `/logs/{id}` | Detail satu logbook |
| POST | `/attendance` | Catat presensi, logbook Draft dibuat otomatis |
| PUT | `/logs/{id}` | Edit logbook atau ubah statusnya |
| DELETE | `/logs/{id}` | Hapus logbook, presensinya tetap ada |
| GET | `/attendance` | Daftar presensi |
| DELETE | `/attendance/{id}` | Hapus presensi beserta logbooknya |
| GET | `/health` | Cek kondisi backend |

Semua respons berupa JSON yang memuat `container_id`, dan header `X-Handled-By` berisi ID yang sama. Kode yang dipakai: 200, 201 untuk data baru, 400 untuk input atau perubahan status yang tidak valid, dan 404 kalau datanya tidak ada.

Contoh:

```powershell
Invoke-RestMethod -Method Post http://localhost:8088/attendance -ContentType "application/json" `
  -Body '{"nama_asisten":"Budi","nim_asisten":"12345","modul":"Modul 3 - Docker","tanggal":"2026-12-16","status_hadir":"Hadir"}'
```

`status_hadir` diisi Hadir, Izin, Sakit, atau Alpha. Satu NIM hanya bisa dicatat sekali untuk modul dan tanggal yang sama.

## Alur status logbook

```
Draft ----> Diajukan ----> Disetujui
              |   ^
              v   |
           Perlu Revisi
```

- Materi harus sudah diisi sebelum logbook diajukan.
- Catatan koreksi wajib diisi saat meminta revisi.
- Selama berstatus Diajukan, materi dan kendala tidak bisa diedit.
- Logbook yang sudah Disetujui tidak bisa diubah lagi.

## Uji beban dengan k6

```powershell
python tests/uji.py k6 3        # satu pengujian dengan 3 replika
python tests/uji.py benchmark   # 1, 2, dan 3 replika berurutan, sekitar 6 menit
```

k6 berjalan sebagai kontainer di `app-net` dan menembak `http://nginx`. Jumlah virtual user naik sampai 50, ditahan 40 detik, lalu turun. Setiap iterasi membaca daftar logbook, dan sekitar seperlimanya juga mencatat presensi, mengisi logbook, lalu menghapusnya. Data uji dibersihkan lagi di akhir. Targetnya p(95) di bawah 300 ms dan error di bawah 1%.

Hasil lengkap ada di folder `results/`.

Pengujian dilakukan di laptop dengan Intel Core i5-1135G7 dan RAM 8 GB, lewat Docker Desktop yang mendapat memori 3,7 GB:

| Replika | Total request | RPS | Rata-rata (ms) | p(95) (ms) | Error rate |
|---|---|---|---|---|---|
| 1 | 22645 | 265.7 | 74.2 | 186.9 | 0.00% |
| 2 | 33432 | 392.2 | 29.7 | 131.9 | 0.00% |
| 3 | 40525 | 460.3 | 13.8 | 30.2 | 0.00% |

Ketiga skenario memenuhi target. Dibanding 1 replika, RPS naik sekitar 48% dengan 2 replika dan 73% dengan 3 replika, sedangkan p(95) turun dari 186,9 ms menjadi 30,2 ms.

Kenaikan RPS tidak sampai tiga kali lipat karena dua hal. Setiap virtual user berhenti 0,1 detik di akhir iterasi, jadi saat respons sudah sangat cepat, RPS lebih dibatasi oleh jeda itu daripada oleh backend. Selain itu SQLite hanya mengizinkan satu proses menulis dalam satu waktu, sehingga replika tetap bergantian saat menyimpan data. Karena itu, pengaruh scaling di sini lebih terlihat di latency.

Pada percobaan pertama, pengujian 2 replika menghasilkan error 32,7%. Di log Nginx muncul `no live upstreams`. Ternyata secara bawaan Nginx menganggap sebuah replika mati selama 10 detik setelah satu koneksi gagal, dan ketika kedua replika kena, semua request langsung ditolak. Ini diatasi dengan `max_fails=0` di `nginx.conf`. Batas CPU tiap backend juga dinaikkan dari 0,5 menjadi 1, karena dengan 0,5 CPU p(95) pada 1 replika masih 818,6 ms.

## Uji ketahanan data

```powershell
python tests/uji.py immunity
```

Skrip ini menambah satu data, menghapus paksa semua kontainer backend dengan `docker rm -f`, membangunnya lagi, lalu membandingkan data sebelum dan sesudah. Hasilnya disimpan di `results/data_immunity.txt`.

## CI/CD dengan Jenkins

Setiap push ke branch `main` memicu Jenkins lewat webhook GitHub. Isi `Jenkinsfile`:

1. Checkout SCM: mengambil kode terbaru dari GitHub.
2. Syntax & Integrity Test: `py_compile` untuk kode Python dan `docker compose config`. Kalau ada yang salah, pipeline berhenti di sini.
3. Build & Scale Deploy: build ulang, jalankan 2 replika backend, lalu reload Nginx.
4. Health Check Verification: `curl -f` ke Nginx.

### Memasang Jenkins

```powershell
docker compose -f jenkins/docker-compose.yml up -d --build
docker compose -f jenkins/docker-compose.yml exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

1. Buka http://localhost:9090, masukkan password dari perintah kedua, pilih Install suggested plugins, lalu buat akun admin.
2. Di Manage Jenkins > Plugins, pastikan plugin GitHub sudah terpasang.
3. Di GitHub, buat Personal Access Token (classic) dengan scope `repo`. Simpan di Manage Jenkins > Credentials sebagai Username with password: username GitHub dan token sebagai password, dengan ID `github-pat`.
4. Buat job baru bertipe Pipeline. Centang GitHub hook trigger for GITScm polling. Di bagian Pipeline pilih Pipeline script from SCM, Git, isi URL repo, pilih credential `github-pat`, branch `*/main`, script path `Jenkinsfile`.
5. Klik Build Now sekali. Build pertama ini diperlukan supaya trigger webhook terdaftar.

Jenkins memakai Docker milik laptop lewat `/var/run/docker.sock`, jadi hasil deploy-nya langsung muncul di http://localhost:8088.

### Memasang webhook

GitHub tidak bisa menjangkau `localhost`, jadi Jenkins perlu alamat publik sementara. Dengan ngrok:

```powershell
ngrok http 9090
```

Di repo GitHub buka Settings > Webhooks > Add webhook:

- Payload URL: `https://ALAMAT-NGROK/github-webhook/` (garis miring di akhir harus ada)
- Content type: `application/json`
- Event: Just the push event

Kalau tanda centang hijau muncul di Recent Deliveries, webhook sudah terhubung. Alamat ngrok bisa berubah setiap dijalankan ulang, jadi cek lagi Payload URL-nya sebelum demo.
