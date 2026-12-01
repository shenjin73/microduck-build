"""v14 continuous closed-floor upper-intake blower cup; two diagonal M2 clamps. No robot operations, no changes to v8 inputs.
Move only the front shell 12 mm; retain motor support and rear servo interfaces.
20x20x6 blower ABOVE the boards, with external intake and downward air guide.
Hardware envelopes are assumptions, not measured component CAD.
"""
from pathlib import Path
import ast, hashlib, json, zipfile, io, uuid
import xml.etree.ElementTree as ET
import numpy as np
import trimesh
import manifold3d as md

HERE=Path(__file__).resolve().parent
V8=HERE.parent/'主板M2p5打印螺纹_v8'
CUT=-38.5
ADVANCE=12.0
BOARD_DEPTH=20.0  # PCB seating plane to rearmost HAT component/connector, inclusive
BOARD_Z=(5.0,35.0)
FAN_Z=40.81
CORE='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
NS={'m':CORE}

def xml_bytes(root):
    # Bambu 2.9's model reader needs unprefixed core elements and the declared
    # production prefix 'p'; ElementTree's automatic ns0/ns1 output loses models.
    namespace=root.tag[1:].split('}',1)[0]if root.tag.startswith('{')else None
    if namespace:ET.register_namespace('',namespace)
    ET.register_namespace('p','http://schemas.microsoft.com/3dmanufacturing/production/2015/06')
    ET.register_namespace('BambuStudio','http://schemas.bambulab.com/package/2021')
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)

FILES={'bottom':'头部集成板_前扩12mm_v14.stl','cover':'外头盖_圆弧融合_连续封闭风扇座_v14.stl',
       'cap':'风扇普通进气盖_M2p5_v14.stl',
       'clampA':'对角压耳_3mm台阶_A_v14.stl','clampB':'对角压耳_3mm台阶_B_v14.stl'}
HOLE_DIAGONAL=23.0  # drawing only specifies diagonal; symmetric45deg positions assumed
EAR_HEIGHT=3.0     # provisional interpretation of the drawing's3mm dimension
EAR_Q=HOLE_DIAGONAL/(2*np.sqrt(2))
POST_Z=47.0
ACTIVE=[(-1,-1),(1,1)]
POSTS=[(sx*14.5,-45+sy*12.5)for sx,sy in ACTIVE]

def solid(m):
    s=md.Manifold(md.Mesh(np.asarray(m.vertices,dtype=np.float32),np.asarray(m.faces,dtype=np.uint32)))
    assert s.status()==md.Error.NoError,s.status()
    return s

