import os
import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad")
import ezdxf
from ezdxf.addons import odafc
from ezdxf import bbox
import re

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

from get_t_l_w import DrawingContext, are_components_connected, check_component_closed

def get_dimensions_on_component(ctx, comp, tol=15.0):
    x1, y1, x2, y2 = comp['bbox']
    cx1, cy1, cx2, cy2 = x1 - tol, y1 - tol, x2 + tol, y2 + tol
    associated_dims = []
    cache = bbox.Cache()
    for dim in ctx.msp.query("DIMENSION"):
        in_comp = False
        try:
            if hasattr(dim.dxf, 'defpoint2'):
                dp2 = dim.dxf.defpoint2
                if cx1 <= dp2.x <= cx2 and cy1 <= dp2.y <= cy2:
                    in_comp = True
            if hasattr(dim.dxf, 'defpoint3'):
                dp3 = dim.dxf.defpoint3
                if cx1 <= dp3.x <= cx2 and cy1 <= dp3.y <= cy2:
                    in_comp = True
        except Exception:
            pass
        if not in_comp:
            try:
                ext = bbox.extents([dim], cache=cache)
                if ext.has_data:
                    dx1, dy1 = ext.extmin.x, ext.extmin.y
                    dx2, dy2 = ext.extmax.x, ext.extmax.y
                    # 容差收窄到 15.0
                    ex1, ey1, ex2, ey2 = x1 - 15.0, y1 - 15.0, x2 + 15.0, y2 + 15.0
                    overlap = not (dx2 < ex1 or dx1 > ex2) and not (dy2 < ey1 or dy1 > ey2)
                    if overlap:
                        in_comp = True
            except Exception:
                pass
        if in_comp:
            try:
                raw_text = dim.dxf.text.strip() if hasattr(dim.dxf, 'text') else ""
                clean_text = re.sub(r'\\{[^}]*}', '', raw_text)
                clean_text = re.sub(r'%%C|%%c', '∮', clean_text)
                if hasattr(dim, 'get_measurement'):
                    meas = dim.get_measurement()
                    if '<>' in clean_text:
                        meas_str = str(int(meas)) if isinstance(meas, float) and meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')
                        clean_text = clean_text.replace('<>', meas_str)
                    elif not clean_text.strip():
                        clean_text = str(int(meas)) if isinstance(meas, float) and meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')
                associated_dims.append(clean_text.strip())
            except Exception:
                pass
    return [d for d in associated_dims if d]

def test():
    doc = odafc.readfile(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.12-1.dwg")
    ctx = DrawingContext(doc, "WGWF36DH.3.12-1.dwg")
    msp = doc.modelspace()
    cache = bbox.Cache()
    overall = bbox.extents(msp, cache=cache)
    ow = overall.extmax.x - overall.extmin.x
    oh = overall.extmax.y - overall.extmin.y

    ignored_layers = {"defpoints", "中心线", "尺寸标注", "标注层", "标注线", "文字标注", "文字", "双点划", "双点", "phantom", "双划"}
    entities = []
    for ent in msp:
        if ent.dxftype() in {"DIMENSION", "TEXT", "MTEXT", "LEADER", "HATCH", "INSERT"}:
            continue
        layer_name = ent.dxf.layer.lower()
        if any(il in layer_name for il in ignored_layers) or "˫" in layer_name or "㻭" in layer_name:
            continue
        ext = bbox.extents([ent], cache=cache)
        if not ext.has_data:
            continue
        ex1, ey1, ex2, ey2 = ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y
        ew = ex2 - ex1
        eh = ey2 - ey1
        tol = 10.0
        if (abs(ex1 - overall.extmin.x) < tol and abs(ex2 - overall.extmax.x) < tol and ew > 0.7 * ow) or \
           (abs(ey1 - overall.extmin.y) < tol and abs(ey2 - overall.extmax.y) < tol and eh > 0.7 * oh):
            continue
        if ew > 0.8 * ow or eh > 0.8 * oh:
            continue
        entities.append(ent)

    components = []
    for ent in entities:
        ext = bbox.extents([ent], cache=cache)
        ebbox = (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y)
        merged = False
        for comp in components:
            cx1, cy1, cx2, cy2 = comp['bbox']
            overlap = not (ebbox[2] < cx1 or ebbox[0] > cx2) and not (ebbox[3] < cy1 or ebbox[1] > cy2)
            if overlap:
                comp['entities'].append(ent)
                comp['bbox'] = (min(cx1, ebbox[0]), min(cy1, ebbox[1]), max(cx2, ebbox[2]), max(cy2, ebbox[3]))
                merged = True
                break
        if not merged:
            components.append({'entities': [ent], 'bbox': ebbox})

    merged = True
    while merged:
        merged = False
        i = 0
        while i < len(components):
            j = i + 1
            while j < len(components):
                if are_components_connected(components[i], components[j], tol=1.0):
                    components[i]['entities'].extend(components[j]['entities'])
                    ix1, iy1, ix2, iy2 = components[i]['bbox']
                    jx1, jy1, jx2, jy2 = components[j]['bbox']
                    components[i]['bbox'] = (min(ix1, jx1), min(iy1, jy1), max(ix2, jx2), max(jy2, jy2))
                    components.pop(j)
                    merged = True
                else:
                    j += 1
            i += 1

    for i, c in enumerate(components):
        w = c['bbox'][2] - c['bbox'][0]
        h = c['bbox'][3] - c['bbox'][1]
        dims = get_dimensions_on_component(ctx, c, tol=15.0)
        print(f"Comp {i}: bbox={c['bbox']}, w={w:.1f}, h={h:.1f}, dims={dims}")

if __name__ == "__main__":
    test()
