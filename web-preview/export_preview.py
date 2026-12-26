import bpy
import traceback
from pathlib import Path
out=Path("/Users/macbookair/Documents/ChatGPT/Đồ án/bao-cao-hinh-anh")
try:
    bpy.ops.object.select_all(action='DESELECT')
    rig=bpy.data.objects["SignAvatar_Rig"]
    mesh=bpy.data.objects["SignAvatar_Mesh"]
    rig.select_set(True)
    mesh.select_set(True)
    bpy.context.view_layer.objects.active=rig
    bpy.ops.export_scene.gltf(filepath=str(out/"avatar_preview.glb"),export_format='GLB',
        use_selection=True,export_animations=True,export_animation_mode='SCENE',
        export_morph=True,export_skins=True)
    (out/"export_status.txt").write_text("DONE")
except Exception:
    (out/"export_status.txt").write_text(traceback.format_exc())
    raise
