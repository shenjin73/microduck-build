"""Build v19 integrated head kit (all 7 printable parts + combined Bambu 3MF + assembly preview).

Included parts (all exported as standalone STLs and combined into 头部全套7件_v19_打印工程.3mf):
  1. 外头盖_M3下挂避让_圆孔穹顶_v19.stl     (smooth C2 convex dome, no front notch, no forehead leftover slots, 3x2 Ø6mm side holes)
  2. 头部集成板_前扩12mm_v19.stl             (v18 12mm front-extended lower board plate)
  3. 下巴_前扩12mm_v19.stl                   (FT-fix / 嘴巴.stl extended +12mm at CUT=-38.5 matching shell & bottom plate)
  4. 头部集成盖_v19.stl                      (motor support bracket, laid flat on largest base for printing)
  5. 眼睛_10p5mm防护螺丝固定_v19.stl         (camera eye ring, flat on Z=0)
  6. 鸭脸_主板M2p5打印螺纹_v19.stl           (duck face plate, front face flat on Z=0 for printing)
  7. 下挂M3护网_1p2mm_v19.stl                (1.2mm optional top M3 fan guard)
"""

from pathlib import Path
import hashlib
import io
import json
import uuid
import zipfile
import xml.etree.ElementTree as ET

import manifold3d as md
import numpy as np
from scipy.spatial import cKDTree
import trimesh

HERE = Path(__file__).resolve().parent
HEAD_DIR = HERE.parent
V8 = HEAD_DIR / '主板M2p5打印螺纹_v8'
V14 = HEAD_DIR / '连续封闭风扇座_M2_v14'
V18 = HEAD_DIR / '下挂避让_M3_25mm_v18'

CUT = -38.5
ADVANCE = 12.0
FAN_PITCH = 20.0
MOUNT_Z = 49.0
MEASURED_DOWNWARD = 12.0
FAN_THICKNESS = 7.0
PIVOT_Y = 0.0
PIVOT_Z = 7.5
BOTTOM_Z_OFFSET = -12.63625733

SIDE_HOLE_DIAM = 6.0
SIDE_HOLE_Y = (-33.0, -42.5, -52.0)
SIDE_HOLE_Z_BASE = (14.0, 24.0)
SIDE_HOLE_Z_SLOPE = 0.044

CORE = 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
PROD = 'http://schemas.microsoft.com/3dmanufacturing/production/2015/06'
RELS_NS = 'http://schemas.openxmlformats.org/package/2006/relationships'
MODEL_REL_TYPE = 'http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel'
NS = {'m': CORE}

PART_FILES = {
    'cover': '外头盖_M3下挂避让_圆孔穹顶_v19.stl',
    'bottom': '头部集成板_前扩12mm_v19.stl',
    'jaw': '下巴_前扩12mm_v19.stl',
    'motor': '头部集成盖_v19.stl',
    'face': '鸭脸_主板M2p5打印螺纹_v19.stl',
    'eye': '眼睛_10p5mm防护螺丝固定_v19.stl',
    'cap': '下挂M3护网_1p2mm_v19.stl',
}

PRINT_3MF = HERE / '头部全套7件_v19_打印工程.3mf'
ASSEMBLY_3MF = HERE / 'v19整头装配查看_不要打印.3mf'
PREVIEW_PNG = HERE / 'v19全套排布与装配预览.png'
REPORT_JSON = HERE / 'v19校验报告.json'


def xml_bytes(root):
    namespace = root.tag[1:].split('}', 1)[0] if root.tag.startswith('{') else None
    if namespace:
        ET.register_namespace('', namespace)
    ET.register_namespace('p', PROD)
    ET.register_namespace('BambuStudio', 'http://schemas.bambulab.com/package/2021')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def solid(m):
    s = md.Manifold(
        md.Mesh(np.asarray(m.vertices, dtype=np.float32), np.asarray(m.faces, dtype=np.uint32))
    )
    assert s.status() == md.Error.NoError, s.status()
    return s


def mesh_of(s):
    a = s.simplify(0.00001).to_mesh()
    v = np.asarray(a.vert_properties)[:, :3]
    f = np.asarray(a.tri_verts)
    parent = np.arange(len(v))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in cKDTree(v).query_pairs(0.00001):
        i, j = find(i), find(j)
        parent[max(i, j)] = min(i, j)
    labels = np.array([find(i) for i in range(len(v))])
    f = labels[f]
    keep = (f[:, 0] != f[:, 1]) & (f[:, 0] != f[:, 2]) & (f[:, 1] != f[:, 2])
    m = trimesh.Trimesh(v, f[keep], process=False)
    m.remove_unreferenced_vertices()
    m.update_faces(m.unique_faces())
    trimesh.repair.fill_holes(m)
    return m


def box(lo, hi):
    lo = np.asarray(lo, float)
    hi = np.asarray(hi, float)
    return md.Manifold.cube((hi - lo).tolist()).translate(lo.tolist())


def rounded_rect(w, h, r):
    return md.CrossSection.square([w - 2 * r, h - 2 * r], True).offset(r, circular_segments=32)


