import os
import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad")
import ezdxf
from ezdxf.addons import odafc
from ezdxf import bbox
import math
import re

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

# Import helper functions from get_t_l_w.py
from get_t_l_w import (
    DrawingContext, get_entity_segments, check_component_closed,
    get_component_vertices_and_segments, are_components_connected,
    get_dimensions_on_component
)

def debug_file(filepath):
    doc = odafc.readfile(filepath)
    ctx = DrawingContext(doc, os.path.basename(filepath))
    entities = ctx.geom_entities
    print(f"Total geometric entities after filtering: {len(entities)}")

    cache = bbox.Cache()

    # Step 1: Overlap clustering
    components = []
    for ent in entities:
        ext = bbox.extents([ent], cache=cache)
        if not ext.has_data:
            continue
        ebbox = (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y)
        merged = False
        for comp in components:
            cx1, cy1, cx2, cy2 = comp['bbox']
            overlap = not (ebbox[2] < cx1 or ebbox[0] > cx2) and \
                      not (ebbox[3] < cy1 or ebbox[1] > cy2)
            if overlap:
                comp['entities'].append(ent)
                comp['bbox'] = (min(cx1, ebbox[0]), min(cy1, ebbox[1]),
                                max(cx2, ebbox[2]), max(cy2, ebbox[3]))
                merged = True
                break
        if not merged:
            components.append({'entities': [ent], 'bbox': ebbox})

    print(f"\n[Step 1] After overlap clustering: {len(components)} components")
    for i, c in enumerate(components):
        types = {}
        for e in c['entities']:
            types[e.dxftype()] = types.get(e.dxftype(), 0) + 1
        print(f"  Comp {i}: bbox={c['bbox']}, types={types}")

    # Step 2: Connectedness merging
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
                    components[i]['bbox'] = (min(ix1, jx1), min(iy1, jy1),
                                             max(ix2, jx2), max(jy2, jy2))
                    components[i].pop('vertices', None)
                    components[i].pop('segments', None)
                    components.pop(j)
                    merged = True
                else:
                    j += 1
            i += 1

    print(f"\n[Step 2] After connectedness merge: {len(components)} components")
    for i, c in enumerate(components):
        types = {}
        for e in c['entities']:
            types[e.dxftype()] = types.get(e.dxftype(), 0) + 1
        print(f"  Comp {i}: bbox={c['bbox']}, types={types}")

    # Step 3: Inclusion merging
    components.sort(key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]), reverse=True)
    merged_components = []
    for comp in components:
        cx1, cy1, cx2, cy2 = comp['bbox']
        placed = False
        for m_comp in merged_components:
            mx1, my1, mx2, my2 = m_comp['bbox']
            if mx1 <= cx1 and cx2 <= mx2 and my1 <= cy1 and cy2 <= my2:
                m_comp['entities'].extend(comp['entities'])
                placed = True
                break
        if not placed:
            merged_components.append(comp)

    print(f"\n[Step 3] After inclusion check: {len(merged_components)} components")

    # Step 4: Closed filter
    closed = [c for c in merged_components if check_component_closed(c['entities'])]
    active = closed if closed else merged_components

    print(f"\n[Step 4] After closed filter: {len(active)} active components")
    for i, c in enumerate(active):
        x1, y1, x2, y2 = c['bbox']
        w = x2 - x1; h = y2 - y1
        area = w * h
        dims = get_dimensions_on_component(ctx, c)
        is_closed = check_component_closed(c['entities'])
        print(f"  Comp {i}: bbox={c['bbox']}, w={w:.1f}, h={h:.1f}, area={area:.1f}, closed={is_closed}, dims={dims}")

if __name__ == "__main__":
    debug_file(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.12-1.dwg")
