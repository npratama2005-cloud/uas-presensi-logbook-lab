"""Skrip pengujian, cukup Python bawaan tanpa library tambahan.

    python tests/uji.py scale 3      atur jumlah replika + reload Nginx
    python tests/uji.py k6 3         uji beban dengan 3 replika
    python tests/uji.py benchmark    uji beban 1, 2, dan 3 replika
    python tests/uji.py immunity     hapus paksa backend, cek datanya
"""
import collections
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HASIL = ROOT / "results"
URL = f"http://127.0.0.1:{os.environ.get('APP_PORT', '8088')}"
PEAK_VUS = os.environ.get("PEAK_VUS", "50")

# tanpa proxy sistem, karena yang diakses hanya localhost
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def docker(*args, cek=True, diam=False):
    """Menjalankan perintah docker dari folder proyek."""
    keluaran = subprocess.DEVNULL if diam else None
    kode = subprocess.run(["docker", *args], cwd=ROOT, stdout=keluaran, stderr=keluaran).returncode
    if cek and kode != 0:
        sys.exit(f"Perintah gagal (kode {kode}): docker {' '.join(args)}")
    return kode


def api(method, alamat, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        URL + alamat, data, {"Content-Type": "application/json"}, method=method)
    with opener.open(req, timeout=30) as res:
        return json.load(res)


def scale(n, build=False):
    docker("compose", "up", "-d", "--wait", *(["--build"] if build else []),
           "--scale", f"backend={n}")
    # Nginx hanya membaca IP replika saat start/reload
    docker("compose", "exec", "-T", "nginx", "nginx", "-s", "reload")
    time.sleep(2)

    hitung = collections.Counter()
    for _ in range(12):
        with opener.open(URL + "/health", timeout=30) as res:
            hitung[res.headers["X-Handled-By"]] += 1
    print("\nKontainer yang menjawab 12 request (X-Handled-By):")
    for kontainer, jumlah in hitung.items():
        print(f"  {kontainer}: {jumlah}")
    print(flush=True)


def k6(n):
    scale(n)
    HASIL.mkdir(exist_ok=True)
    file_teks = HASIL / f"k6_{n}_replika.txt"
    file_json = HASIL / f"k6_{n}_replika.json"
    docker("rm", "-f", "k6-uji", cek=False, diam=True)

    perintah = ["docker", "run", "-i", "--name", "k6-uji", "--network", "app-net",
                "-e", f"PEAK_VUS={PEAK_VUS}", "grafana/k6", "run",
                "--summary-export=/tmp/hasil.json", "-"]
    with open(ROOT / "tests" / "stress_test.js", "rb") as skrip, \
            open(file_teks, "w", encoding="utf-8") as teks:
        proses = subprocess.Popen(perintah, stdin=skrip, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        for baris in proses.stdout:
            print(baris, end="", flush=True)
            teks.write(baris)
        kode = proses.wait()

    # kode 99 artinya tes selesai tapi ada threshold yang tidak tercapai
    if kode in (0, 99):
        docker("cp", "k6-uji:/tmp/hasil.json", str(file_json), diam=True)
    docker("rm", "-f", "k6-uji", cek=False, diam=True)
    if kode == 0:
        print(f"\nSelesai, semua threshold tercapai. Hasil: results/{file_teks.name}")
    elif kode == 99:
        print(f"\nSelesai, tapi ada threshold yang tidak tercapai. Hasil: results/{file_teks.name}")
    else:
        sys.exit(f"k6 gagal dijalankan (kode {kode})")


def benchmark():
    for n in (1, 2, 3):
        print(f"\n=== {n} replika ===", flush=True)
        k6(n)
        time.sleep(10)

    tabel = ["| Replika | Total request | RPS | Rata-rata (ms) | p(95) (ms) | Error rate |",
             "|---|---|---|---|---|---|"]
    for n in (1, 2, 3):
        m = json.loads((HASIL / f"k6_{n}_replika.json").read_text(encoding="utf-8"))["metrics"]
        req, durasi, gagal = m["http_reqs"], m["http_req_duration"], m["http_req_failed"]
        tabel.append(f"| {n} | {req['count']} | {req['rate']:.1f} | {durasi['avg']:.1f} "
                     f"| {durasi['p(95)']:.1f} | {gagal['value'] * 100:.2f}% |")
    (HASIL / "tabel_k6.md").write_text("\n".join(tabel) + "\n", encoding="utf-8")
    scale(2)
    print("\n".join(tabel))


def immunity():
    HASIL.mkdir(exist_ok=True)
    catatan = []

    def tulis(teks):
        print(teks, flush=True)
        catatan.append(teks)

    tulis("1. Menambah presensi dan mengisi logbook")
    baru = api("POST", "/attendance", {
        "nama_asisten": "Uji Persistensi", "nim_asisten": "888888",
        "modul": time.strftime("Uji data immunity %H%M%S"),
        "tanggal": "2026-01-01", "status_hadir": "Hadir"})["data"]
    api("PUT", f"/logs/{baru['id']}", {"materi": "Data ini harus tetap ada"})
    sebelum = api("GET", f"/logs/{baru['id']}")["data"]
    tulis(json.dumps(sebelum, ensure_ascii=False))

    tulis("\n2. Menghapus paksa semua kontainer backend")
    ids = subprocess.run(["docker", "compose", "ps", "-q", "backend"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.split()
    docker("rm", "-f", *ids)
    tulis("docker rm -f " + " ".join(i[:12] for i in ids))
    try:
        api("GET", "/health")
        tulis("Backend masih menjawab")
    except (urllib.error.URLError, TimeoutError) as e:
        tulis(f"Backend tidak bisa diakses: {e}")

    tulis("\n3. Membangun ulang backend")
    scale(2, build=True)

    tulis("4. Membaca data yang sama dari kontainer baru")
    sesudah = api("GET", f"/logs/{baru['id']}")["data"]
    tulis(json.dumps(sesudah, ensure_ascii=False))
    api("DELETE", f"/attendance/{baru['attendance_id']}")

    lulus = sebelum == sesudah
    tulis("\nLULUS: data sebelum dan sesudah sama persis" if lulus
          else "\nGAGAL: data berubah atau hilang")
    (HASIL / "data_immunity.txt").write_text("\n".join(catatan) + "\n", encoding="utf-8")
    if not lulus:
        sys.exit(1)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    match sys.argv[1:]:
        case ["scale", n] if n.isdigit() and int(n) > 0:
            scale(int(n))
        case ["k6", n] if n.isdigit() and int(n) > 0:
            k6(int(n))
        case ["benchmark"]:
            benchmark()
        case ["immunity"]:
            immunity()
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