def smootherstep(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def stretch_front(s, cut=CUT, advance=ADVANCE):
    section = s.rotate([90, 0, 0]).slice(cut)
    rear = s.trim_by_plane([0, 1, 0], cut)
    front = s.trim_by_plane([0, -1, 0], -cut).translate([0, -advance, 0])
    bridge = section.extrude(advance + 0.02).rotate([-90, 0, 0]).translate([0, cut - advance - 0.01, 0])
    return rear + front + bridge


def cap_convex_stadium_loop(verts_3d, loop_indices):
    pts = verts_3d[loop_indices]
    centered = pts - pts.mean(axis=0)
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    u = centered @ vt[0]
    start = int(np.argmin(u))
    ordered = list(loop_indices[start:]) + list(loop_indices[:start])
    u_ord = np.roll(u, -start)
    i = 0
    j = len(ordered) - 1
    tris = []
    while j - i > 1:
        if j - 1 == i + 1:
            tris.append((ordered[i], ordered[i + 1], ordered[j]))
            break
        if u_ord[i + 1] <= u_ord[j - 1]:
            tris.append((ordered[i], ordered[i + 1], ordered[j]))
            i += 1
        else:
            tris.append((ordered[i], ordered[j - 1], ordered[j]))
            j -= 1
    return np.asarray(tris, dtype=np.int64)


def fill_original_v8_vents(m_v8):
    c = m_v8.triangles_center
    n = m_v8.face_normals
    v = np.asarray(m_v8.vertices, dtype=np.float64)
    f = np.asarray(m_v8.faces, dtype=np.int64)

    top_slot = (
        (c[:, 1] > -54.2) & (c[:, 1] < -40.8) & (c[:, 2] > 40.5) & (np.abs(n[:, 2]) < 0.45)
        & (
            (np.abs(c[:, 0] + 18.0) < 2.1)
            | (np.abs(c[:, 0] + 9.0) < 2.1)
            | (np.abs(c[:, 0]) < 2.1)
            | (np.abs(c[:, 0] - 9.0) < 2.1)
            | (np.abs(c[:, 0] - 18.0) < 2.1)
        )
    )
    side_slot = (
        (np.abs(c[:, 0]) > 38.0)
        & (c[:, 1] > -42.5)
        & (c[:, 1] < -29.5)
        & (c[:, 2] > 9.5)
        & (c[:, 2] < 24.5)
        & (np.abs(n[:, 0]) < 0.45)
    )
    keep_faces = f[~(top_slot | side_slot)]
    all_e = np.vstack([keep_faces[:, [0, 1]], keep_faces[:, [1, 2]], keep_faces[:, [2, 0]]])
    edge_set = set(map(tuple, all_e))
    boundary_edges = [(b, a) for (a, b) in all_e if (b, a) not in edge_set]

    nxt = {}
    for a, b in boundary_edges:
        nxt.setdefault(a, []).append(b)
    assert all(len(val) == 1 for val in nxt.values()), 'Non-manifold boundary vertex'
    nxt = {a: val[0] for a, val in nxt.items()}

    visited = set()
    cap_faces = []
    for start in nxt:
        if start in visited:
            continue
        loop = []
        cur = start
        while cur not in visited:
            visited.add(cur)
            loop.append(cur)
            cur = nxt[cur]
        cap_faces.append(cap_convex_stadium_loop(v, loop))

    assert len(cap_faces) == 22, f'Expected 22 slot loops, got {len(cap_faces)}'
    m_filled = trimesh.Trimesh(v, np.vstack([keep_faces] + cap_faces), process=False)
    m_filled.remove_unreferenced_vertices()
    assert m_filled.is_watertight and m_filled.is_winding_consistent
    return m_filled


def smooth_crown_v19(s):
    lower = s.trim_by_plane([0, 0, -1], -20.0)
    upper = s.trim_by_plane([0, 0, 1], 20.0).refine_to_length(1.6)
    data = upper.to_mesh()
    v = np.asarray(data.vert_properties)[:, :3].astype(float)
    x, y, z = v.T

    fy_front = smootherstep((y + 63.5) / 11.5)
    fy_rear = smootherstep((18.0 - y) / 48.0)
    fy = fy_front * fy_rear
    fz = smootherstep((z - 20.0) / 15.0)

    dz_lift = 2.8 * fy * fz
    fx_sh = smootherstep((np.abs(x) - 14.0) / 19.0)
    fz_sh_x = smootherstep((z - 21.0) / 11.0) * smootherstep((45.0 - z) / 14.0)
    dx_puff = np.sign(x) * 2.2 * fy * fx_sh * fz_sh_x
    dz_sh = 1.2 * fy * fx_sh * smootherstep((z - 22.0) / 12.0)

    v[:, 0] += dx_puff
    v[:, 2] += dz_lift + dz_sh
    return lower + solid(trimesh.Trimesh(v, np.asarray(data.tri_verts), process=False))


def build_object_model_xml(inner_id, m):
    model = ET.Element(f'{{{CORE}}}model', unit='millimeter', **{f'{{{PROD}}}UUID': str(uuid.uuid4())})
    res = ET.SubElement(model, f'{{{CORE}}}resources')
    obj = ET.SubElement(res, f'{{{CORE}}}object', id=str(inner_id), type='model', **{f'{{{PROD}}}UUID': str(uuid.uuid4())})
    mesh = ET.SubElement(obj, f'{{{CORE}}}mesh')
    v_el = ET.SubElement(mesh, f'{{{CORE}}}vertices')
    f_el = ET.SubElement(mesh, f'{{{CORE}}}triangles')
    for x, y, z in m.vertices:
        ET.SubElement(v_el, f'{{{CORE}}}vertex', x=f'{x:.7f}', y=f'{y:.7f}', z=f'{z:.7f}')
    for a, b, c in m.faces:
        ET.SubElement(f_el, f'{{{CORE}}}triangle', v1=str(a), v2=str(b), v3=str(c))
    return xml_bytes(model)


def make_print_oriented_meshes(asm_meshes):
    """Prepare all 7 parts in clean, bed-flat printing orientations (each centered in XY, Z_min = 0)."""
    out = {}

    # 1. Cover: upright on Z=0, rotated 90 deg around Z for compact 256x256 packing
    m = asm_meshes['cover'].copy()
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 0, 1]))
    out['cover'] = m

    # 2. Bottom plate: flat on Z=0, rotated 90 deg around Z
    m = asm_meshes['bottom'].copy()
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 0, 1]))
    out['bottom'] = m

    # 3. Jaw: upright on Z=0
    out['jaw'] = asm_meshes['jaw'].copy()

    # 4. Motor support (头部集成盖): raw STL has largest flat face at X=18.80 (+X normal -> rotate +90 deg around Y -> -Z)
    m_motor_raw = trimesh.load(V14 / '头部集成盖.stl', force='mesh')
    m_motor_raw.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
    out['motor'] = m_motor_raw

    # 5. Duck face: flat front face at Y=-55.5 (-Y normal -> rotate +90 deg around X -> -Z)
    m_face = trimesh.load(V8 / '鸭脸_主板M2p5打印螺纹_v8.stl', force='mesh')
    m_face.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    out['face'] = m_face

    # 6. Eye: already flat on Z=0
    out['eye'] = trimesh.load(V8 / '眼睛_10p5mm防护螺丝固定_v8.stl', force='mesh')

    # 7. Top fan guard cap: flat on Z=0 (flip 180 deg around X as in v18)
    m_cap = asm_meshes['cap'].copy()
    m_cap.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0]))
    out['cap'] = m_cap

    # Normalize every part: center XY at 0, place Z_min = 0
    for k, mesh in out.items():
        cx = 0.5 * (mesh.bounds[0, 0] + mesh.bounds[1, 0])
        cy = 0.5 * (mesh.bounds[0, 1] + mesh.bounds[1, 1])
        cz = mesh.bounds[0, 2]
        mesh.apply_translation([-cx, -cy, -cz])
    return out


