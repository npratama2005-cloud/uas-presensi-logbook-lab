import socket
from datetime import date, datetime, timedelta, timezone

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

import db

CONTAINER_ID = socket.gethostname()
WIB = timezone(timedelta(hours=7))

STATUS_HADIR = ("Hadir", "Izin", "Sakit", "Alpha")

# status sekarang -> status berikutnya yang boleh
ALUR_STATUS = {
    "Draft": ("Diajukan",),
    "Diajukan": ("Disetujui", "Perlu Revisi"),
    "Perlu Revisi": ("Diajukan",),
    "Disetujui": (),
}

MAKS_ID = 2**63 - 1

SELECT_LOG = """
    SELECT l.id, l.attendance_id, l.materi, l.kendala, l.catatan_koreksi,
           l.status, l.created_at, l.updated_at,
           a.nama_asisten, a.nim_asisten, a.modul, a.tanggal, a.status_hadir,
           a.container_id AS dicatat_oleh
    FROM logs l JOIN attendance a ON a.id = l.attendance_id
"""

app = Flask(__name__)
app.json.sort_keys = False
app.json.ensure_ascii = False


class ApiError(Exception):
    def __init__(self, pesan, kode=400):
        super().__init__(pesan)
        self.pesan = pesan
        self.kode = kode


def balas(isi, kode=200):
    return jsonify({"container_id": CONTAINER_ID, **isi}), kode


@app.after_request
def tandai_kontainer(resp):
    resp.headers["X-Handled-By"] = CONTAINER_ID
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.errorhandler(ApiError)
def error_api(e):
    return balas({"error": e.pesan}, e.kode)


@app.errorhandler(HTTPException)
def error_http(e):
    pesan = {
        404: "Alamat tidak ditemukan",
        405: "Method tidak didukung untuk alamat ini",
    }.get(e.code, e.description)
    return balas({"error": pesan}, e.code)


@app.errorhandler(Exception)
def error_lain(e):
    app.logger.exception("error tidak terduga")
    return balas({"error": "Terjadi kesalahan di server"}, 500)


def sekarang():
    return datetime.now(WIB).isoformat(timespec="seconds")


def ambil_json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Body harus berupa objek JSON")
    return data


def ambil_teks(data, field, maks, wajib=False):
    nilai = data.get(field, "")
    if not isinstance(nilai, str):
        raise ApiError(f"{field} harus berupa teks")
    try:
        nilai.encode("utf-8")
    except UnicodeEncodeError:
        raise ApiError(f"{field} berisi karakter yang tidak valid") from None
    nilai = nilai.strip()
    if wajib and not nilai:
        raise ApiError(f"{field} wajib diisi")
    if len(nilai) > maks:
        raise ApiError(f"{field} maksimal {maks} karakter")
    return nilai


def ambil_angka(nama, bawaan, minimal, maksimal):
    nilai = request.args.get(nama, str(bawaan))
    if not (nilai.isascii() and nilai.isdigit() and len(nilai) < 12):
        raise ApiError(f"{nama} harus berupa angka")
    if not minimal <= int(nilai) <= maksimal:
        raise ApiError(f"{nama} harus antara {minimal} dan {maksimal}")
    return int(nilai)


def cari_log(conn, log_id):
    row = None
    if log_id <= MAKS_ID:
        row = conn.execute(SELECT_LOG + " WHERE l.id = ?", (log_id,)).fetchone()
    if row is None:
        raise ApiError(f"Logbook dengan id {log_id} tidak ditemukan", 404)
    return dict(row)


@app.get("/health")
def health():
    db.connect().execute("SELECT 1 FROM attendance LIMIT 1").fetchone()
    return balas({"status": "ok"})


@app.get("/attendance")
def daftar_presensi():
    limit = ambil_angka("limit", 50, 1, 200)
    offset = ambil_angka("offset", 0, 0, 10**9)
    conn = db.connect()
    total = conn.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
    rows = conn.execute(
        """SELECT a.*, l.id AS log_id, l.status AS status_log
           FROM attendance a LEFT JOIN logs l ON l.attendance_id = a.id
           ORDER BY a.id DESC LIMIT ? OFFSET ?""",
        (limit, offset),
    ).fetchall()
    return balas({"total": total, "data": [dict(r) for r in rows]})


