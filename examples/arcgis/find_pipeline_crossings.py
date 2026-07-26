# -*- coding: utf-8 -*-
"""
find_pipeline_crossings.py

ArcGIS (arcpy) script untuk mendeteksi semua titik perpotongan/persilangan
(crossing) antar pipeline (mis. PL1 s.d. PL100) dan mengekspornya sebagai
point feature class + CSV yang berisi:

    - CrossID        : ID unik untuk setiap titik crossing
    - Pipeline_1/_2   : nama/ID kedua pipeline yang saling bersilangan
    - POINT_X/Y       : koordinat crossing pada sistem koordinat data asal
    - Lon_WGS84/Lat_WGS84 : koordinat crossing dalam WGS84 (opsional)
    - Angle_Deg       : sudut persilangan (0-90 derajat, sudut lancip
                         antara kedua pipeline di titik tersebut)
    - CrossType       : "Crossing" (persilangan di tengah jalur) atau
                         "Endpoint" (dua pipeline hanya bertemu di ujung,
                         mis. tie-in/sambungan -- bukan crossing sebenarnya)

Cara pakai
----------
1. Sebagai ArcGIS Pro Script Tool:
   Buat Script Tool dengan 5 parameter (in the order below) dan arahkan ke
   file ini. Parameter akan otomatis terbaca lewat arcpy.GetParameterAsText.
       0. Input Pipelines (Feature Layer / Polyline)
       1. Name Field (Field, mis. "PIPE_NAME" berisi PL1, PL2, ...)
       2. Output Workspace (Workspace / Geodatabase)
       3. Output Feature Class Name (String)
       4. Tangent Sample Distance (Double, satuan peta, mis. 1.0)

2. Sebagai standalone script (dijalankan lewat ArcGIS Python / conda env
   yang punya arcpy):
       - Edit dictionary CONFIG di bawah sesuai data Anda, lalu jalankan:
             python find_pipeline_crossings.py

Catatan
-------
- Skrip ini membandingkan tiap pasang pipeline (i, j) sekali (tanpa
  duplikasi) menggunakan pre-filter bounding box supaya tetap cepat untuk
  ratusan pipeline (mis. 100 pipeline -> maksimum 4950 pasangan).
- Sudut crossing dihitung dari arah tangensial masing-masing pipeline di
  titik crossing (disampling sedikit sebelum & sesudah titik tersebut),
  jadi tetap akurat untuk pipeline yang tidak lurus sempurna.
- Pipeline yang hanya "menyambung" di ujung (tie-in) ditandai CrossType =
  "Endpoint" dan secara default TIDAK dimasukkan ke output utama (karena
  itu bukan crossing), tapi tetap dicatat di CSV terpisah untuk QA. Ubah
  INCLUDE_ENDPOINT_TOUCHES = True jika ingin memasukkannya juga.
"""

import arcpy
import csv
import math
import os


# --------------------------------------------------------------------------
# KONFIGURASI (dipakai saat dijalankan sebagai standalone script; jika
# dijalankan sebagai Script Tool, parameter dari toolbox akan menimpanya)
# --------------------------------------------------------------------------
CONFIG = {
    "pipeline_fc": r"C:\GIS\Pipelines.gdb\Pipelines",   # input polyline FC
    "name_field": "PIPE_NAME",                          # kolom nama, isi PL1..PL100
    "out_workspace": r"C:\GIS\Pipelines.gdb",
    "out_fc_name": "Pipeline_Crossings",
    "tangent_sample_dist": 1.0,   # satuan peta, untuk sampling arah garis
}

# Titik yang hanya bertemu di ujung pipeline (tie-in) dianggap "Endpoint",
# bukan crossing sungguhan. True = tetap masukkan ke output utama juga.
INCLUDE_ENDPOINT_TOUCHES = False

# Toleransi (satuan peta) untuk menganggap sebuah titik berada di ujung line
ENDPOINT_TOLERANCE = 0.01


def get_params():
    """Baca parameter dari Script Tool jika tersedia, jika tidak pakai CONFIG."""
    if arcpy.GetArgumentCount() >= 5:
        return {
            "pipeline_fc": arcpy.GetParameterAsText(0),
            "name_field": arcpy.GetParameterAsText(1),
            "out_workspace": arcpy.GetParameterAsText(2),
            "out_fc_name": arcpy.GetParameterAsText(3),
            "tangent_sample_dist": float(arcpy.GetParameterAsText(4)),
        }
    return CONFIG