def compute_plate_layout(print_meshes):
    """256x256mm Bambu build plate coordinates (cx, cy) with generous spacing and zero overlap."""
    layout = {
        'cover':  (80.0,  198.0),  # 134.7 x 91.8 -> X [12.7, 147.3], Y [152.1, 243.9]
        'jaw':    (201.0, 200.0),  #  91.4 x 80.7 -> X [155.3, 246.7], Y [159.6, 240.4]
        'bottom': (77.0,  95.0),   # 128.8 x 91.8 -> X [12.6, 141.4], Y [49.1, 140.9]
        'motor':  (196.0, 118.0),  #  73.5 x 54.2 -> X [159.2, 232.8], Y [90.9, 145.1]
        'face':   (199.0, 44.0),   #  87.7 x 44.6 -> X [155.2, 242.8], Y [21.7, 66.3]
        'cap':    (46.0,  26.0),   #  30.0 x 30.0 -> X [31.0, 61.0],  Y [11.0, 41.0]
        'eye':    (98.0,  26.0),   #  28.0 x 28.0 -> X [84.0, 112.0], Y [12.0, 40.0]
    }
    boxes = {}
    for k, (cx, cy) in layout.items():
        ex, ey, ez = print_meshes[k].extents
        x0, x1 = cx - ex / 2, cx + ex / 2
        y0, y1 = cy - ey / 2, cy + ey / 2
        assert x0 >= 8.0 and x1 <= 248.0 and y0 >= 8.0 and y1 <= 248.0, (k, x0, x1, y0, y1)
        boxes[k] = (x0, y0, x1, y1, ez)

    # Verify pairwise separation >= 7.5 mm on plate
    keys = list(boxes.keys())
    min_gap = 999.0
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            a, b = boxes[keys[i]], boxes[keys[j]]
            gx = max(a[0] - b[2], b[0] - a[2])
            gy = max(a[1] - b[3], b[1] - a[3])
            gap = max(gx, gy)
            assert gap >= 7.5, f'Parts too close on plate: {keys[i]} vs {keys[j]} gap={gap:.2f}mm'
            min_gap = min(min_gap, gap)
    return layout, boxes, min_gap