@app.post("/attendance")
def catat_presensi():
    data = ambil_json()
    nama = ambil_teks(data, "nama_asisten", 100, wajib=True)
    nim = ambil_teks(data, "nim_asisten", 20, wajib=True)
    modul = ambil_teks(data, "modul", 100, wajib=True)
    tanggal = ambil_teks(data, "tanggal", 10, wajib=True)
    status_hadir = ambil_teks(data, "status_hadir", 10, wajib=True)
    materi = ambil_teks(data, "materi", 2000)
    kendala = ambil_teks(data, "kendala", 2000)

    if not (nim.isascii() and nim.isdigit()):
        raise ApiError("nim_asisten hanya boleh berisi angka")
    try:
        if date.fromisoformat(tanggal).isoformat() != tanggal:
            raise ValueError
    except ValueError:
        raise ApiError("tanggal harus valid dengan format YYYY-MM-DD") from None
    if status_hadir not in STATUS_HADIR:
        raise ApiError("status_hadir harus salah satu dari: " + ", ".join(STATUS_HADIR))

    waktu = sekarang()
    with db.write() as conn:
        sudah_ada = conn.execute(
            "SELECT 1 FROM attendance WHERE nim_asisten = ? AND modul = ? AND tanggal = ?",
            (nim, modul, tanggal),
        ).fetchone()
        if sudah_ada:
            raise ApiError("Presensi untuk NIM, modul, dan tanggal ini sudah dicatat")
        presensi_id = conn.execute(
            """INSERT INTO attendance
               (nama_asisten, nim_asisten, modul, tanggal, status_hadir, container_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (nama, nim, modul, tanggal, status_hadir, CONTAINER_ID, waktu),
        ).lastrowid
        log_id = conn.execute(
            """INSERT INTO logs (attendance_id, materi, kendala, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?)""",
            (presensi_id, materi, kendala, waktu, waktu),
        ).lastrowid
        log = cari_log(conn, log_id)
    return balas({"message": "Presensi dicatat, logbook Draft dibuat", "data": log}, 201)


@app.delete("/attendance/<int:presensi_id>")
def hapus_presensi(presensi_id):
    # logbook ikut terhapus lewat ON DELETE CASCADE
    jumlah = 0
    if presensi_id <= MAKS_ID:
        with db.write() as conn:
            jumlah = conn.execute(
                "DELETE FROM attendance WHERE id = ?", (presensi_id,)
            ).rowcount
    if jumlah == 0:
        raise ApiError(f"Presensi dengan id {presensi_id} tidak ditemukan", 404)
    return balas({"message": "Presensi dan logbooknya dihapus"})


@app.get("/logs")
def daftar_log():
    status = request.args.get("status", "")
    if status and status not in ALUR_STATUS:
        raise ApiError("status harus salah satu dari: " + ", ".join(ALUR_STATUS))
    limit = ambil_angka("limit", 50, 1, 200)
    offset = ambil_angka("offset", 0, 0, 10**9)

    conn = db.connect()
    per_status = dict.fromkeys(ALUR_STATUS, 0)
    for r in conn.execute("SELECT status, COUNT(*) AS n FROM logs GROUP BY status"):
        per_status[r["status"]] = r["n"]

    where, params = (" WHERE l.status = ?", [status]) if status else ("", [])
    rows = conn.execute(
        SELECT_LOG + where + " ORDER BY l.id DESC LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return balas({
        "total": per_status[status] if status else sum(per_status.values()),
        "per_status": per_status,
        "data": [dict(r) for r in rows],
    })


@app.get("/logs/<int:log_id>")
def detail_log(log_id):
    return balas({"data": cari_log(db.connect(), log_id)})


@app.put("/logs/<int:log_id>")
def ubah_log(log_id):
    data = ambil_json()
    isi = {
        f: ambil_teks(data, f, 2000)
        for f in ("materi", "kendala", "catatan_koreksi")
        if f in data
    }
    status_baru = data.get("status")
    if not isi and status_baru is None:
        raise ApiError("Isi minimal satu dari: materi, kendala, catatan_koreksi, status")
    if status_baru is not None and status_baru not in list(ALUR_STATUS):
        raise ApiError("status harus salah satu dari: " + ", ".join(ALUR_STATUS))

    with db.write() as conn:
        log = cari_log(conn, log_id)
        status_lama = log["status"]

        if status_lama == "Disetujui":
            raise ApiError("Logbook yang sudah Disetujui tidak bisa diubah lagi")
        if status_baru is not None and status_baru not in ALUR_STATUS[status_lama]:
            raise ApiError(f"Status tidak bisa berubah dari {status_lama} ke {status_baru}")
        if status_lama == "Diajukan" and ("materi" in isi or "kendala" in isi):
            raise ApiError("Materi dan kendala tidak bisa diedit selama logbook sedang Diajukan")
        if "catatan_koreksi" in isi and status_baru != "Perlu Revisi":
            raise ApiError("catatan_koreksi hanya diisi saat status diubah ke Perlu Revisi")
        if status_baru == "Perlu Revisi" and not isi.get("catatan_koreksi"):
            raise ApiError("catatan_koreksi wajib diisi saat meminta revisi")

        baru = {**log, **isi, "status": status_baru or status_lama}
        if baru["status"] == "Diajukan" and not baru["materi"]:
            raise ApiError("Materi wajib diisi sebelum logbook diajukan")

        conn.execute(
            """UPDATE logs SET materi = ?, kendala = ?, catatan_koreksi = ?,
                               status = ?, updated_at = ? WHERE id = ?""",
            (baru["materi"], baru["kendala"], baru["catatan_koreksi"],
             baru["status"], sekarang(), log_id),
        )
        log = cari_log(conn, log_id)
    return balas({"message": "Logbook diperbarui", "data": log})


@app.delete("/logs/<int:log_id>")
def hapus_log(log_id):
    # presensinya sengaja dibiarkan sebagai bukti kehadiran
    with db.write() as conn:
        cari_log(conn, log_id)
        conn.execute("DELETE FROM logs WHERE id = ?", (log_id,))
    return balas({"message": "Logbook dihapus, data presensi tetap ada"})


db.init()
