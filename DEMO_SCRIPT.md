# Urutan video demo

Target sekitar 7 menit 30 detik (batas 6-8 menit).

## Sebelum merekam

- Docker Desktop, Jenkins, dan ngrok sudah jalan. Payload URL webhook sudah sesuai alamat ngrok yang sekarang.
- `python tests/uji.py benchmark` sudah pernah selesai, tabelnya sudah ada di README.
- PowerShell terbuka di folder proyek, ukuran huruf diperbesar.
- Tab browser: aplikasi (8088), Jenkins (9090), repo GitHub.
- Mulai dari 1 replika: `python tests/uji.py scale 1`

## 0:00 - 0:30 Pembukaan

Sebutkan nama anggota, peran masing-masing, dan topiknya. Tunjukkan diagram arsitektur di README.

## 0:30 - 2:00 CRUD dan alur status

Di browser:

1. Simpan presensi dengan NIM kosong, tunjukkan pesan error-nya.
2. Lengkapi lalu simpan. Logbook Draft muncul.
3. Klik Isi logbook, isi materi dan kendala, simpan, lalu Ajukan.
4. Klik Minta revisi, isi catatan koreksi.
5. Edit, Ajukan lagi, lalu Setujui. Tunjukkan bahwa tombol edit sudah hilang.
6. Hapus satu logbook lain.

## 2:00 - 2:45 Pembagian beban

```powershell
python tests/uji.py scale 3
docker compose ps
1..6 | ForEach-Object { (Invoke-WebRequest -UseBasicParsing http://localhost:8088/logs).Headers["X-Handled-By"] }
```

Jelaskan bahwa ID kontainernya bergantian. Di browser klik Muat ulang beberapa kali, ID di kanan atas ikut berganti.

## 2:45 - 4:45 Stress test k6

```powershell
python tests/uji.py k6 3
```

Pengujian berjalan sekitar 1,5 menit. Sambil menunggu, buka terminal kedua dan jalankan `docker stats` supaya terlihat ketiga backend bekerja. Setelah selesai, tunjukkan `http_reqs`, `p(95)`, dan `http_req_failed`, lalu bandingkan dengan hasil 1 replika di tabel README.

## 4:45 - 5:45 Data immunity

Pakai data yang dibuat di bagian CRUD.

```powershell
docker rm -f $(docker compose ps -q backend)
docker compose ps
docker compose up -d --build --wait --scale backend=2
docker compose exec nginx nginx -s reload
```

Setelah `docker rm -f`, klik Muat ulang di browser untuk menunjukkan aplikasinya error. Setelah backend dibangun lagi, klik Muat ulang dan tunjukkan datanya masih sama.

## 5:45 - 7:15 CI/CD

Ubah sedikit teks di `frontend/index.html`, misalnya kalimat di bawah judul.

```powershell
git add frontend/index.html
git commit -m "ubah teks keterangan halaman"
git push
```

Pindah ke Jenkins, build baru muncul sendiri tanpa menekan Build Now. Tunjukkan keempat stage sampai selesai, lalu refresh aplikasi dan perlihatkan teksnya sudah berubah.

## 7:15 - 7:30 Penutup

Simpulkan singkat hasil perbandingan 1 dan 3 replika.