def iter_points(geom):
    """Yield tiap Point dari geometry Multipoint/Polyline/Polygon hasil intersect."""
    for part in geom:
        if isinstance(part, arcpy.Point):
            yield part
        elif part is not None:
            for pnt in part:
                if pnt is not None:
                    yield pnt


def line_direction_at_point(line_geom, point_geom, sample_dist):
    """
    Mengembalikan arah (derajat, 0-180) dari `line_geom` pada lokasi
    terdekat dengan `point_geom`, dihitung dengan mengambil dua titik
    sedikit sebelum & sesudah sepanjang garis lalu menghitung vektornya.
    Tetap berfungsi untuk garis yang tidak lurus sempurna (banyak vertex).
    """
    length = line_geom.length
    point, dist_along, _, _ = line_geom.queryPointAndDistance(point_geom)

    d1 = max(0.0, dist_along - sample_dist)
    d2 = min(length, dist_along + sample_dist)

    if d2 - d1 < 1e-9:
        # Garis sangat pendek dibanding sample_dist -> pakai fraksi panjang garis
        d1 = max(0.0, dist_along - length * 0.01)
        d2 = min(length, dist_along + length * 0.01)

    p1 = line_geom.positionAlongLine(d1).firstPoint
    p2 = line_geom.positionAlongLine(d2).firstPoint

    angle = math.degrees(math.atan2(p2.Y - p1.Y, p2.X - p1.X))
    return angle % 180.0, dist_along, length


def crossing_angle(angle_a, angle_b):
    """Sudut lancip (0-90 derajat) antara dua arah garis (masing2 0-180 derajat)."""
    diff = abs(angle_a - angle_b)
    if diff > 90.0:
        diff = 180.0 - diff
    return diff


def is_endpoint(dist_along, length, tolerance):
    return dist_along <= tolerance or dist_along >= (length - tolerance)


def create_output_fc(out_workspace, out_fc_name, spatial_ref):
    out_fc = os.path.join(out_workspace, out_fc_name)
    if arcpy.Exists(out_fc):
        arcpy.management.Delete(out_fc)

    arcpy.management.CreateFeatureclass(
        out_workspace, out_fc_name, "POINT", spatial_reference=spatial_ref
    )
    arcpy.management.AddField(out_fc, "CrossID", "LONG")
    arcpy.management.AddField(out_fc, "Pipeline_1", "TEXT", field_length=100)
    arcpy.management.AddField(out_fc, "Pipeline_2", "TEXT", field_length=100)
    arcpy.management.AddField(out_fc, "POINT_X", "DOUBLE")
    arcpy.management.AddField(out_fc, "POINT_Y", "DOUBLE")
    arcpy.management.AddField(out_fc, "Lon_WGS84", "DOUBLE")
    arcpy.management.AddField(out_fc, "Lat_WGS84", "DOUBLE")
    arcpy.management.AddField(out_fc, "Angle_Deg", "DOUBLE")
    arcpy.management.AddField(out_fc, "CrossType", "TEXT", field_length=20)
    return out_fc


def find_crossings(pipeline_fc, name_field, tangent_sample_dist):
    """Mengembalikan list of dict, satu per titik crossing, dan spatial reference."""
    desc = arcpy.da.Describe(pipeline_fc)
    sr = desc["spatialReference"]
    wgs84 = arcpy.SpatialReference(4326)

    pipelines = []
    with arcpy.da.SearchCursor(pipeline_fc, [name_field, "SHAPE@"]) as cur:
        for name, shape in cur:
            if shape is not None:
                pipelines.append((name, shape))

    arcpy.AddMessage("Loaded {} pipelines.".format(len(pipelines)))

    results = []
    n = len(pipelines)
    for i in range(n):
        name_a, shape_a = pipelines[i]
        ext_a = shape_a.extent
        for j in range(i + 1, n):
            name_b, shape_b = pipelines[j]
            ext_b = shape_b.extent

            # Pre-filter murah pakai bounding box sebelum uji geometri sebenarnya
            if (
                ext_a.XMax < ext_b.XMin
                or ext_a.XMin > ext_b.XMax
                or ext_a.YMax < ext_b.YMin
                or ext_a.YMin > ext_b.YMax
            ):
                continue

            if shape_a.disjoint(shape_b):
                continue

            intersection = shape_a.intersect(shape_b, 1)  # 1 = esriGeometryPoint
            if intersection is None or intersection.pointCount == 0:
                continue

            for pnt in iter_points(intersection):
                point_geom = arcpy.PointGeometry(pnt, sr)

                ang_a, dist_a, len_a = line_direction_at_point(
                    shape_a, point_geom, tangent_sample_dist
                )
                ang_b, dist_b, len_b = line_direction_at_point(
                    shape_b, point_geom, tangent_sample_dist
                )
                ang = crossing_angle(ang_a, ang_b)

                cross_type = "Crossing"
                if is_endpoint(dist_a, len_a, ENDPOINT_TOLERANCE) or is_endpoint(
                    dist_b, len_b, ENDPOINT_TOLERANCE
                ):
                    cross_type = "Endpoint"

                lon, lat = None, None
                if sr is not None and sr.factoryCode != wgs84.factoryCode:
                    wgs_pt = point_geom.projectAs(wgs84)
                    lon, lat = wgs_pt.firstPoint.X, wgs_pt.firstPoint.Y
                else:
                    lon, lat = pnt.X, pnt.Y

                results.append(
                    {
                        "pipeline_1": name_a,
                        "pipeline_2": name_b,
                        "x": pnt.X,
                        "y": pnt.Y,
                        "lon": lon,
                        "lat": lat,
                        "angle_deg": ang,
                        "cross_type": cross_type,
                        "point_geom": point_geom,
                    }
                )

    return results, sr


