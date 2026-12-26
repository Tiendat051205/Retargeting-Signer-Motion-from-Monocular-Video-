"""Run inside Blender with SignAvatar.blend open. Saves a separate animated blend."""
import bpy
import json
import math
import statistics
import traceback
from pathlib import Path
from mathutils import Vector, Matrix, Quaternion

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "models"
DATA = ROOT / "data" / "landmarks" / "demo_2s_4s" / "landmarks.json"
BASE_BLEND = OUT / "SignAvatar.blend"

def axes(direction, normal):
    y = Vector(direction)
    if y.length < 1e-8:
        return None
    y.normalize()
    z = Vector(normal) - y * Vector(normal).dot(y)
    if z.length < 1e-8:
        z = y.cross(Vector((1, 0, 0)))
    if z.length < 1e-8:
        z = y.cross(Vector((0, 0, 1)))
    z.normalize()
    x = y.cross(z).normalized()
    return Matrix((x, y, x.cross(y))).transposed()

def mp(p):
    return Vector((p["x"], p["z"], -p["y"]))

def run():
    if not Path(bpy.data.filepath).samefile(BASE_BLEND):
        raise RuntimeError("Open the source SignAvatar.blend before running this script.")
    data = json.loads(DATA.read_text(encoding="utf-8"))
    frames = data["frames"]
    rig = bpy.data.objects["SignAvatar_Rig"]
    mesh = bpy.data.objects["SignAvatar_Mesh"]
    keys = mesh.data.shape_keys
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, len(frames)
    scene.render.fps = round(data.get("fps", 30))
    scene.render.fps_base = 1.0
    if rig.animation_data:
        rig.animation_data.action = None
        for track in rig.animation_data.nla_tracks:
            track.mute = True
        for driver in rig.animation_data.drivers:
            driver.mute = True
    if keys and keys.animation_data:
        keys.animation_data.action = None
        for track in keys.animation_data.nla_tracks:
            track.mute = True
        for driver in keys.animation_data.drivers:
            driver.mute = True
    for p in rig.pose.bones:
        p.rotation_mode = 'QUATERNION'
        p.rotation_quaternion = (1, 0, 0, 0)
        p.location = (0, 0, 0)
        p.scale = (1, 1, 1)
    if keys:
        for k in keys.key_blocks:
            if k.name != "Basis":
                k.value = 0
    bpy.context.view_layer.update()
    bones = rig.data.bones
    pb = rig.pose.bones
    names = [f"{part}.{side}" for side in ("L", "R") for part in ("upper_arm", "forearm", "hand")]
    fingers = ("thumb", "index", "middle", "ring", "pinky")
    names += [f"f_{f}.{i:02d}.{s}" for s in ("L", "R") for f in fingers for i in range(1, 4)]
    for n in names + ["head", "jaw"]:
        if n not in bones:
            raise RuntimeError("Missing bone: " + n)
    rest = {b.name: b.matrix_local.to_quaternion() for b in bones}
    previous = {}
    def orient(name, global_q, posed):
        bone = bones[name]
        parent = bone.parent
        parent_rest = rest[parent.name] if parent else Quaternion()
        parent_pose = posed.get(parent.name, parent_rest) if parent else Quaternion()
        local = rest[name].inverted() @ parent_rest @ parent_pose.inverted() @ global_q
        local.normalize()
        if name in previous and local.dot(previous[name]) < 0:
            local.negate()
        previous[name] = local.copy()
        pb[name].rotation_quaternion = local
        posed[name] = global_q.copy()
    payload = [f.get("landmarks") or {} for f in frames]
    widths = [(mp(p["pose_world"][11])-mp(p["pose_world"][12])).length
              for p in payload if len(p.get("pose_world") or []) >= 25]
    width = (bones["upper_arm.L"].head_local-bones["upper_arm.R"].head_local).length
    scale = width / statistics.median(w for w in widths if w > .05)
    poses = [p.get("pose_world") or [] for p in payload]
    # Smooth 3 adjacent observations, preserving the time axis.
    def pose_point(t, j):
        vals = [mp(poses[i][j]) for i in range(max(0,t-1),min(len(frames),t+2)) if len(poses[i]) > j]
        return sum(vals, Vector()) / len(vals) if vals else None
    # Associate detected hands with anatomical pose wrists in original image coordinates.
    hand_obs = {"L": {}, "R": {}}
    for t, p in enumerate(payload):
        pose = p.get("pose") or []
        if len(pose) < 17:
            continue
        used = set()
        for h in p.get("hands") or []:
            hp = h.get("landmarks") or []
            hw = h.get("world_landmarks") or []
            if len(hp) < 21 or len(hw) < 21:
                continue
            def dist(side):
                q = pose[15 if side == "L" else 16]
                return (hp[0].get("original_x",0)-q.get("original_x",0))**2 + (hp[0].get("original_y",0)-q.get("original_y",0))**2
            options = [s for s in ("L","R") if s not in used]
            if not options:
                break
            side = min(options, key=dist)
            if dist(side) < .12**2:
                hand_obs[side][t] = [mp(v) for v in hw]
                used.add(side)
    def hand_points(side,t):
        obs = hand_obs[side]
        if not obs:
            return None
        before = max((i for i in obs if i <= t), default=None)
        after = min((i for i in obs if i >= t), default=None)
        if before is None or after is None:
            nearest = after if before is None else before
            return obs[nearest] if abs(t-nearest) <= 8 else None
        if after-before > 9:
            return None
        if before == after:
            nearby = [obs[i] for i in range(max(0,t-1), min(len(frames),t+2)) if i in obs]
            return [sum((v[j] for v in nearby),Vector())/len(nearby) for j in range(21)]
        a = (t-before)/(after-before)
        return [obs[before][j].lerp(obs[after][j],a) for j in range(21)]
    def solve(side, wrist, hint, posed):
        un, fn = "upper_arm."+side, "forearm."+side
        shoulder = bones[un].head_local.copy()
        axis = wrist-shoulder
        if axis.length < 1e-6:
            return
        d = axis.length
        axis.normalize()
        l1, l2 = bones[un].length, bones[fn].length
        d = max(abs(l1-l2)+.001, min(l1+l2-.001,d))
        target = shoulder+axis*d
        along = (l1*l1-l2*l2+d*d)/(2*d)
        h = math.sqrt(max(0,l1*l1-along*along))
        out = hint-shoulder
        out -= axis*out.dot(axis)
        if out.length < 1e-6:
            out = Vector((0,-1,0)) - axis*axis.dot(Vector((0,-1,0)))
        if out.length < 1e-6:
            return
        elbow = shoulder + along*axis + h*out.normalized()
        hinge = (elbow-shoulder).cross(target-elbow)
        if hinge.length < 1e-8:
            return
        for name, direction in ((un,elbow-shoulder),(fn,target-elbow)):
            # Bone local X is the bend axis.
            y = direction.normalized()
            x = hinge.normalized()
            z = x.cross(y).normalized()
            rot = Matrix((x,y,z)).transposed().to_quaternion()
            orient(name, rot, posed)
    for t, p in enumerate(payload):
        frame = t+1
        posed = {}
        for side, si, ei, wi in (("L",11,13,15),("R",12,14,16)):
            sh, el, wr = (pose_point(t,j) for j in (si,ei,wi))
            if sh is not None and el is not None and wr is not None:
                anchor = bones["upper_arm."+side].head_local
                solve(side, anchor+(wr-sh)*scale, anchor+(el-sh)*scale, posed)
            hp = hand_points(side,t)
            if hp and "forearm."+side in posed:
                hn = "hand."+side
                normal = (hp[5]-hp[0]).cross(hp[17]-hp[0])
                direction = hp[9]-hp[0]
                target = axes(direction,normal)
                src = bones[hn].matrix_local.to_3x3()
                source = axes(bones[hn].tail_local-bones[hn].head_local, src.col[2])
                if target and source:
                    q = (target @ source.transposed() @ src).to_quaternion()
                    orient(hn,q,posed)
                for f, start in zip(fingers,(1,5,9,13,17)):
                    for seg in range(3):
                        name = f"f_{f}.{seg+1:02d}.{side}"
                        b = bones[name]
                        src = b.matrix_local.to_3x3()
                        source = axes(b.tail_local-b.head_local,src.col[2])
                        target = axes(hp[start+seg+1]-hp[start+seg],normal)
                        if source and target:
                            orient(name,(target @ source.transposed() @ src).to_quaternion(),posed)
        face = p.get("face") or {}
        bs = face.get("blendshapes") or {}
        mouth = bs.get("mouth_jaw") or {}
        eyes = bs.get("eyes") or {}
        cheeks = bs.get("cheeks_nose") or {}
        def val(d,k):
            return max(0.0,min(1.0,float(d.get(k,0))))
        opening = val(mouth,"jawOpen")
        # Source rig uses +X for jaw opening. Drivers are muted and values baked.
        orient("jaw", rest["jaw"] @ Quaternion((1,0,0),math.radians(13)*opening), posed)
        rig["mouth_open"] = opening
        rig.keyframe_insert(data_path='["mouth_open"]',frame=frame)
        shapes = {
            "MouthOpen": opening, "TeethReveal": min(1,opening*4),
            "Pucker": val(mouth,"mouthPucker"), "Round": val(mouth,"mouthFunnel"),
            "Wide": (val(mouth,"mouthStretchLeft")+val(mouth,"mouthStretchRight"))/2,
            "LipsPressed": (val(mouth,"mouthPressLeft")+val(mouth,"mouthPressRight"))/2,
            "MouthSmile": (val(mouth,"mouthSmileLeft")+val(mouth,"mouthSmileRight"))/2,
            "MouthFrown": (val(mouth,"mouthFrownLeft")+val(mouth,"mouthFrownRight"))/2,
            "CheekPuff": val(cheeks,"cheekPuff"),
            "EyeBlinkL": val(eyes,"eyeBlinkLeft"), "EyeBlinkR": val(eyes,"eyeBlinkRight"),
        }
        if keys:
            for name,value in shapes.items():
                if name in keys.key_blocks:
                    k = keys.key_blocks[name]
                    k.value = value
                    k.keyframe_insert(data_path="value",frame=frame)
        # Face transformation uses camera X-right, Y-up, Z-toward camera.
        mats = face.get("facial_transformation_matrices") or []
        if mats:
            try:
                r = Matrix(mats[0]).to_3x3().normalized().to_quaternion()
                c = Matrix(((1,0,0),(0,0,-1),(0,1,0))).to_quaternion()
                head_q = c @ r @ c.inverted()
                orient("head",head_q @ rest["head"],posed)
            except (ValueError, TypeError):
                pass
        for name in names + ["head","jaw"]:
            pb[name].keyframe_insert(data_path="rotation_quaternion",frame=frame,group=name)
    scene.frame_set(1)
    rig["mocap_source"] = str(DATA)
    rig["mocap_note"] = "Draft MediaPipe retarget; hand gaps and depth estimates require visual review."
    bpy.context.view_layer.update()
    path = OUT / "SignAvatar_657423070_2s_4s.blend"
    # Save with the viewport showing the avatar, not the Python console.
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.overlay.show_overlays = False
                space.region_3d.view_location = (0,0,1.3)
                space.region_3d.view_distance = 3.2
                space.region_3d.view_rotation = Quaternion((1,0,0),math.pi/2)
                space.region_3d.view_perspective = 'ORTHO'
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    (OUT / "retarget_657423070_status.json").write_text(json.dumps({
        "status":"saved","blend":str(path),"frames":len(frames),
        "hand_observations":{s:len(v) for s,v in hand_obs.items()},
        "scale":scale,"note":"Draft retarget; inspect hand contact and face visually."
    },ensure_ascii=False,indent=2),encoding="utf-8")
try:
    run()
except Exception:
    (OUT / "retarget_657423070_error.txt").write_text(traceback.format_exc(),encoding="utf-8")
    raise
