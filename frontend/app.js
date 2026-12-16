'use strict';

const PER_HALAMAN = 20;
const STATUS = ['Draft', 'Diajukan', 'Perlu Revisi', 'Disetujui'];

const LABEL = {
  nama_asisten: 'Nama asisten',
  nim_asisten: 'NIM',
  modul: 'Modul',
  tanggal: 'Tanggal',
  status_hadir: 'Kehadiran',
  catatan_koreksi: 'Catatan koreksi',
};

const $ = (id) => document.getElementById(id);
const state = { tab: 'logs', status: '', offset: 0, total: 0, permintaan: 0 };
const jumlahRequest = new Map();

// ---------- komunikasi dengan API ----------

async function api(method, url, body) {
  let res;
  try {
    res = await fetch(url, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error('Server tidak bisa dihubungi. Cek apakah kontainernya jalan.');
  }
  catatKontainer(res.headers.get('X-Handled-By'));
  const data = await res.json().catch(() => null);
  if (!res.ok || !data) {
    const teks = (data && data.error) || `Permintaan gagal (HTTP ${res.status})`;
    // pesan dari API memakai nama field, di layar diganti labelnya
    throw new Error(teks.replace(/^[a-z_]+/, (f) => LABEL[f] || f));
  }
  return data;
}

function catatKontainer(id) {
  if (!id) return;
  jumlahRequest.set(id, (jumlahRequest.get(id) || 0) + 1);
  $('kontainer').textContent = id;
  $('riwayat').replaceChildren(
    ...[...jumlahRequest].map(([k, n]) => el('span', {}, `${k.slice(0, 6)}: ${n}x`)),
  );
}

// ---------- bantuan tampilan ----------

function el(tag, props = {}, ...anak) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...anak);
  return node;
}

function tombol(teks, aksi, className = '') {
  return el('button', { type: 'button', className, onclick: aksi }, teks);
}

let timerPesan;
function tampilPesan(teks, gagal = false) {
  const p = $('pesan');
  p.textContent = teks;
  p.classList.toggle('gagal', gagal);
  p.hidden = false;
  clearTimeout(timerPesan);
  timerPesan = setTimeout(() => { p.hidden = true; }, gagal ? 8000 : 4000);
}

function tanggalIndo(iso) {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(y, m - 1, d).toLocaleDateString('id-ID', {
    day: 'numeric', month: 'long', year: 'numeric',
  });
}

// ---------- dialog (edit, revisi, konfirmasi) ----------

let simpanDialog = null;

function bukaDialog({ judul, teks = '', fields = [], ok, simpan }) {
  $('dialog-judul').textContent = judul;
  $('dialog-teks').textContent = teks;
  $('dialog-error').textContent = '';
  $('dialog-ok').textContent = ok;
  $('dialog-field').replaceChildren(
    ...fields.map((f) => el('label', {}, f.label,
      el('textarea', { name: f.name, value: f.value || '', maxLength: 2000 }))),
  );
  simpanDialog = simpan;
  $('dialog').showModal();
}

$('dialog-batal').onclick = () => $('dialog').close();

$('form-dialog').onsubmit = async (e) => {
  e.preventDefault();
  const isi = Object.fromEntries(new FormData(e.target));
  $('dialog-ok').disabled = true;
  try {
    const hasil = await simpanDialog(isi);
    $('dialog').close();
    tampilPesan(hasil.message);
    await muat();
  } catch (err) {
    $('dialog-error').textContent = err.message;
  } finally {
    $('dialog-ok').disabled = false;
  }
};

// ---------- aksi logbook ----------

async function ubahStatus(log, status) {
  try {
    await api('PUT', `/logs/${log.id}`, { status });
    tampilPesan(`Status logbook sekarang ${status}`);
  } catch (err) {
    tampilPesan(err.message, true);
  }
  await muat();
}

function editLog(log) {
  bukaDialog({
    judul: 'Isi logbook',
    teks: `${log.nama_asisten}, ${log.modul}`,
    fields: [
      { name: 'materi', label: 'Materi', value: log.materi },
      { name: 'kendala', label: 'Kendala', value: log.kendala },
    ],
    ok: 'Simpan',
    simpan: (isi) => api('PUT', `/logs/${log.id}`, isi),
  });
}

function mintaRevisi(log) {
  bukaDialog({
    judul: 'Minta revisi',
    teks: `${log.nama_asisten}, ${log.modul}`,
    fields: [{ name: 'catatan_koreksi', label: 'Catatan koreksi' }],
    ok: 'Kirim ke asisten',
    simpan: (isi) => api('PUT', `/logs/${log.id}`, { ...isi, status: 'Perlu Revisi' }),
  });
}

function hapusLog(log) {
  bukaDialog({
    judul: 'Hapus logbook ini?',
    teks: `${log.nama_asisten}, ${log.modul}\nData presensinya tetap tersimpan.`,
    ok: 'Hapus logbook',
    simpan: () => api('DELETE', `/logs/${log.id}`),
  });
}

function hapusPresensi(p) {
  bukaDialog({
    judul: 'Hapus presensi ini?',
    teks: `${p.nama_asisten}, ${p.modul}\nLogbook yang terhubung ikut terhapus.`,
    ok: 'Hapus presensi',
    simpan: () => api('DELETE', `/attendance/${p.id}`),
  });
}