def mesh_of(s):
    # Boolean seams have micron-scale slivers. Weld by actual distance, not
    # decimal rounding (which can leave coincident seam vertices on different bins).
    # Tolerance 0.00001 mm is far below print resolution; protected-region solid
    # comparisons below still use the unmodified BRep, not a coarse approximation.
    from scipy.spatial import cKDTree
    a=s.simplify(.00001).to_mesh();v=np.asarray(a.vert_properties)[:,:3];f=np.asarray(a.tri_verts)
    parent=np.arange(len(v))
    def find(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    for i,j in cKDTree(v).query_pairs(.00001):
        i,j=find(i),find(j);parent[max(i,j)]=min(i,j)
    labels=np.array([find(i)for i in range(len(v))]);f=labels[f]
    keep=(f[:,0]!=f[:,1])&(f[:,0]!=f[:,2])&(f[:,1]!=f[:,2])
    m=trimesh.Trimesh(v,f[keep],process=False);m.remove_unreferenced_vertices()
    m.update_faces(m.unique_faces());trimesh.repair.fill_holes(m)
    return m

def box(lo,hi):
    lo=np.asarray(lo,float);hi=np.asarray(hi,float)
    return md.Manifold.cube((hi-lo).tolist()).translate(lo.tolist())

def rounded_rect(w,h,r):
    return md.CrossSection.square([w-2*r,h-2*r],True).offset(r,circular_segments=32)

def stretch_front(s):
    # R90x maps original Y to slicing Z and original Z to -Y.
    section=s.rotate([90,0,0]).slice(CUT)
    rear=s.trim_by_plane([0,1,0],CUT)
    front=s.trim_by_plane([0,-1,0],-CUT).translate([0,-ADVANCE,0])
    bridge=section.extrude(ADVANCE+.02).rotate([-90,0,0]).translate([0,CUT-ADVANCE-.01,0])
    return rear+front+bridge

def smoothstep(t):
    t=np.clip(t,0.,1.)
    return t*t*(3.-2.*t)

def smooth_crown(s):
    # Deform the original roof rather than adding square wing blocks. Split at
    # Z=30 first so no changed triangles reach the fixed mount region Z<=29.9.
    # The motor support ends at Z=19.2; the lower shell is never deformed.
    lower=s.trim_by_plane([0,0,-1],-30.)
    upper=s.trim_by_plane([0,0,1],30.).refine_to_length(2.)
    data=upper.to_mesh();v=np.asarray(data.vert_properties)[:,:3].astype(float)
    x,y,z=v.T
    fade=smoothstep((y+65.)/10.)*smoothstep((-20.-y)/12.)
    sides=.15+.85*np.minimum(np.abs(x)/36.,1.)**2
    lift=7.4*fade*sides*smoothstep((z-30.)/2.)
    v[:,2]+=lift
    warped=solid(trimesh.Trimesh(v,np.asarray(data.tri_verts),process=False))
    return lower+warped

def blended_fan_pod():
    # Smooth flared skirt with an unchanged 38x34mm top rim for the existing cap.
    vertices=[];rings=[];steps=32
    for z in np.linspace(38.,52.,29):
        t=(z-38.)/14.;f=(1.-t)**2
        w=38.+15.*f;h=34.+5.*(1.-smoothstep((z-47.)/5.));r=3.+9.*f
        ring=[]
        for cx,cy,a in [(w/2-r,h/2-r,0.),(-w/2+r,h/2-r,np.pi/2),
                        (-w/2+r,-h/2+r,np.pi),(w/2-r,-h/2+r,3*np.pi/2)]:
            for theta in np.linspace(a,a+np.pi/2,steps,endpoint=False):
                ring.append(len(vertices));vertices.append([cx+r*np.cos(theta),cy+r*np.sin(theta)-45.,z])
        rings.append(ring)
    faces=[];n=len(rings[0])
    for lo,hi in zip(rings[:-1],rings[1:]):
        for i in range(n):
            j=(i+1)%n;faces.extend([[lo[i],lo[j],hi[j]],[lo[i],hi[j],hi[i]]])
    for ring,z,reverse in [(rings[0],38.,True),(rings[-1],52.,False)]:
        centre=len(vertices);vertices.append([0,-45,z])
        for i in range(n):
            j=(i+1)%n;faces.append([centre,ring[j],ring[i]]if reverse else[centre,ring[i],ring[j]])
    m=trimesh.Trimesh(np.asarray(vertices),np.asarray(faces),process=True)
    assert m.is_watertight and m.is_winding_consistent
    return solid(m)

def mesh_xml(template,m):
    root=ET.fromstring(template);node=root.find('.//m:mesh',NS)
    node.clear()
    v=ET.SubElement(node,f'{{{CORE}}}vertices');f=ET.SubElement(node,f'{{{CORE}}}triangles')
    for x,y,z in m.vertices:ET.SubElement(v,f'{{{CORE}}}vertex',x=f'{x:.7f}',y=f'{y:.7f}',z=f'{z:.7f}')
    for a,b,c in m.faces:ET.SubElement(f,f'{{{CORE}}}triangle',v1=str(a),v2=str(b),v3=str(c))
    return xml_bytes(root)

def clamp_ear(sx,sy,ear_height):
    point=np.array([sx*EAR_Q,-45+sy*EAR_Q]);bolt=np.array([sx*14.5,-45+sy*12.5])
    direction=(point-bolt)/np.linalg.norm(point-bolt);side=np.array([-direction[1],direction[0]])
    neck=bolt+direction*2.2;crest=bolt+direction*3.2
    part=md.Manifold.cylinder(1.2,2.8,circular_segments=80).translate([*bolt,POST_Z])
    # Raised bridge clears the curved airflow roof; bolt head stays low at the
    # outer pad, so it does not collide with the ordinary intake cover.
    footprint=(md.CrossSection.circle(1.2,circular_segments=80).translate(crest.tolist())+
               md.CrossSection.circle(1.65,circular_segments=80).translate(point.tolist())).hull()
    part+=footprint.extrude(1.2).translate([0,0,49.3])
    v=[]
    for p,z in [(neck,POST_Z),(crest+direction*.1,49.3)]:
        v.extend([[*(p-side*1.2),z],[*(p+side*1.2),z],[*(p+side*1.2),z+1.2],[*(p-side*1.2),z+1.2]])
    f=[[0,2,1],[0,3,2],[4,5,6],[4,6,7]]
    for k in range(4):
        j=(k+1)%4;f.extend([[k,j,j+4],[k,j+4,k+4]])
    bridge=trimesh.Trimesh(np.asarray(v),np.asarray(f),process=True);bridge.fix_normals();part+=solid(bridge)
    foot_z=FAN_Z+ear_height-.05
    part+=md.Manifold.cylinder(49.32-foot_z,1.65,circular_segments=80).translate([*point,foot_z])
    part-=md.Manifold.cylinder(9.,1.,circular_segments=80).translate([*point,42.0])
    part-=md.Manifold.cylinder(6.,1.1,circular_segments=80).translate([*bolt,46.0])
    part-=md.Manifold.cylinder(3.,2.1,circular_segments=80).translate([*bolt,48.2])
    return part

def write_print_project(meshes):
    # Reuse the known Bambu project/preset, replacing ONLY the three printable parts.
    with zipfile.ZipFile(V8/'头部部件_主板M2p5打印螺纹_v8.3mf')as z:raw={n:z.read(n)for n in z.namelist()}
    root=ET.fromstring(raw['3D/3dmodel.model']);resources=root.find('m:resources',NS);build=root.find('m:build',NS)
    mapping={'2':('bottom','3D/Objects/object_2.model',(65.,130.)),
             '4':('cover','3D/Objects/object_358.model',(185.,130.)),
             '6':('cap','3D/Objects/object_26.model',(65.,25.)),
             '8':('clampA','3D/Objects/object_62.model',(115.,25.)),
             '10':('clampB','3D/Objects/object_eye_v5.model',(145.,25.))}
    for obj in list(resources):
        if obj.get('id')not in mapping:resources.remove(obj)
    for item in list(build):
        if item.get('objectid')not in mapping:build.remove(item);continue
        key,path,(x,y)=mapping[item.get('objectid')];m=meshes[key].copy()
        if key in ['cap','clampA','clampB']:m.apply_transform(trimesh.transformations.rotation_matrix(np.pi,[1,0,0]))
        centre=m.bounds.mean(axis=0);m.apply_translation(-centre)
        raw[path]=mesh_xml(raw[path],m)
        item.set('transform',f'1 0 0 0 1 0 0 0 1 {x} {y} {-m.bounds[0,2]:.8f}')
    for meta in root.findall('m:metadata',NS):
        if meta.get('name')=='Title':meta.text='Head v14 CONTINUOUS CLOSED-FLOOR UPPER-INTAKE BLOWER CUP prototype'
    raw['3D/3dmodel.model']=xml_bytes(root)
    settings=ET.fromstring(raw['Metadata/model_settings.config'])
    for obj in list(settings.findall('object')):
        if obj.get('id')not in mapping:settings.remove(obj);continue
        key,_,_=mapping[obj.get('id')];m=meshes[key]
        for meta in obj.findall('.//metadata'):
            if meta.get('key')in ['name','source_file']:meta.set('value',FILES[key])
            if meta.get('key','').startswith('source_offset_'):meta.set('value','0')
            if meta.get('key')=='matrix':meta.set('value','1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1')
            if 'face_count'in meta.attrib:meta.set('face_count',str(len(m.faces)))
        for stat in obj.findall('.//mesh_stat'):stat.set('face_count',str(len(m.faces)))
    for inst in list(settings.findall('plate/model_instance')):
        oid=inst.find("metadata[@key='object_id']").get('value')
        if oid not in mapping:settings.find('plate').remove(inst)
    present={n.find("metadata[@key='object_id']").get('value')for n in settings.findall('plate/model_instance')}
    for oid in mapping:
        if oid not in present:
            n=ET.SubElement(settings.find('plate'),'model_instance')
            for key,value in [('object_id',oid),('instance_id','0'),('identify_id',str(1000+int(oid)))]:ET.SubElement(n,'metadata',key=key,value=value)
    for node in list(settings.findall('assemble')):settings.remove(node)
    raw['Metadata/model_settings.config']=xml_bytes(settings)
    relroot=ET.fromstring(raw['3D/_rels/3dmodel.model.rels'])
    valid={'/'+v[1]for v in mapping.values()}
    for node in list(relroot):
        if node.get('Target')not in valid:relroot.remove(node)
    raw['3D/_rels/3dmodel.model.rels']=xml_bytes(relroot)
    for n in list(raw):
        if n.startswith('3D/Objects/')and '/'+n not in valid:del raw[n]
    cfg=json.loads(raw['Metadata/project_settings.config']);cfg['layer_height']='0.12'
    cfg['sparse_infill_density']='25%';cfg['wall_loops']='4'
    raw['Metadata/project_settings.config']=json.dumps(cfg,ensure_ascii=False,indent=2).encode()
    # Replace stale v8 thumbnails. Other preview pictures are removed rather than misrepresented.
    from PIL import Image
    preview=Image.open(HERE/'v14装配与空间检查.png').convert('RGBA')
    for n in list(raw):
        if n.startswith('Metadata/')and n.endswith('.png'):
            if n in ['Metadata/plate_1.png','Metadata/plate_1_small.png','Metadata/plate_no_light_1.png']:
                size=Image.open(io.BytesIO(raw[n])).size;b=io.BytesIO();preview.resize(size).save(b,format='PNG');raw[n]=b.getvalue()
            else:del raw[n]
    with zipfile.ZipFile(HERE/'头部连续风扇座_M2_v14_打印五件.3mf','w',zipfile.ZIP_DEFLATED)as z:
        for n,b in raw.items():z.writestr(n,b)

def write_fit_trial_project():
    # Native Bambu two-part project: trial bay + pressure cap, not the whole head.
    trial=trimesh.load(HERE/'20mm连续封闭风扇座_先试装_v14.stl',force='mesh')
    centre=trial.bounds.mean(axis=0);trial.apply_translation(-centre)
    with zipfile.ZipFile(HERE/'头部连续风扇座_M2_v14_打印五件.3mf')as z:raw={n:z.read(n)for n in z.namelist()}
    root=ET.fromstring(raw['3D/3dmodel.model']);res=root.find('m:resources',NS);build=root.find('m:build',NS)
    for obj in list(res):
        if obj.get('id')=='2':res.remove(obj)
    for item in list(build):
        if item.get('objectid')=='2':build.remove(item)
        elif item.get('objectid')=='4':item.set('transform',f'1 0 0 0 1 0 0 0 1 90 128 {-trial.bounds[0,2]:.8f}')
        elif item.get('objectid')=='6':
            tr=item.get('transform').split();tr[9:11]=['150','128'];item.set('transform',' '.join(tr))
        elif item.get('objectid')in ['8','10']:
            tr=item.get('transform').split();tr[9:11]=['90'if item.get('objectid')=='8'else'150','90'];item.set('transform',' '.join(tr))
    for meta in root.findall('m:metadata',NS):
        if meta.get('name')=='Title':meta.text='V14 CLOSED-FLOOR TRIAL CUP / CAP / TWO M2 CLAMPS'
    raw['3D/3dmodel.model']=xml_bytes(root)
    raw['3D/Objects/object_358.model']=mesh_xml(raw['3D/Objects/object_358.model'],trial)
    settings=ET.fromstring(raw['Metadata/model_settings.config'])
    for obj in list(settings.findall('object')):
        if obj.get('id')=='2':settings.remove(obj)
        elif obj.get('id')=='4':
            for meta in obj.findall('.//metadata'):
                if meta.get('key')in ['name','source_file']:meta.set('value','20mm连续封闭风扇座_先试装_v14.stl')
                if 'face_count'in meta.attrib:meta.set('face_count',str(len(trial.faces)))
            for stat in obj.findall('.//mesh_stat'):stat.set('face_count',str(len(trial.faces)))
    plate=settings.find('plate')
    for item in list(plate.findall('model_instance')):
        if item.find("metadata[@key='object_id']").get('value')=='2':plate.remove(item)
    raw['Metadata/model_settings.config']=xml_bytes(settings)
    rel=ET.fromstring(raw['3D/_rels/3dmodel.model.rels'])
    for item in list(rel):
        if item.get('Target')=='/3D/Objects/object_2.model':rel.remove(item)
    raw['3D/_rels/3dmodel.model.rels']=xml_bytes(rel)
    del raw['3D/Objects/object_2.model']
    preview_path=HERE/'v13-v14风扇座简化对比.png'
    if preview_path.exists():
        from PIL import Image
        image=Image.open(preview_path).convert('RGBA')
        for name in ['Metadata/plate_1.png','Metadata/plate_1_small.png','Metadata/plate_no_light_1.png']:
            size=Image.open(io.BytesIO(raw[name])).size;b=io.BytesIO()
            image.resize(size).save(b,format='PNG');raw[name]=b.getvalue()
    with zipfile.ZipFile(HERE/'连续风扇座_M2_v14_先试装四件.3mf','w',zipfile.ZIP_DEFLATED)as z:
        for name,data in raw.items():z.writestr(name,data)

def write_bambu_assembly_project():
    # Wrap the already generated geometry in the same production-extension and
    # model-settings structure as the validated Bambu print project. One object,
    # seven named parts, shared assembly pose; no re-meshing or STL modifications.
    path=HERE/'v14装配查看_含硬件占位_不要打印.3mf'
    with zipfile.ZipFile(path)as z:assembly=ET.fromstring(z.read('3D/3dmodel.model'))
    with zipfile.ZipFile(HERE/'头部连续风扇座_M2_v14_打印五件.3mf')as z:raw={n:z.read(n)for n in z.namelist()}
    objects=assembly.findall('m:resources/m:object',NS)
    parts=[o for o in objects if o.find('m:mesh',NS)is not None]
    assert len(parts)==9,'Native wrapping needs the freshly generated nine-part core assembly'
    object_path='3D/Objects/object_assembly.model'
    model=ET.Element(f'{{{CORE}}}model',unit='millimeter')
    resources=ET.SubElement(model,f'{{{CORE}}}resources')
    for obj in parts:resources.append(obj)
    external=xml_bytes(model)
    root=ET.fromstring(raw['3D/3dmodel.model'])
    for meta in root.findall('m:metadata',NS):
        if meta.get('name')=='Title':meta.text='V14 Bambu assembly VIEW ONLY - DO NOT PRINT HARDWARE PROXIES'
    res=root.find('m:resources',NS);res.clear()
    prod='http://schemas.microsoft.com/3dmanufacturing/production/2015/06'
    obj=ET.SubElement(res,f'{{{CORE}}}object',id='2',type='model',**{f'{{{prod}}}UUID':str(uuid.uuid4())})
    comps=ET.SubElement(obj,f'{{{CORE}}}components')
    for part in parts:
        ET.SubElement(comps,f'{{{CORE}}}component',objectid=part.get('id'),transform='1 0 0 0 1 0 0 0 1 0 0 0',
                      **{f'{{{prod}}}path':'/'+object_path,f'{{{prod}}}UUID':str(uuid.uuid4())})
    build=root.find('m:build',NS);build.clear()
    ET.SubElement(build,f'{{{CORE}}}item',objectid='2',transform='1 0 0 0 1 0 0 0 1 128 139.5 12.63625733',printable='1')
    raw['3D/3dmodel.model']=xml_bytes(root)
    settings=ET.fromstring(raw['Metadata/model_settings.config'])
    for node in list(settings.findall('object')):settings.remove(node)
    obj=ET.SubElement(settings,'object',id='2')
    ET.SubElement(obj,'metadata',key='name',value='v14装配查看_含硬件占位_不要打印')
    ET.SubElement(obj,'metadata',key='extruder',value='1')
    total=0
    for part in parts:
        count=len(part.findall('.//m:triangle',NS));total+=count
        item=ET.SubElement(obj,'part',id=part.get('id'),subtype='normal_part',uuid=str(uuid.uuid4()))
        ET.SubElement(item,'metadata',key='name',value=part.get('name','Assembly part'))
        ET.SubElement(item,'metadata',key='extruder',value='1')
        ET.SubElement(item,'metadata',key='matrix',value='1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1')
        for axis in 'xyz':ET.SubElement(item,'metadata',key='source_offset_'+axis,value='0')
        ET.SubElement(item,'mesh_stat',face_count=str(count),edges_fixed='0',degenerate_facets='0',facets_removed='0',facets_reversed='0',backwards_edges='0')
    ET.SubElement(obj,'metadata',face_count=str(total))
    plate=settings.find('plate')
    for node in list(plate.findall('model_instance')):plate.remove(node)
    instance=ET.SubElement(plate,'model_instance')
    for key,value in [('object_id','2'),('instance_id','0'),('identify_id','200')]:ET.SubElement(instance,'metadata',key=key,value=value)
    raw['Metadata/model_settings.config']=xml_bytes(settings)
    rel=ET.fromstring(raw['3D/_rels/3dmodel.model.rels']);first=next(iter(rel));rel_type=first.get('Type');rel.clear()
    ET.SubElement(rel,'{http://schemas.openxmlformats.org/package/2006/relationships}Relationship',Id='rel-1',Type=rel_type,Target='/'+object_path)
    raw['3D/_rels/3dmodel.model.rels']=xml_bytes(rel)
    for name in list(raw):
        if name.startswith('3D/Objects/'):del raw[name]
    raw[object_path]=external
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED)as z:
        for name,data in raw.items():z.writestr(name,data)

