"""Measure Remy's chest and head bones, placed in the seated solve (plain Python)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import bpy
import c_riders as CR
from c_common import S


def measure_remy():
    """Return car-local CHEST and HEAD points from Remy's rig after riders build."""
    arm = S["riders"]["remy"]
    car0 = S["train"]["cars"][0]["root"]
    bpy.context.view_layer.update()
    inv = car0.matrix_world.inverted()
    mw = inv @ arm.matrix_world
    info = {}
    for nm in ("mixamorig:Hips", "mixamorig:Spine", "mixamorig:Spine1", "mixamorig:Spine2",
               "mixamorig:Neck", "mixamorig:Head", "mixamorig:HeadTop_End"):
        pb = arm.pose.bones.get(nm)
        if pb is None:
            continue
        info[nm] = (mw @ pb.head, mw @ pb.tail)
    for nm, (hd, tl) in info.items():
        print("[heartline] bone %-22s head=(%.3f, %.3f, %.3f) tail=(%.3f, %.3f, %.3f)" % (
            nm, hd.x, hd.y, hd.z, tl.x, tl.y, tl.z), flush=True)
    spec = CR.RIDER_SPECS["remy"]
    ax, ay, az = spec["arm_loc"]
    sp2 = info["mixamorig:Spine2"][0]
    hd0, hd1 = info["mixamorig:Head"]
    # heart point: centre of the chest, a touch forward of the spine joint, on the seat centreline
    chest = (round(ax, 3), round(sp2.y + 0.035, 3), round(sp2.z - 0.02, 3))
    # head centre: 45 % of the way up the head bone
    k = 0.45
    head = (round(hd0.x + k * (hd1.x - hd0.x), 3), round(hd0.y + k * (hd1.y - hd0.y), 3),
            round(hd0.z + k * (hd1.z - hd0.z), 3))
    print("[heartline] measured remy: spine2=(%.3f, %.3f, %.3f) headbone=(%.3f, %.3f, %.3f)->(%.3f, %.3f, %.3f)" % (
        sp2.x, sp2.y, sp2.z, hd0.x, hd0.y, hd0.z, hd1.x, hd1.y, hd1.z), flush=True)
    print("[heartline] CHOSEN CHEST=%s HEAD=%s" % (repr(chest), repr(head)), flush=True)
    return chest, head, info
