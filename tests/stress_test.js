import http from 'k6/http';
import { check, sleep } from 'k6';

// Dari kontainer k6, Nginx dipanggil lewat nama service di app-net.
const BASE = __ENV.BASE_URL || 'http://nginx';
const PUNCAK = Number(__ENV.PEAK_VUS || 50);
const NAMA_UJI = 'K6 Uji Beban';
const JSON_HEADER = { headers: { 'Content-Type': 'application/json' } };

export const options = {
  stages: [
    { duration: '15s', target: Math.ceil(PUNCAK * 0.4) },
    { duration: '20s', target: PUNCAK },
    { duration: '40s', target: PUNCAK },
    { duration: '10s', target: 0 },
  ],
  thresholds: {
    http_req_duration: ['p(95)<300'],
    http_req_failed: ['rate<0.01'],
    checks: ['rate>0.99'],
  },
};

function presensi(modul) {
  return JSON.stringify({
    nama_asisten: NAMA_UJI,
    nim_asisten: '999999',
    modul,
    tanggal: '2026-01-01',
    status_hadir: 'Hadir',
  });
}

// Data awal yang sama untuk setiap pengujian, supaya isi GET /logs sebanding.
export function setup() {
  hapusDataUji();
  for (let i = 1; i <= 20; i++) {
    http.post(`${BASE}/attendance`, presensi(`Data awal ${i}`), JSON_HEADER);
  }
}

export default function () {
  const daftar = http.get(`${BASE}/logs?limit=20`);
  check(daftar, {
    'GET /logs 200': (r) => r.status === 200,
    'ada X-Handled-By': (r) => !!r.headers['X-Handled-By'],
  });

  // sekitar 1 dari 5 iterasi juga menulis: catat, isi logbook, lalu hapus
  if (Math.random() < 0.2) {
    const baru = http.post(`${BASE}/attendance`, presensi(`VU ${__VU} iterasi ${__ITER}`), JSON_HEADER);
    if (check(baru, { 'POST /attendance 201': (r) => r.status === 201 })) {
      const log = baru.json('data');
      const ubah = http.put(
        `${BASE}/logs/${log.id}`,
        JSON.stringify({ materi: 'Materi uji beban', status: 'Diajukan' }),
        JSON_HEADER,
      );
      check(ubah, { 'PUT /logs 200': (r) => r.status === 200 });

      const hapus = http.del(`${BASE}/attendance/${log.attendance_id}`);
      check(hapus, { 'DELETE /attendance 200': (r) => r.status === 200 });
    }
  }
  sleep(0.1);
}

export function teardown() {
  hapusDataUji();
}

function hapusDataUji() {
  const uji = [];
  for (let offset = 0; ; offset += 200) {
    const data = http.get(`${BASE}/attendance?limit=200&offset=${offset}`).json('data') || [];
    uji.push(...data.filter((p) => p.nama_asisten === NAMA_UJI));
    if (data.length < 200) break;
  }
  uji.forEach((p) => http.del(`${BASE}/attendance/${p.id}`));
}