def write_integrated_print_3mf(print_meshes, layout, preview_path):
    with zipfile.ZipFile(V8 / '头部部件_主板M2p5打印螺纹_v8.3mf') as z:
        raw = {n: z.read(n) for n in z.namelist()}

    root = ET.fromstring(raw['3D/3dmodel.model'])
    resources = root.find('m:resources', NS)
    build = root.find('m:build', NS)
    resources.clear()
    build.clear()

    for meta in root.findall('m:metadata', NS):
        if meta.get('name') == 'Title':
            meta.text = 'Microduck Head v19 Complete 7-Part Print Project'
        elif meta.get('name') in ('CreationDate', 'ModificationDate'):
            meta.text = '2026-12-09'

    # Clean old object files
    for n in list(raw):
        if n.startswith('3D/Objects/'):
            del raw[n]

    relroot = ET.Element(f'{{{RELS_NS}}}Relationships')
    settings = ET.fromstring(raw['Metadata/model_settings.config'])
    for obj_node in list(settings.findall('object')):
        settings.remove(obj_node)
    plate = settings.find('plate')
    for inst in list(plate.findall('model_instance')):
        plate.remove(inst)
    for node in list(settings.findall('assemble')):
        settings.remove(node)

    order = ['cover', 'bottom', 'jaw', 'motor', 'face', 'eye', 'cap']
    for idx, key in enumerate(order, 1):
        outer_id = idx * 2
        inner_id = idx * 2 - 1
        obj_rel_path = f'3D/Objects/object_{outer_id}.model'
        mesh = print_meshes[key]
        cx, cy = layout[key]
        # Shift mesh to center at (0,0,0) in local object space so transform sets exact bed Z
        m_local = mesh.copy()
        m_local.apply_translation([0.0, 0.0, -0.5 * m_local.extents[2]])
        cz = float(-m_local.bounds[0, 2])

        raw[obj_rel_path] = build_object_model_xml(inner_id, m_local)

        # Add to main 3dmodel.model resources & build
        obj_el = ET.SubElement(resources, f'{{{CORE}}}object', id=str(outer_id), type='model', **{f'{{{PROD}}}UUID': str(uuid.uuid4())})
        comps = ET.SubElement(obj_el, f'{{{CORE}}}components')
        ET.SubElement(
            comps,
            f'{{{CORE}}}component',
            objectid=str(inner_id),
            transform='1 0 0 0 1 0 0 0 1 0 0 0',
            **{f'{{{PROD}}}path': '/' + obj_rel_path, f'{{{PROD}}}UUID': str(uuid.uuid4())},
        )
        ET.SubElement(
            build,
            f'{{{CORE}}}item',
            objectid=str(outer_id),
            transform=f'1 0 0 0 1 0 0 0 1 {cx:.4f} {cy:.4f} {cz:.8f}',
            printable='1',
            **{f'{{{PROD}}}UUID': str(uuid.uuid4())},
        )

        # Relationship
        ET.SubElement(relroot, f'{{{RELS_NS}}}Relationship', Id=f'rel-{idx}', Type=MODEL_REL_TYPE, Target='/' + obj_rel_path)

        # Model settings object + part
        s_obj = ET.SubElement(settings, 'object', id=str(outer_id))
        fname = PART_FILES[key]
        ET.SubElement(s_obj, 'metadata', key='name', value=fname)
        ET.SubElement(s_obj, 'metadata', key='extruder', value='1')
        ET.SubElement(s_obj, 'metadata', face_count=str(len(m_local.faces)))
        s_part = ET.SubElement(s_obj, 'part', id=str(inner_id), subtype='normal_part', uuid=str(uuid.uuid4()))
        ET.SubElement(s_part, 'metadata', key='name', value=fname)
        ET.SubElement(s_part, 'metadata', key='matrix', value='1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1')
        ET.SubElement(s_part, 'metadata', key='source_file', value=fname)
        ET.SubElement(s_part, 'metadata', key='source_object_id', value='0')
        ET.SubElement(s_part, 'metadata', key='source_volume_id', value='0')
        for axis in 'xyz':
            ET.SubElement(s_part, 'metadata', key=f'source_offset_{axis}', value='0')
        ET.SubElement(
            s_part,
            'mesh_stat',
            face_count=str(len(m_local.faces)),
            edges_fixed='0',
            degenerate_facets='0',
            facets_removed='0',
            facets_reversed='0',
            backwards_edges='0',
        )

        inst = ET.SubElement(plate, 'model_instance')
        ET.SubElement(inst, 'metadata', key='object_id', value=str(outer_id))
        ET.SubElement(inst, 'metadata', key='instance_id', value='0')
        ET.SubElement(inst, 'metadata', key='identify_id', value=str(1000 + outer_id))

    raw['3D/3dmodel.model'] = xml_bytes(root)
    raw['3D/_rels/3dmodel.model.rels'] = xml_bytes(relroot)
    raw['Metadata/model_settings.config'] = xml_bytes(settings)

    cfg = json.loads(raw['Metadata/project_settings.config'])
    cfg['layer_height'] = '0.12'
    cfg['sparse_infill_density'] = '25%'
    cfg['wall_loops'] = '4'
    raw['Metadata/project_settings.config'] = json.dumps(cfg, ensure_ascii=False, indent=2).encode('utf-8')

    if preview_path.exists():
        from PIL import Image
        preview = Image.open(preview_path).convert('RGBA')
        for n in list(raw):
            if n.startswith('Metadata/') and n.endswith('.png'):
                if n in ('Metadata/plate_1.png', 'Metadata/plate_1_small.png', 'Metadata/plate_no_light_1.png'):
                    size = Image.open(io.BytesIO(raw[n])).size
                    buf = io.BytesIO()
                    preview.resize(size).save(buf, format='PNG')
                    raw[n] = buf.getvalue()
                else:
                    del raw[n]

    with zipfile.ZipFile(PRINT_3MF, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, data in raw.items():
            z.writestr(n, data)


def write_assembly_view_3mf(asm_named_meshes, preview_path):
    """Build native Bambu single-object multi-part assembly view 3MF (for inspection only)."""
    with zipfile.ZipFile(PRINT_3MF) as z:
        raw = {n: z.read(n) for n in z.namelist()}

    object_path = '3D/Objects/object_assembly.model'
    ext_model = ET.Element(f'{{{CORE}}}model', unit='millimeter')
    ext_res = ET.SubElement(ext_model, f'{{{CORE}}}resources')

    root = ET.fromstring(raw['3D/3dmodel.model'])
    for meta in root.findall('m:metadata', NS):
        if meta.get('name') == 'Title':
            meta.text = 'Microduck Head v19 Assembly View ONLY (DO NOT PRINT)'
    res = root.find('m:resources', NS)
    res.clear()
    build = root.find('m:build', NS)
    build.clear()

    top_obj = ET.SubElement(res, f'{{{CORE}}}object', id='100', type='model', **{f'{{{PROD}}}UUID': str(uuid.uuid4())})
    comps = ET.SubElement(top_obj, f'{{{CORE}}}components')

    settings = ET.fromstring(raw['Metadata/model_settings.config'])
    for node in list(settings.findall('object')):
        settings.remove(node)
    s_obj = ET.SubElement(settings, 'object', id='100')
    ET.SubElement(s_obj, 'metadata', key='name', value='v19整头装配查看_不要打印')
    ET.SubElement(s_obj, 'metadata', key='extruder', value='1')

    total_faces = 0
    z_min_all = min(float(m.bounds[0, 2]) for _, m in asm_named_meshes)
    for idx, (label, m) in enumerate(asm_named_meshes, 1):
        p_obj = ET.SubElement(ext_res, f'{{{CORE}}}object', id=str(idx), type='model', name=label)
        mesh_el = ET.SubElement(p_obj, f'{{{CORE}}}mesh')
        v_el = ET.SubElement(mesh_el, f'{{{CORE}}}vertices')
        f_el = ET.SubElement(mesh_el, f'{{{CORE}}}triangles')
        for x, y, z in m.vertices:
            ET.SubElement(v_el, f'{{{CORE}}}vertex', x=f'{x:.7f}', y=f'{y:.7f}', z=f'{z:.7f}')
        for a, b, c in m.faces:
            ET.SubElement(f_el, f'{{{CORE}}}triangle', v1=str(a), v2=str(b), v3=str(c))

        ET.SubElement(
            comps,
            f'{{{CORE}}}component',
            objectid=str(idx),
            transform='1 0 0 0 1 0 0 0 1 0 0 0',
            **{f'{{{PROD}}}path': '/' + object_path, f'{{{PROD}}}UUID': str(uuid.uuid4())},
        )
        total_faces += len(m.faces)
        sp = ET.SubElement(s_obj, 'part', id=str(idx), subtype='normal_part', uuid=str(uuid.uuid4()))
        ET.SubElement(sp, 'metadata', key='name', value=label)
        ET.SubElement(sp, 'metadata', key='extruder', value='1')
        ET.SubElement(sp, 'metadata', key='matrix', value='1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1')
        for axis in 'xyz':
            ET.SubElement(sp, 'metadata', key=f'source_offset_{axis}', value='0')
        ET.SubElement(sp, 'mesh_stat', face_count=str(len(m.faces)), edges_fixed='0', degenerate_facets='0', facets_removed='0', facets_reversed='0', backwards_edges='0')

    ET.SubElement(s_obj, 'metadata', face_count=str(total_faces))
    ET.SubElement(
        build,
        f'{{{CORE}}}item',
        objectid='100',
        transform=f'1 0 0 0 1 0 0 0 1 128 139.5 {-z_min_all:.8f}',
        printable='1',
        **{f'{{{PROD}}}UUID': str(uuid.uuid4())},
    )

    plate = settings.find('plate')
    for node in list(plate.findall('model_instance')):
        plate.remove(node)
    inst = ET.SubElement(plate, 'model_instance')
    ET.SubElement(inst, 'metadata', key='object_id', value='100')
    ET.SubElement(inst, 'metadata', key='instance_id', value='0')
    ET.SubElement(inst, 'metadata', key='identify_id', value='200')

    relroot = ET.Element(f'{{{RELS_NS}}}Relationships')
    ET.SubElement(relroot, f'{{{RELS_NS}}}Relationship', Id='rel-1', Type=MODEL_REL_TYPE, Target='/' + object_path)

    for n in list(raw):
        if n.startswith('3D/Objects/'):
            del raw[n]
    raw[object_path] = xml_bytes(ext_model)
    raw['3D/3dmodel.model'] = xml_bytes(root)
    raw['3D/_rels/3dmodel.model.rels'] = xml_bytes(relroot)
    raw['Metadata/model_settings.config'] = xml_bytes(settings)

    with zipfile.ZipFile(ASSEMBLY_3MF, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, data in raw.items():
            z.writestr(n, data)


def render_v19_preview(print_meshes, layout, boxes, asm_meshes):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    font = {'fontfamily': 'Arial Unicode MS'}
    fig = plt.figure(figsize=(18, 12), dpi=150)

    # Panel 1 (Top-Left): 256x256 Print Plate Layout!
    ax1 = fig.add_subplot(2, 2, 1)
    ax1.add_patch(Rectangle((0, 0), 256, 256, fc='#f6f7f9', ec='#333', lw=2))
    colors = {
        'cover': '#4c78a8', 'bottom': '#72b7b2', 'jaw': '#e45756',
        'motor': '#f58518', 'face': '#54a24b', 'eye': '#b279a2', 'cap': '#eeca3b',
    }
    labels_cn = {
        'cover': '外头盖', 'bottom': '头部集成板', 'jaw': '下巴(+12mm)',
        'motor': '头部集成盖', 'face': '鸭脸', 'eye': '眼睛', 'cap': '护网',
    }
    for k, (cx, cy) in layout.items():
        x0, y0, x1, y1, ez = boxes[k]
        ax1.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=colors[k], alpha=0.18, ec=colors[k], lw=1.5))
        pts, _ = trimesh.sample.sample_surface(print_meshes[k], 5000, seed=1)
        ax1.scatter(pts[:, 0] + cx, pts[:, 1] + cy, s=0.35, alpha=0.65, c=colors[k])
        ax1.text(cx, cy, f'{labels_cn[k]}\n{x1-x0:.1f}×{y1-y0:.1f}×{ez:.1f}', ha='center', va='center',
                 fontsize=8.5, fontweight='bold', bbox=dict(boxstyle='round,pad=0.2', fc='white', alpha=0.82, ec='none'), **font)
    ax1.set_xlim(-6, 262)
    ax1.set_ylim(-6, 262)
    ax1.set_aspect('equal')
    ax1.set_xlabel('X (mm, 256mm 打印盘)', **font)
    ax1.set_ylabel('Y (mm, 256mm 打印盘)', **font)
    ax1.set_title('单盘 7 件排布预览（头部全套7件_v19_打印工程.3mf）', fontsize=11.5, **font)
    ax1.grid(True, alpha=0.25)

    def draw_asm(ax, items, title, el, az):
        view = np.array([
            np.cos(np.deg2rad(el)) * np.cos(np.deg2rad(az)),
            np.cos(np.deg2rad(el)) * np.sin(np.deg2rad(az)),
            np.sin(np.deg2rad(el)),
        ])
        light = view + np.array([0.25, -0.25, 0.85])
        light /= np.linalg.norm(light)
        for m, rgb in items:
            n = m.face_normals
            keep = (n @ view) > -0.02
            tris = m.triangles[keep]
            b = 0.36 + 0.54 * np.maximum(n[keep] @ light, 0.0)
            fc = np.column_stack([rgb[0] * b, rgb[1] * b, rgb[2] * b, np.ones(len(b))])
            ax.add_collection3d(Poly3DCollection(tris, facecolor=fc, edgecolor='none', zsort='min'))
        ax.set_xlim(-55, 55)
        ax.set_ylim(-82, 58)
        ax.set_zlim(-18, 55)
        ax.set_box_aspect([110, 140, 73])
        ax.view_init(el, az)
        ax.set_proj_type('ortho')
        ax.set_axis_off()
        ax.set_title(title, fontsize=11.5, **font)

    asm_render = [
        (asm_meshes['cover'], (0.82, 0.85, 0.90)),
        (asm_meshes['bottom_installed'], (0.68, 0.82, 0.84)),
        (asm_meshes['jaw_asm'], (0.90, 0.56, 0.52)),
        (asm_meshes['face_asm'], (0.95, 0.82, 0.55)),
        (asm_meshes['cap'], (0.72, 0.76, 0.80)),
    ]

    ax2 = fig.add_subplot(2, 2, 2, projection='3d')
    draw_asm(ax2, asm_render, 'v19 整头合装 · 左前 45°（圆顶 + 完整圆环 + 圆孔 + 12mm新下巴）', el=32, az=-130)

    ax3 = fig.add_subplot(2, 2, 3, projection='3d')
    draw_asm(ax3, asm_render, 'v19 整头合装 · 侧视（外头盖 / 集成板 / 下巴前端齐平）', el=4, az=-180)

    ax4 = fig.add_subplot(2, 2, 4, projection='3d')
    draw_asm(ax4, asm_render, 'v19 整头合装 · 正前视（平滑穹顶 + 鸭脸 + 新下巴）', el=10, az=-90)

    fig.suptitle('Microduck 头部套件 v19：全套 7 件合一打印工程与整头合装预览', fontsize=14, **font)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(PREVIEW_PNG, dpi=150)
    plt.close(fig)