def write_csv(results, csv_path):
    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "CrossID",
                "Pipeline_1",
                "Pipeline_2",
                "POINT_X",
                "POINT_Y",
                "Lon_WGS84",
                "Lat_WGS84",
                "Angle_Deg",
                "CrossType",
            ]
        )
        for idx, r in enumerate(results, start=1):
            writer.writerow(
                [
                    idx,
                    r["pipeline_1"],
                    r["pipeline_2"],
                    r["x"],
                    r["y"],
                    r["lon"],
                    r["lat"],
                    round(r["angle_deg"], 2),
                    r["cross_type"],
                ]
            )


def main():
    params = get_params()
    pipeline_fc = params["pipeline_fc"]
    name_field = params["name_field"]
    out_workspace = params["out_workspace"]
    out_fc_name = params["out_fc_name"]
    tangent_sample_dist = params["tangent_sample_dist"]

    if not arcpy.Exists(pipeline_fc):
        raise RuntimeError(
            "Input pipeline feature class tidak ditemukan: {}".format(pipeline_fc)
        )

    results, sr = find_crossings(pipeline_fc, name_field, tangent_sample_dist)
    arcpy.AddMessage("Ditemukan {} titik crossing (termasuk endpoint touches).".format(len(results)))

    if not INCLUDE_ENDPOINT_TOUCHES:
        main_results = [r for r in results if r["cross_type"] == "Crossing"]
    else:
        main_results = results

    out_fc = create_output_fc(out_workspace, out_fc_name, sr)
    fields = [
        "SHAPE@",
        "CrossID",
        "Pipeline_1",
        "Pipeline_2",
        "POINT_X",
        "POINT_Y",
        "Lon_WGS84",
        "Lat_WGS84",
        "Angle_Deg",
        "CrossType",
    ]
    with arcpy.da.InsertCursor(out_fc, fields) as icur:
        for idx, r in enumerate(main_results, start=1):
            icur.insertRow(
                (
                    r["point_geom"],
                    idx,
                    r["pipeline_1"],
                    r["pipeline_2"],
                    r["x"],
                    r["y"],
                    r["lon"],
                    r["lat"],
                    round(r["angle_deg"], 2),
                    r["cross_type"],
                )
            )

    arcpy.AddMessage("Output feature class: {}".format(out_fc))
    arcpy.AddMessage(
        "  -> {} 'Crossing' | {} 'Endpoint' (tie-in, {})".format(
            len([r for r in results if r["cross_type"] == "Crossing"]),
            len([r for r in results if r["cross_type"] == "Endpoint"]),
            "termasuk di output" if INCLUDE_ENDPOINT_TOUCHES else "TIDAK termasuk di output",
        )
    )

    csv_path = os.path.join(
        out_workspace if os.path.isdir(out_workspace) else os.path.dirname(out_workspace),
        out_fc_name + ".csv",
    )
    try:
        write_csv(results, csv_path)
        arcpy.AddMessage("CSV report (semua titik, termasuk Endpoint): {}".format(csv_path))
    except OSError as e:
        arcpy.AddWarning("Gagal menulis CSV report: {}".format(e))

    return out_fc


if __name__ == "__main__":
    main()
