# Pipeline Crossing Finder (ArcGIS / arcpy)

Script `find_pipeline_crossings.py` mendeteksi semua titik persilangan
(crossing) antar ratusan pipeline (mis. PL1 - PL100) dalam satu feature
class polyline, lalu menghasilkan:

- **Point feature class** berisi setiap titik crossing dengan field:
  `CrossID`, `Pipeline_1`, `Pipeline_2`, `POINT_X`, `POINT_Y`,
  `Lon_WGS84`, `Lat_WGS84`, `Angle_Deg`, `CrossType`.
- **CSV report** (semua titik, termasuk tie-in/endpoint) di samping
  output feature class, untuk dibuka di Excel.

`Angle_Deg` adalah sudut lancip (0-90 derajat) antara dua pipeline pada
titik crossing tersebut, dihitung dari arah tangensial masing-masing
garis di titik itu (bukan cuma garis lurus antar dua vertex, jadi tetap
akurat untuk pipeline yang berbelok).

`CrossType` membedakan:
- `Crossing` — dua pipeline benar-benar bersilangan di tengah jalur.
- `Endpoint` — dua pipeline hanya bertemu di ujung (tie-in/sambungan),
  bukan crossing sungguhan. Secara default titik ini tidak dimasukkan ke
  feature class output utama (tapi tetap tercatat di CSV). Ubah
  `INCLUDE_ENDPOINT_TOUCHES = True` di dalam script kalau mau tetap
  dimasukkan.

## Cara pakai

### Opsi 1 — Script Tool di ArcGIS Pro
1. Tambahkan `find_pipeline_crossings.py` sebagai Script Tool baru di
   toolbox project Anda.
2. Buat 5 parameter sesuai urutan ini:
   1. `Input Pipelines` (Feature Layer, polyline)
   2. `Name Field` (Field dari layer di atas, isinya PL1, PL2, ...)
   3. `Output Workspace` (Workspace / File/Geodatabase)
   4. `Output Feature Class Name` (String)
   5. `Tangent Sample Distance` (Double, satuan peta, contoh: `1.0`)
3. Jalankan tool-nya dari ArcGIS Pro seperti biasa.

### Opsi 2 — Standalone script
1. Edit dictionary `CONFIG` di bagian atas file (path input, nama field,
   output workspace/nama feature class, dan `tangent_sample_dist`).
2. Jalankan dengan Python bawaan ArcGIS Pro (yang sudah punya `arcpy`):
   ```
   "C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe" find_pipeline_crossings.py
   ```

## Catatan performa
Untuk 100 pipeline, script membandingkan tiap pasang tanpa duplikasi
(maks. 4.950 pasangan) dengan pre-filter bounding box sebelum uji
geometri sebenarnya (`disjoint` + `intersect`), sehingga tetap cepat
walau jumlah pipeline ratusan.

## Catatan lain
- Script ini tidak mendeteksi self-crossing (satu pipeline yang
  bersilangan dengan dirinya sendiri karena rute berputar). Bisa
  ditambahkan sebagai enhancement jika dibutuhkan.
- Pipeline yang overlap sejajar (collinear, berhimpit di satu ruas)
  tidak dilaporkan sebagai titik crossing (karena itu bukan titik,
  melainkan garis) — perlu penanganan terpisah kalau kasus ini relevan
  di data Anda.