def main():
    # 1. Build v19 Cover (smooth C2 convex dome + no front notch + no forehead slots + 3x2 Ø6mm side holes)
    m_v8_cover = trimesh.load(V8 / '头盖_原样.stl', force='mesh')
    m_clean_cover = fill_original_v8_vents(m_v8_cover)
    parent = smooth_crown_v19(stretch_front(solid(m_clean_cover)))

    points = [(sx * FAN_PITCH / 2, -45.0 + sy * FAN_PITCH / 2) for sx in (-1, 1) for sy in (-1, 1)]
    z0 = 44.8
    h = MOUNT_Z - z0
    eps = 0.1
    slope = 3.0 / h
    outer = md.Manifold.cylinder(h, 22.0, 19.0, circular_segments=160).translate([0, -45, z0])
    inner = md.Manifold.cylinder(h + 2 * eps, 20.8 + slope * eps, 17.8 - slope * eps, circular_segments=160).translate([0, -45, z0 - eps])
    ring = md.Manifold.cylinder(1.2, 19.0, circular_segments=160).translate([0, -45, MOUNT_Z - 1.2])
    holder = (outer - inner) + ring

    fan_z = MOUNT_Z - 1.2 - FAN_THICKNESS
    fan_pocket = box([-12.8, -57.8, fan_z - 0.3], [12.8, -32.2, MOUNT_Z - 1.2])
    air = md.Manifold.cylinder(35, 11.5, circular_segments=160).translate([0, -45, 30])
    board_margin = box([-33.5, -54.2, 4], [33.5, -32.2, 36])

    holder -= fan_pocket
    holder -= air
    for x, y in points:
        holder -= md.Manifold.cylinder(35, 1.6, circular_segments=96).translate([x, y, 30])

    s_cover = parent + holder
    s_cover -= fan_pocket
    s_cover -= air
    for x, y in points:
        s_cover -= md.Manifold.cylinder(35, 1.6, circular_segments=96).translate([x, y, 30])
    s_cover -= board_margin

    r_hole = SIDE_HOLE_DIAM / 2.0
    for y_h in SIDE_HOLE_Y:
        dz = SIDE_HOLE_Z_SLOPE * (-33.0 - y_h)
        for z_base in SIDE_HOLE_Z_BASE:
            z_h = z_base + dz
            s_cover -= md.Manifold.cylinder(20.0, r_hole, circular_segments=96).rotate([0, 90, 0]).translate([34.0, y_h, z_h])
            s_cover -= md.Manifold.cylinder(20.0, r_hole, circular_segments=96).rotate([0, 90, 0]).translate([-54.0, y_h, z_h])

    # 2. Build v19 Bottom plate (+12mm front extension + enlarged M2.5 rear counterbore at X=0, Y=49.5)
    s_bottom = stretch_front(solid(trimesh.load(V8 / '头部集成板_M2防脱_v8.stl', force='mesh')))
    # Reinforce interior boss collar (Z=2.0..7.0, Ø8.6mm) so Ø5.5mm counterbore keeps >=1.55mm radial wall
    # while staying completely inside the outer rear tail shell (Y_outer >= 54.87 at Z=2.0).
    rear_boss_reinforce = md.Manifold.cylinder(5.0, 4.3, circular_segments=96).translate([0.0, 49.5, 2.0])
    rear_cbore = md.Manifold.cylinder(6.6, 2.75, circular_segments=96).translate([0.0, 49.5, -1.0])  # Ø5.5mm, Z<=5.6
    rear_thru = md.Manifold.cylinder(17.0, 1.40, circular_segments=96).translate([0.0, 49.5, 0.0])   # Ø2.8mm M2.5 pass-through
    s_bottom = (s_bottom + rear_boss_reinforce) - rear_cbore - rear_thru

    # 3. Build v19 Cap (1.2mm M3 fan guard)
    cover_z = MOUNT_Z + 0.01
    s_cap = rounded_rect(30, 30, 2.5).extrude(1.2).translate([0, -45, cover_z])
    opening = md.Manifold.cylinder(1.5, 11.5, circular_segments=160).translate([0, -45, cover_z - 0.1])
    s_cap -= opening
    for x in np.arange(-11.1, 11.11, 3.7):
        s_cap += box([x - 0.6, -58, cover_z], [x + 0.6, -32, cover_z + 1.2]) ^ opening
    for x, y in points:
        s_cap -= md.Manifold.cylinder(2, 1.6, circular_segments=96).translate([x, y, cover_z - 0.1])

    # 4. Build v19 Jaw (+12mm front extension from 嘴巴.stl)
    m_jaw_orig = trimesh.load(HEAD_DIR / '嘴巴.stl', force='mesh')
    assert m_jaw_orig.extents.max() < 1.0
    m_jaw_orig.apply_scale(1000.0)
    s_jaw_asm = stretch_front(solid(m_jaw_orig))

    # Convert to meshes
    m_cover = mesh_of(s_cover)
    m_bottom = mesh_of(s_bottom)
    m_cap = mesh_of(s_cap)
    m_jaw_asm = mesh_of(s_jaw_asm)
    m_jaw_bed = m_jaw_asm.copy()
    m_jaw_bed.apply_translation([0.0, 0.0, float(-m_jaw_bed.bounds[0, 2])])

    # Assembly transforms for mating parts
    m_bottom_inst = m_bottom.copy()
    m_bottom_inst.apply_translation([0.0, 0.0, BOTTOM_Z_OFFSET])

    m_face_asm = trimesh.load(V8 / '鸭脸_主板M2p5打印螺纹_v8.stl', force='mesh')
    m_face_asm.apply_translation([0.0, -ADVANCE, 0.0])

    m_motor_asm = trimesh.load(V14 / '头部集成盖.stl', force='mesh')
    m_motor_asm.vertices = (
        m_motor_asm.vertices @ np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float).T
        + [34.00000383, -26.20000196, 0.39999893]
    )

    m_eye = trimesh.load(V8 / '眼睛_10p5mm防护螺丝固定_v8.stl', force='mesh')

    # Prepare print-oriented meshes & export all 7 standalone STLs!
    asm_meshes = {
        'cover': m_cover,
        'bottom': m_bottom,
        'bottom_installed': m_bottom_inst,
        'jaw': m_jaw_bed,
        'jaw_asm': m_jaw_asm,
        'motor_asm': m_motor_asm,
        'face_asm': m_face_asm,
        'eye': m_eye,
        'cap': m_cap,
    }
    print_meshes = make_print_oriented_meshes(asm_meshes)

    # Export clean standalone STLs (for cover/bottom/jaw keep standard assembly XY orientation with Z_min=0;
    # for motor/face/eye/cap export print-ready bed-flat STLs!)
    stl_exports = {
        'cover': m_cover,
        'bottom': m_bottom,
        'jaw': m_jaw_bed,
        'motor': print_meshes['motor'],
        'face': print_meshes['face'],
        'eye': print_meshes['eye'],
        'cap': print_meshes['cap'],
    }
    part_stats = {}
    for key, mesh in stl_exports.items():
        assert mesh.is_watertight, f'{key} not watertight'
        assert mesh.is_winding_consistent, f'{key} winding inconsistent'
        assert len(mesh.split()) == 1, f'{key} has {len(mesh.split())} solids'
        out_path = HERE / PART_FILES[key]
        mesh.export(out_path)
        part_stats[key] = {
            'file': PART_FILES[key],
            'watertight': True,
            'connected_solids': 1,
            'vertices': int(len(mesh.vertices)),
            'faces': int(len(mesh.faces)),
            'extents_mm': [round(float(x), 2) for x in mesh.extents],
            'volume_mm3': round(float(mesh.volume), 1),
            'sha256': hashlib.sha256(out_path.read_bytes()).hexdigest()[:16],
        }

    # Interference verification
    s_bot_inst = solid(m_bottom_inst)
    s_face = solid(m_face_asm)
    s_motor = solid(m_motor_asm)
    fan = box([-12.5, -57.5, fan_z], [12.5, -32.5, fan_z + 7])
    tip_z = MOUNT_Z - MEASURED_DOWNWARD
    nut_cs = md.CrossSection([[[5.5 / np.sqrt(3) * np.cos(t), 5.5 / np.sqrt(3) * np.sin(t)] for t in np.arange(6) * np.pi / 3]])

    checks = {}
    for i, (x, y) in enumerate(points, 1):
        shaft = md.Manifold.cylinder(MEASURED_DOWNWARD, 1.49, circular_segments=96).translate([x, y, tip_z])
        nut = nut_cs.extrude(2.4).translate([x, y, fan_z - 2.4])
        for nm, part in [('shaft', shaft), ('nut', nut)]:
            v = float((part ^ s_cover).volume())
            checks[f'{nm}{i}_vs_cover_mm3'] = round(v, 5)
            assert v < 0.01, (nm, i, v)

    for nm, a, b in [
        ('fan_vs_cover', fan, s_cover),
        ('board_margin_vs_cover', board_margin, s_cover),
        ('dome_before_cut_vs_board_margin', parent, board_margin),
        ('cap_vs_cover', s_cap, s_cover),
        ('face_vs_cover', s_face, s_cover),
        ('jaw0_vs_cover', s_jaw_asm, s_cover),
        ('jaw0_vs_bottom', s_jaw_asm, s_bot_inst),
        ('jaw0_vs_face', s_jaw_asm, s_face),
        ('jaw0_vs_motor', s_jaw_asm, s_motor),
    ]:
        v = float((a ^ b).volume())
        checks[nm + '_mm3'] = round(v, 5)
        assert v < 0.01, (nm, v)

    for deg in (10, 20, 30, 35):
        jr = s_jaw_asm.translate([0, -PIVOT_Y, -PIVOT_Z]).rotate([deg, 0, 0]).translate([0, PIVOT_Y, PIVOT_Z])
        for target_nm, target_s in [('cover', s_cover), ('bottom', s_bot_inst), ('face', s_face), ('motor', s_motor)]:
            v = float((jr ^ target_s).volume())
            checks[f'jaw_{deg}deg_vs_{target_nm}_mm3'] = round(v, 5)
            assert v < 0.01, (deg, target_nm, v)

    # Plate packing & 3MF generation
    layout, boxes, min_gap = compute_plate_layout(print_meshes)
    render_v19_preview(print_meshes, layout, boxes, asm_meshes)
    write_integrated_print_3mf(print_meshes, layout, PREVIEW_PNG)

    # Assembly view 3MF (note: eye sits on front of duck face camera opening; include near front for reference)
    m_eye_asm = m_eye.copy()
    m_eye_asm.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
    m_eye_asm.apply_translation([0.0, -67.5, 22.0])
    asm_named = [
        ('外头盖_v19', m_cover),
        ('头部集成板_v19', m_bottom_inst),
        ('下巴_v19', m_jaw_asm),
        ('头部集成盖_v19', m_motor_asm),
        ('鸭脸_v19', m_face_asm),
        ('下挂M3护网_v19', m_cap),
        ('眼睛参考位_v19', m_eye_asm),
    ]
    write_assembly_view_3mf(asm_named, PREVIEW_PNG)

    report = {
        'version': 'v19',
        'status': 'GEOMETRY & PLATE PACKING VERIFIED; awaiting physical print verification',
        'print_3mf': PRINT_3MF.name,
        'assembly_3mf': ASSEMBLY_3MF.name,
        'preview_png': PREVIEW_PNG.name,
        'plate_mm': [256, 256],
        'plate_min_part_gap_mm': round(float(min_gap), 2),
        'rear_m2p5_counterbore': {
            'center_XY_mm': [0.0, 49.5],
            'counterbore_diameter_mm': 5.5,
            'counterbore_ceiling_Z_mm': 5.6,
            'through_hole_diameter_mm': 2.8,
            'boss_reinforce_diameter_mm': 8.6,
            'mating_cover_pilot_diameter_mm': 2.1,
        },
        'plate_layout_centers_mm': {k: [cx, cy] for k, (cx, cy) in layout.items()},
        'parts': part_stats,
        'checks': checks,
    }
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