def plot_preview(top,bottom,motor,board,fan,face):
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    fig=plt.figure(figsize=(13,8))
    def draw(ax,s,color,alpha=1):
        a=s.simplify(.12).to_mesh();v=np.asarray(a.vert_properties)[:,:3];f=np.asarray(a.tri_verts)
        ax.add_collection3d(Poly3DCollection(v[f],facecolor=color,alpha=alpha,edgecolor='none'))
    for i in [1,2]:
        ax=fig.add_subplot(2,2,i,projection='3d')
        draw(ax,bottom,'#aaa');draw(ax,motor,'#e2b661');draw(ax,face,'#79adca')
        if i==1:draw(ax,top,'#b4c2ca',.25)
        draw(ax,board,'#64b77c',.65);draw(ax,fan,'#d36969')
        ax.set_xlim(-48,48);ax.set_ylim(-80,60);ax.set_zlim(-14,55);ax.set_box_aspect([96,140,69]);ax.view_init(28,-60 if i==1 else -125)
        ax.set_xlabel('X mm');ax.set_ylabel('Y mm');ax.set_zlabel('Z mm')
        ax.set_title('V14 continuous closed-floor blower cup'if i==1 else'Fixed servo support / assumed board stack / blower')
    ax=fig.add_subplot(2,2,3)
    for s,c,label in [(top,'#738794','Outer shell'),(motor,'#bd933b','Fixed servo support'),(board,'#49a56b','ASSUMED stack'),(fan,'#c45454','20mm blower')]:
        m=mesh_of(s);section=m.section(plane_origin=[0,0,0],plane_normal=[1,0,0])
        if section:
            for line in section.discrete:ax.plot(line[:,1],line[:,2],c=c,lw=1)
        ax.plot([],[],c=c,label=label)
    ax.set_aspect('equal');ax.set_xlim(-82,5);ax.set_ylim(-14,55);ax.set_xlabel('Y mm: nose <---');ax.set_ylabel('Z mm');ax.legend(fontsize=8);ax.grid(alpha=.2);ax.set_title('Actual solid section X=0; hardware = box proxies')
    ax=fig.add_subplot(2,2,4);ax.axis('off')
    ax.text(0,.96,'v14 CLOSED CUP / UPPER INTAKE ONLY\n\nFront expansion: 12 mm\nOriginal ZERO posts: 13 mm, unchanged\nBlower body: 20 x 20 x 6 mm\nBoard stack depth assumption: <=20 mm\nBoard PCB footprint: 65 x 30 mm\nBlower underside: Z=40.81 mm\nPrinted intake cap: Z=52..54 mm\n\nMotor support STL: byte-identical\nRear servo mount geometry: unchanged\n\nMeasure fan tabs/outlet and board stack\nbefore committing to the full print.\nNo measured thermal/flow performance.',va='top',fontsize=11)
    fig.tight_layout();fig.savefig(HERE/'v14装配与空间检查.png',dpi=150);plt.close(fig)