// hanya aksi yang boleh menurut alur status yang ditampilkan
function aksiLog(log) {
  const hapus = tombol('Hapus', () => hapusLog(log), 'hapus');
  const edit = tombol(log.materi ? 'Edit' : 'Isi logbook', () => editLog(log));
  switch (log.status) {
    case 'Draft':
    case 'Perlu Revisi': {
      const ajukan = tombol('Ajukan', () => ubahStatus(log, 'Diajukan'), 'utama');
      ajukan.disabled = !log.materi;
      if (!log.materi) ajukan.title = 'Isi materi dulu';
      return [edit, ajukan, hapus];
    }
    case 'Diajukan':
      return [
        tombol('Setujui', () => ubahStatus(log, 'Disetujui'), 'utama'),
        tombol('Minta revisi', () => mintaRevisi(log)),
        hapus,
      ];
    default:
      return [hapus];
  }
}

// ---------- daftar ----------

function labelStatus(teks) {
  const s = el('span', { className: 'status' }, teks);
  s.dataset.status = teks;
  return s;
}

function kartu(data, status, rincian, aksi) {
  const dl = el('dl');
  for (const [k, v] of rincian) dl.append(el('dt', {}, k), el('dd', {}, v));
  return el('article', { className: 'kartu' },
    el('div', { className: 'kartu-atas' },
      el('div', {},
        el('h3', {}, data.modul),
        el('div', { className: 'meta' },
          `${data.nama_asisten} (${data.nim_asisten}), ${tanggalIndo(data.tanggal)}, ${data.status_hadir}`)),
      status),
    dl,
    el('div', { className: 'aksi' }, ...aksi));
}

function kartuLog(log) {
  const rincian = [['Materi', log.materi || 'Belum diisi'], ['Kendala', log.kendala || '-']];
  if (log.catatan_koreksi) rincian.push(['Koreksi', log.catatan_koreksi]);
  return kartu(log, labelStatus(log.status), rincian, aksiLog(log));
}

function kartuPresensi(p) {
  return kartu(p, labelStatus(p.status_hadir),
    [['Logbook', p.status_log || 'Sudah dihapus'], ['Dicatat di', p.container_id]],
    [tombol('Hapus', () => hapusPresensi(p), 'hapus')]);
}

function isiFilter(perStatus) {
  const semua = STATUS.reduce((n, s) => n + perStatus[s], 0);
  $('filter').replaceChildren(
    el('option', { value: '' }, `Semua (${semua})`),
    ...STATUS.map((s) => el('option', { value: s }, `${s} (${perStatus[s]})`)),
  );
  $('filter').value = state.status;
}

async function muat() {
  const nomor = ++state.permintaan;
  const query = new URLSearchParams({ limit: PER_HALAMAN, offset: state.offset });
  if (state.tab === 'logs' && state.status) query.set('status', state.status);

  let hasil;
  try {
    hasil = await api('GET', `/${state.tab}?${query}`);
  } catch (err) {
    if (nomor === state.permintaan) tampilPesan(err.message, true);
    return;
  }
  if (nomor !== state.permintaan) return; // sudah ada permintaan yang lebih baru

  if (!hasil.data.length && state.offset > 0) {
    state.offset = Math.max(0, state.offset - PER_HALAMAN);
    return muat();
  }

  state.total = hasil.total;
  if (hasil.per_status) isiFilter(hasil.per_status);
  const buat = state.tab === 'logs' ? kartuLog : kartuPresensi;
  $('isi').replaceChildren(...(hasil.data.length
    ? hasil.data.map(buat)
    : [el('p', { className: 'kosong' }, state.status && state.tab === 'logs'
      ? `Tidak ada logbook berstatus ${state.status}.`
      : 'Belum ada data. Catat presensi lewat form untuk memulai.')]));

  const akhir = state.offset + hasil.data.length;
  $('info-halaman').textContent = state.total ? `${state.offset + 1}-${akhir} dari ${state.total}` : '';
  $('sebelum').hidden = $('sesudah').hidden = state.total <= PER_HALAMAN;
  $('sebelum').disabled = state.offset === 0;
  $('sesudah').disabled = akhir >= state.total;
}

// ---------- event ----------

$('form-presensi').onsubmit = async (e) => {
  e.preventDefault();
  const form = e.target;
  const kirim = form.querySelector('button');
  kirim.disabled = true;
  try {
    const hasil = await api('POST', '/attendance', Object.fromEntries(new FormData(form)));
    tampilPesan(hasil.message);
    form.modul.value = '';
    state.offset = 0;
    state.status = '';
    await muat();
  } catch (err) {
    tampilPesan(err.message, true);
  } finally {
    kirim.disabled = false;
  }
};

document.querySelectorAll('[data-tab]').forEach((b) => {
  b.onclick = () => {
    state.tab = b.dataset.tab;
    state.offset = 0;
    document.querySelectorAll('[data-tab]').forEach((x) => x.setAttribute('aria-pressed', x === b));
    $('wadah-filter').hidden = state.tab !== 'logs';
    muat();
  };
});

$('filter').onchange = (e) => { state.status = e.target.value; state.offset = 0; muat(); };
$('muat').onclick = muat;
$('sebelum').onclick = () => { state.offset = Math.max(0, state.offset - PER_HALAMAN); muat(); };
$('sesudah').onclick = () => { state.offset += PER_HALAMAN; muat(); };

const hariIni = new Date();
hariIni.setMinutes(hariIni.getMinutes() - hariIni.getTimezoneOffset());
$('form-presensi').tanggal.value = hariIni.toISOString().slice(0, 10);

muat();