def main():
    input_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in V8.glob('*.stl')}
    old_top=solid(trimesh.load(V8/'头盖_原样.stl',force='mesh'))
    old_bottom=solid(trimesh.load(V8/'头部集成板_M2防脱_v8.stl',force='mesh'))
    face=solid(trimesh.load(V8/'鸭脸_主板M2p5打印螺纹_v8.stl',force='mesh')).translate([0,-ADVANCE,0])
    # Exact registration to the original motor_support asset (same 3616 triangles).
    # Original STL is NOT transformed/re-exported: this pose is only for checking/preview.
    motor_mesh=trimesh.load(V8/'头部集成盖.stl',force='mesh')
    R=np.array([[0,0,-1],[0,1,0],[1,0,0]],float)
    motor_mesh.vertices=motor_mesh.vertices@R.T+[34.00000383,-26.20000196,.39999893]
    motor=solid(motor_mesh)
    top=stretch_front(old_top);bottom=stretch_front(old_bottom)
    # Smoothly raise the curved roof at the PCB's upper corners: no wing blocks.
    top=smooth_crown(top)
    for sign in [-1,1]:
        for cy in [-56,-49,-42,-35]:
            lo,hi=sorted([sign*31.0,sign*43.0])
            top-=box([lo,cy-1.5,33.5],[hi,cy+1.5,40.5])
    pod=blended_fan_pod()
    top=(top+pod)-rounded_rect(32,28,2).extrude(21).translate([0,-45,32])
    # Replace the four open, slender supports with a continuous1.2mm floor
    # tied to the bay walls. Fan seating Z remains40.8. Upper-intake blower ONLY;
    # this floor must not be used if the real blower also draws air from below.
    floor=rounded_rect(32.02,28.02,2.).extrude(1.2).translate([0,-45,39.6])
    top+=floor
    # v9's plate/wall obstructed the side outlet. Replace it with a genuinely
    # hollow quarter-turn channel. Mouth spans the FULL nominal 20x6 outlet face,
    # not a guessed narrower vendor nozzle. Actual hardware still needs measuring.
    cy,cz=-35.0,38.9
    outer_r,inner_r=8.4,1.4
    theta=np.linspace(0,np.pi/2,65)
    polygon=[[-35.01,40.3],[-35.01,47.3]]
    polygon.extend([[cy+outer_r*np.sin(t),cz+outer_r*np.cos(t)]for t in theta])
    polygon.extend([[-26.4,38.2],[-32.9,38.2]])
    polygon.extend([[cy+inner_r*np.sin(t),cz+inner_r*np.cos(t)]for t in theta[::-1]])
    polygon=np.asarray(polygon)
    area=np.sum(polygon[:,0]*np.roll(polygon[:,1],-1)-polygon[:,1]*np.roll(polygon[:,0],-1))/2
    if area<0:polygon=polygon[::-1]
    air_section=md.CrossSection([polygon.tolist()])
    def yz_prism(section,width):
        return section.extrude(width).transform([[0,0,1,-width/2],[1,0,0,0],[0,1,0,0]])
    bend_air=yz_prism(air_section,22)
    duct=yz_prism(air_section.offset(1.2,circular_segments=32),24.4).trim_by_plane([0,1,0],-35.0)
    # Open the bottom: offsetting a hollow profile alone would leave a closed end cap!
    outlet_opening=box([-11,-32.9,32],[11,-26.4,38.21])
    # Close-fit inlet collar, then transition to the existing wider elbow.
    # The declared air path uses the reduced mouth, not the old22x7 inlet box.
    throat_region=box([-30,-35.02,38],[30,-33.39,50])
    throat_air=box([-10.1,-35.02,40.7],[10.1,-33.39,46.9])
    airflow=(bend_air-throat_region)+throat_air+outlet_opening
    collar=box([-11.4,-35.0,40.3],[11.4,-33.4,47.3])
    # This checked free jet continues down in front of the fixed motor support.
    jet=box([-11,-32.9,20],[11,-26.4,38.2])
    # Same RH printed M2.5 cutter as v8, extracted without running its missing v7 dependency.
    tree=ast.parse((V8/'build_variant.py').read_text())
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='helical_groove')
    env={'np':np,'md':md,'trimesh':trimesh,'solid':solid,'PITCH':.45,'MINOR_DIAMETER':2.18,'MAJOR_DIAMETER':2.66}
    exec(compile(ast.Module(body=[node],type_ignores=[]),'v8 thread cutter','exec'),env)
    cutter=env['helical_groove']()+md.Manifold.cylinder(6.5,1.09,circular_segments=144).translate([0,0,-.1])
    for x in [-15.5,15.5]:
        top+=md.Manifold.cylinder(8.2,3.5,circular_segments=96).translate([x,-45,43.8])
        top-=cutter.rotate([180,0,0]).translate([x,-45,52])
        top-=md.Manifold.cylinder(.85,1.35,circular_segments=96).translate([x,-45,51.2])
    cap=rounded_rect(38,34,3).extrude(2).translate([0,-45,52])
    lip=(rounded_rect(30.9,26.9,1.6)-rounded_rect(28.9,24.9,.8)).extrude(1.5).translate([0,-45,50.5])
    for x in [-15.5,15.5]:lip-=md.Manifold.cylinder(3,3.8,circular_segments=96).translate([x,-45,50])
    cap+=lip
    for x in [-15.5,15.5]:
        cap-=md.Manifold.cylinder(5,1.35,circular_segments=96).translate([x,-45,50])
        cap-=md.Manifold.cylinder(.85,2.55,circular_segments=96).translate([x,-45,53.2])
    for x in np.arange(-10.5,10.6,3.5):cap-=box([x-1.1,-55.5,51.9],[x+1.1,-34.5,54.1])
    # Integral close-fitting liner: nominal20 +0.2mm per side. The original
    # wide bay stays as assembly/air space, but no longer locates the fan loosely.
    liner=rounded_rect(22.8,22.8,1.).extrude(7.3).translate([0,-45,39.8])
    liner-=rounded_rect(20.4,20.4,.2).extrude(7.6).translate([0,-45,39.7])
    # Only one provisional wire exit at the unused front-right corner; no
    # blanket four-corner openings. Real wire/outlet orientation must be checked.
    wire_slot=box([8.5,-57.0,40.7],[12.0,-53.5,47.2])
    liner-=wire_slot
    top+=liner
    top=(top+duct+collar)-airflow
    # One lead passage through the outer shelf, not the exhaust channel.
    wire_passage=md.Manifold.cylinder(2.4,1.5,circular_segments=80).translate([12.3,-57.4,39.3])
    top-=wire_passage
    # Only the active diagonal pair is retained. No spare posts or open nut
    # pockets; the ordinary cap's two M2.5 attachment points remain separate.
    hex_r=4.3/np.sqrt(3.)
    hex_section=md.CrossSection([[[hex_r*np.cos(t),hex_r*np.sin(t)]for t in np.arange(6)*np.pi/3]])
    for x,y in POSTS:
        cap-=md.Manifold.cylinder(1.71,3.3,circular_segments=96).translate([x,y,50.4])
        top+=md.Manifold.cylinder(POST_Z-39.8,3.2,circular_segments=96).translate([x,y,39.8])
        top-=md.Manifold.cylinder(16.,1.1,circular_segments=96).translate([x,y,32])
        # Bottom-open steel M2 nut pocket,4.3mm AF; nut is drawn up to Z44.2.
        top-=hex_section.extrude(12.21).translate([x,y,32])
        # Clearance for the removable clamp pad and a normal low M2 screw head.
        top-=md.Manifold.cylinder(3.41,3.0,circular_segments=96).translate([x,y,POST_Z])
    # No isolated pad/bridge foundations or holes under the fan: the continuous
    # floor supports its ears. M2 nut access remains outside the fan chamber.
    for x,y in POSTS:
        top-=md.Manifold.cylinder(16.,1.1,circular_segments=96).translate([x,y,32])
        top-=hex_section.extrude(12.21).translate([x,y,32])
    clamps={k:clamp_ear(sx,sy,EAR_HEIGHT)for k,(sx,sy)in zip(['clampA','clampB'],ACTIVE)}
    # Explicit PCB keep-out trims only tiny residual inner-corner intersections
    # after the smooth deformation, retaining 1mm margin without square exterior wings.
    top-=box([-33.5,-54.2,4],[33.5,-32.2,36])
    top-=airflow  # new clamp foundations must not intrude into the existing duct
    meshes={k:mesh_of(s)for k,s in [('bottom',bottom),('cover',top),('cap',cap),*clamps.items()]}
    for key,m in meshes.items():
        assert m.is_watertight and m.is_winding_consistent,key
        assert len(m.split(only_watertight=False))==1,(key,'disconnected geometry')
        m.export(HERE/FILES[key])
    # Reuse these original parts. No need to reprint them.
    for name in ['头部集成盖.stl','鸭脸_主板M2p5打印螺纹_v8.stl','眼睛_10p5mm防护螺丝固定_v8.stl','M2p5螺纹试样_先打印.stl','M2p5螺纹试样_先打印.3mf']:
        (HERE/name).write_bytes((V8/name).read_bytes())
    protected=box([-100,-37.9,-30],[100,100,29.9])
    bottom_change=((bottom-old_bottom)+(old_bottom-bottom))^protected
    top_change=((top-old_top)+(old_top-top))^protected
    assert bottom_change.volume()<.001,bottom_change.volume()
    assert top_change.volume()<.001,top_change.volume()
    # Old lower shell STL was normalized for printing; assembled position is -12.636257mm.
    bottom_installed=bottom.translate([0,0,-12.63625733])
    old_board=box([-32.5,-41.2,5],[32.5,-41.2+BOARD_DEPTH,35])
    board=old_board.translate([0,-ADVANCE,0])
    board_margin=box([-33.5,-54.2,4],[33.5,-32.2,36])
    fan=box([-10,-55,FAN_Z],[10,-35,FAN_Z+6])
    # Nominal illustration only: assume3mm recessed opposite mounting corners.
    # The drawing does not provide a full3D definition of these recesses.
    for sx,sy in ACTIVE:
        xa,xb=sorted([sx*6.2,sx*10.1]);ya,yb=sorted([-45+sy*6.2,-45+sy*10.1])
        fan-=box([xa,ya,FAN_Z+EAR_HEIGHT],[xb,yb,FAN_Z+6.1])
        fan-=md.Manifold.cylinder(6.2,.7,circular_segments=80).translate([sx*EAR_Q,-45+sy*EAR_Q,FAN_Z-.1])
    fan40=box([-20,-65,FAN_Z],[20,-25,FAN_Z+10])
    checks={'old_assumed_board_vs_motor_overlap_mm3':(old_board^motor).volume(),
            'new_assumed_board_vs_motor_overlap_mm3':(board^motor).volume(),
            'new_assumed_board_vs_outer_shell_overlap_mm3':(board^top).volume(),
            'new_assumed_board_vs_bottom_overlap_mm3':(board^bottom_installed).volume(),
            'pcb_envelope_plus_1mm_margin_vs_shell_overlap_mm3':(board_margin^top).volume(),
            'fan20_vs_outer_shell_overlap_mm3':(fan^top).volume(),
            'fan20_vs_intake_cap_overlap_mm3':(fan^cap).volume(),
            'fan20_vs_assumed_board_overlap_mm3':(fan^board).volume(),
            'fan40_same_location_vs_outer_shell_overlap_mm3':(fan40^top).volume(),
            'fan40_same_location_vs_cap_overlap_mm3':(fan40^cap).volume(),
            'side_inlet_bend_and_downward_exit_vs_shell_overlap_mm3':(airflow^top).volume(),
            'downward_jet_vs_shell_overlap_mm3':(jet^top).volume(),
            'downward_jet_vs_assumed_board_overlap_mm3':(jet^board).volume(),
            'downward_jet_vs_motor_support_overlap_mm3':(jet^motor).volume()}
    for k in ['new_assumed_board_vs_motor_overlap_mm3','new_assumed_board_vs_outer_shell_overlap_mm3',
              'new_assumed_board_vs_bottom_overlap_mm3','pcb_envelope_plus_1mm_margin_vs_shell_overlap_mm3','fan20_vs_outer_shell_overlap_mm3','fan20_vs_assumed_board_overlap_mm3',
              'side_inlet_bend_and_downward_exit_vs_shell_overlap_mm3','downward_jet_vs_shell_overlap_mm3',
              'downward_jet_vs_assumed_board_overlap_mm3','downward_jet_vs_motor_support_overlap_mm3']:
        assert checks[k]<.01,(k,checks[k])
    for key,part in clamps.items():
        checks[key+'_vs_shell_mm3']=(part^top).volume()
        checks[key+'_vs_airway_mm3']=(part^airflow).volume()
        checks[key+'_vs_cap_mm3']=(part^cap).volume()
        checks[key+'_nominal_ear_preload_mm3']=(part^fan).volume()
        assert checks[key+'_vs_shell_mm3']<.01,(key,'shell',checks[key+'_vs_shell_mm3'])
        assert checks[key+'_vs_airway_mm3']<.01,(key,'airway')
        assert checks[key+'_vs_cap_mm3']<.01,(key,'cap')
        assert .20<checks[key+'_nominal_ear_preload_mm3']<.40,(key,'nominal preload')
    assert checks['fan20_vs_intake_cap_overlap_mm3']<.01
    for sx,sy in ACTIVE:
        x,y=sx*14.5,-45+sy*12.5
        bolt=md.Manifold.cylinder(6.,1.,circular_segments=80).translate([x,y,42.2])+md.Manifold.cylinder(2.,1.9,circular_segments=80).translate([x,y,48.2])
        assert (bolt^cap).volume()<.01 and (bolt^fan).volume()<.01 and (bolt^board_margin).volume()<.01
    assert input_hashes=={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in V8.glob('*.stl')}
    report={'status':'FIT-CHECK PROTOTYPE; not printed, no thermal or hardware validation',
            'front_advance_mm':ADVANCE,'split_plane_Y_mm':CUT,
            'style':'v11 exterior retained; continuous closed-floor fan cup, two active M2 posts, no four support rods',
            'fan_floor_thickness_mm':1.2,'fan_floor_bottom_Z_mm':39.6,
            'fan_intake_assumption':'UPPER INTAKE ONLY; bottom-intake blowers are incompatible with this sealed floor',
            'nominal_fan_seat_XY_mm':[20.4,20.4],'nominal_side_clearance_mm':.2,
            'nominal_ear_preload_mm':.05,'pressure_cap':'ordinary cap without edge pressure bars; separate diagonal M2 clamps',
            'fan_mounting_holes':'original1.4mm holes preserved; M2 screws only pass through outer clamp pads and printed posts',
            'vendor_diagonal_mm':HOLE_DIAGONAL,'inferred_symmetric_XY_pitch_mm':2*EAR_Q,
            'assumed_ear_height_mm':EAR_HEIGHT,'ear_pressure_centres_XY':[[sx*EAR_Q,-45+sy*EAR_Q]for sx,sy in ACTIVE],
            'outer_M2_post_centres_XY':POSTS,'active_M2_post_centres_XY':[[sx*14.5,-45+sy*12.5]for sx,sy in ACTIVE],
            'steel_M2_nut_pocket_AF_mm':4.3,'M2_nut_upper_stop_Z_mm':44.21,
            'corner_wire_clearance':'one front-right liner slot and3mm shelf passage; seal around actual leads without pinching',
            'wire_passage_XYZ_mm':[12.3,-57.4,39.3],'wire_passage_diameter_mm':3.0,
            'side_air_mouth_XZ_mm':[20.2,6.2],'downward_exit_XY_mm':[22,6.5],
            'downward_exit_Y_range_mm':[-32.9,-26.4],'downward_exit_Z_mm':38.2,
            'bend_inner_radius_mm':inner_r,'bend_wall_mm':1.2,'motor_support_unchanged_SHA256':input_hashes['头部集成盖.stl'],
            'rear_servo_region_XYZ':[[-100,-37.9,-30],[100,100,29.9]],
            'bottom_changes_in_protected_region_mm3':bottom_change.volume(),'outer_shell_changes_in_protected_region_mm3':top_change.volume(),
            'ZERO_mount_posts':'13mm and existing M2.5x0.45 threads unchanged; face installed 12mm forward',
            'assumed_BOARD_depth_mm':BOARD_DEPTH,'assumed_BOARD_PCB_XZ_mm':[65,30],
            'fan_body_mm':[20,20,6],'fan_install_bounds_XYZ':mesh_of(fan).bounds.tolist(),
            'fan_top_to_cap_inner_face_mm':52-(FAN_Z+6),'new_max_head_Z_mm':float(meshes['cap'].bounds[1,2]),
            'checks':checks,'parts':{k:{'watertight':m.is_watertight,'connected_solids':len(m.split()),'bounds':m.bounds.tolist(),'volume_mm3':float(m.volume)}for k,m in meshes.items()},
            'assumptions':['Upper intake only: do not seal a real blower bottom intake; real backside has not been supplied',
                           'Nominal20x20x6 model only; vendor footprint20+/-0.5mm and thickness6+/-0.3mm are NOT guaranteed to fit this close seat',
                           'Vendor two1.4+/-0.2mm holes are not drilled or used for cap M2.5 screws; real outlet/cable geometry still unknown',
                           '23mm diagonal is used to infer symmetric45deg hole coordinates; drawing lacks independentXY coordinates',
                           '3mm corner recess/ear height is provisional, not independently verified; alternative6mm clamp STLs supplied',
                           '0.05mm ear pressure is intended elastic preload; actual clamp force and printed durability not tested',
                           'Board envelope must include components/connectors; cable bend space not modeled',
                           'Motor support registered to original motor_support shape; no user assembled photograph provided',
                           'Camera/eye/ToF relative geometry unchanged, inherited tight clearances remain',
                           '40mm comparison is only this mounting bay, not a proof no other design could fit it',
                           'Front mass/optical offsets change; robot balance and navigation calibration need review before deployment']}
    (HERE/'空间与不变孔位检查.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    # Cheap trial piece with the actual fan shelves, tie slots, guide and cap threads.
    trial=mesh_of(top^box([-19.5,-63,37],[19.5,-24,52.1]))
    trial.apply_translation([0,43.5,-37])
    assert trial.is_watertight and len(trial.split())==1
    trial.export(HERE/'20mm连续封闭风扇座_先试装_v14.stl')
    for key,(sx,sy)in zip(['A','B'],ACTIVE):
        m=mesh_of(clamp_ear(sx,sy,6.0));assert m.is_watertight and len(m.split())==1
        m.export(HERE/f'备用压耳_6mm平面_{key}_v14.stl')
    # Single assembled object for viewing; includes box proxies that MUST NOT be printed.
    root=ET.Element(f'{{{CORE}}}model',unit='millimeter')
    ET.SubElement(root,f'{{{CORE}}}metadata',name='Title').text='V14 ASSEMBLY VIEW ONLY - DO NOT PRINT HARDWARE BOX PROXIES'
    resources=ET.SubElement(root,f'{{{CORE}}}resources')
    assembled=[('Round shell / diagonal M2 posts',top),('Ordinary intake cap / M2.5 fasteners',cap),('Lower shell',bottom_installed),
               ('Existing face installed 12mm forward',face),('UNCHANGED servo support',motor),
               ('ASSUMED PCB stack DO NOT PRINT',board),('ASSUMED blower / provisional3mm ears DO NOT PRINT',fan),
               ('Diagonal M2 clamp A',clamps['clampA']),('Diagonal M2 clamp B',clamps['clampB'])]
    for i,(name,shape)in enumerate(assembled,1):
        obj=ET.SubElement(resources,f'{{{CORE}}}object',id=str(i),type='model',name=name)
        m=mesh_of(shape);node=ET.SubElement(obj,f'{{{CORE}}}mesh')
        vertices=ET.SubElement(node,f'{{{CORE}}}vertices');triangles=ET.SubElement(node,f'{{{CORE}}}triangles')
        for v in m.vertices:ET.SubElement(vertices,f'{{{CORE}}}vertex',**{c:f'{t:.7f}'for c,t in zip('xyz',v)})
        for f in m.faces:ET.SubElement(triangles,f'{{{CORE}}}triangle',**{f'v{k+1}':str(t)for k,t in enumerate(f)})
    obj=ET.SubElement(resources,f'{{{CORE}}}object',id='20',type='model',name='ASSEMBLY VIEW ONLY')
    comps=ET.SubElement(obj,f'{{{CORE}}}components')
    for i in range(1,len(assembled)+1):ET.SubElement(comps,f'{{{CORE}}}component',objectid=str(i))
    build=ET.SubElement(root,f'{{{CORE}}}build');ET.SubElement(build,f'{{{CORE}}}item',objectid='20',transform='1 0 0 0 1 0 0 0 1 128 139.5 12.63625733')
    content=xml_bytes(root)
    with zipfile.ZipFile(HERE/'v14装配查看_含硬件占位_不要打印.3mf','w',zipfile.ZIP_DEFLATED)as z:
        z.writestr('3D/3dmodel.model',content)
        z.writestr('[Content_Types].xml','<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr('_rels/.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    plot_preview(top,bottom_installed,motor,board,fan,face)
    write_print_project(meshes)
    write_fit_trial_project()
    write_bambu_assembly_project()
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
