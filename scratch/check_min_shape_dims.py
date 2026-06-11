import os
import ezdxf
from ezdxf.addons import odafc
from ezdxf import bbox
import math
import re

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

class DrawingContext:
    def __init__(self, doc, filename: str):
        self._doc = doc
        self._filename = filename
        self.filename_lower = filename.lower()
        self.msp = self._doc.modelspace()

    @property
    def geom_entities(self):
        ignored_types = {"DIMENSION", "TEXT", "MTEXT", "LEADER", "HATCH", "INSERT"}
        ignored_layers = {"defpoints", "中心线", "尺寸标注", "标注层", "标注线", "文字标注", "文字"}
        cache = bbox.Cache()

        overall = bbox.extents(self.msp, cache=cache)
        if not overall.has_data:
            return []
        ox1, oy1 = overall.extmin.x, overall.extmin.y
        ox2, oy2 = overall.extmax.x, overall.extmax.y
        ow = ox2 - ox1
        oh = oy2 - oy1

        entities = []
        for ent in self.msp:
            if ent.dxftype() in ignored_types:
                continue
            layer_name = ent.dxf.layer.lower()
            if any(il in layer_name for il in ignored_layers):
                continue
            ext = bbox.extents([ent], cache=cache)
            if not ext.has_data:
                continue
            ex1, ey1 = ext.extmin.x, ext.extmin.y
            ex2, ey2 = ext.extmax.x, ext.extmax.y
            ew = ex2 - ex1
            eh = ext.extmax.y - ext.extmin.y
            tol = 10.0
            if (abs(ex1 - ox1) < tol and abs(ex2 - ox2) < tol and ew > 0.7 * ow) or \
               (abs(ey1 - oy1) < tol and abs(ey2 - oy2) < tol and eh > 0.7 * oh):
                continue
            if ew > 0.8 * ow or eh > 0.8 * oh:
                continue
            entities.append(ent)
        return entities

def dist(p1, p2):
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])

def get_entity_segments(ent) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    dtype = ent.dxftype()
    segments = []
    if dtype == "LINE":
        s = ent.dxf.start
        e = ent.dxf.end
        segments.append(((s.x, s.y), (e.x, e.y)))
    elif dtype == "ARC":
        try:
            s = ent.start_point
            e = ent.end_point
            segments.append(((s.x, s.y), (e.x, e.y)))
        except AttributeError:
            pass
    elif dtype == "LWPOLYLINE":
        try:
            pts = ent.get_points()
            for i in range(len(pts) - 1):
                segments.append(((pts[i][0], pts[i][1]), (pts[i+1][0], pts[i+1][1])))
            if ent.closed:
                segments.append(((pts[-1][0], pts[-1][1]), (pts[0][0], pts[0][1])))
        except Exception:
            pass
    elif dtype == "POLYLINE":
        try:
            pts = [v.dxf.location for v in ent.vertices]
            for i in range(len(pts) - 1):
                segments.append(((pts[i].x, pts[i].y), (pts[i+1].x, pts[i+1].y)))
            if ent.closed:
                segments.append(((pts[-1].x, pts[-1].y), (pts[0].x, pts[0].y)))
        except Exception:
            pass
    elif dtype == "SPLINE":
        try:
            pts = ent.control_points
            if len(pts) >= 2:
                for i in range(len(pts) - 1):
                    segments.append(((pts[i].x, pts[i].y), (pts[i+1].x, pts[i+1].y)))
                if ent.closed:
                    segments.append(((pts[-1].x, pts[-1].y), (pts[0].x, pts[0].y)))
        except AttributeError:
            pass
    return segments

def point_to_segment_dist(p, s1, s2) -> float:
    px, py = p
    x1, y1 = s1
    x2, y2 = s2
    dx = x2 - x1
    dy = y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)

def get_component_vertices_and_segments(entities):
    vertices = []
    segments = []
    for ent in entities:
        dtype = ent.dxftype()
        if dtype in ("CIRCLE", "ELLIPSE"):
            try:
                center = ent.dxf.center
                r = ent.dxf.radius if dtype == "CIRCLE" else max(ent.dxf.major_axis.magnitude, ent.dxf.minor_axis.magnitude)
                cx, cy = center.x, center.y
                vertices.extend([
                    (cx, cy),
                    (cx + r, cy),
                    (cx - r, cy),
                    (cx, cy + r),
                    (cx, cy - r)
                ])
            except Exception:
                pass
        else:
            segs = get_entity_segments(ent)
            segments.extend(segs)
            for s, e in segs:
                vertices.append(s)
                vertices.append(e)
    return list(set(vertices)), segments

def are_components_connected(compA, compB, tol=1.0) -> bool:
    ax1, ay1, ax2, ay2 = compA['bbox']
    bx1, by1, bx2, by2 = compB['bbox']
    if ax2 + tol < bx1 or bx2 + tol < ax1 or ay2 + tol < by1 or by2 + tol < ay1:
        return False

    if 'vertices' not in compA or 'segments' not in compA:
        compA['vertices'], compA['segments'] = get_component_vertices_and_segments(compA['entities'])
    if 'vertices' not in compB or 'segments' not in compB:
        compB['vertices'], compB['segments'] = get_component_vertices_and_segments(compB['entities'])

    vA, segsA = compA['vertices'], compA['segments']
    vB, segsB = compB['vertices'], compB['segments']

    for pA in vA:
        for pB in vB:
            if math.hypot(pA[0] - pB[0], pA[1] - pB[1]) < tol:
                return True

    for pA in vA:
        for s1, s2 in segsB:
            if point_to_segment_dist(pA, s1, s2) < tol:
                return True
    for pB in vB:
        for s1, s2 in segsA:
            if point_to_segment_dist(pB, s1, s2) < tol:
                return True

    return False

def check_component_closed(entities, tol=1.0) -> bool:
    for ent in entities:
        dtype = ent.dxftype()
        if dtype in ("CIRCLE", "ELLIPSE"):
            return True
        if dtype in ("LWPOLYLINE", "POLYLINE"):
            if ent.closed:
                return True
            try:
                if dtype == "LWPOLYLINE":
                    pts = ent.get_points()
                    if len(pts) > 1:
                        dx = pts[0][0] - pts[-1][0]
                        dy = pts[0][1] - pts[-1][1]
                        if math.hypot(dx, dy) < tol:
                            return True
                else:
                    pts = [v.dxf.location for v in ent.vertices]
                    if len(pts) > 1:
                        dx = pts[0].x - pts[-1].x
                        dy = pts[0].y - pts[-1].y
                        if math.hypot(dx, dy) < tol:
                            return True
            except Exception:
                pass
        if dtype == "SPLINE":
            try:
                if ent.closed:
                    return True
                pts = ent.control_points
                if len(pts) > 1:
                    dx = pts[0].x - pts[-1].x
                    dy = pts[0].y - pts[-1].y
                    if math.hypot(dx, dy) < tol:
                        return True
            except AttributeError:
                pass

    segments = []
    for ent in entities:
        segments.extend(get_entity_segments(ent))

    if not segments:
        return False

    points = []
    for s, e in segments:
        points.append(s)
        points.append(e)

    unique_points = []
    point_to_idx = {}
    for p in points:
        found = False
        for idx, up in enumerate(unique_points):
            dx = p[0] - up[0]
            dy = p[1] - up[1]
            if math.hypot(dx, dy) < tol:
                point_to_idx[p] = idx
                found = True
                break
        if not found:
            idx = len(unique_points)
            unique_points.append(p)
            point_to_idx[p] = idx

    adj = {i: [] for i in range(len(unique_points))}
    for s, e in segments:
        idx_s = point_to_idx[s]
        idx_e = point_to_idx[e]
        if idx_s != idx_e:
            adj[idx_s].append(idx_e)
            adj[idx_e].append(idx_s)

    visited = set()
    
    def has_cycle(u, parent):
        visited.add(u)
        for v in adj[u]:
            if v not in visited:
                if has_cycle(v, u):
                    return True
            elif v != parent:
                return True
        return False

    for i in range(len(unique_points)):
        if i not in visited:
            if has_cycle(i, -1):
                return True

    return False

def get_dimensions_on_component(ctx, comp, tol=5.0) -> list[str]:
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
                    ex1, ey1, ex2, ey2 = x1 - 50.0, y1 - 50.0, x2 + 50.0, y2 + 50.0
                    overlap = not (dx2 < ex1 or dx1 > ex2) and not (dy2 < ey1 or dy1 > ey2)
                    if overlap:
                        in_comp = True
            except Exception:
                pass
        if in_comp:
            try:
                raw_text = dim.dxf.text.strip() if hasattr(dim.dxf, 'text') else ""
                clean_text = re.sub(r'\\{[^}]*}|<.*?>', '', raw_text)
                clean_text = re.sub(r'%%C|%%c', '∮', clean_text).strip()
                if not clean_text:
                    if hasattr(dim, 'get_measurement'):
                        meas = dim.get_measurement()
                        clean_text = str(int(meas)) if meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')
                associated_dims.append(clean_text)
            except Exception:
                pass
    return [d for d in associated_dims if d]

def test():
    doc = odafc.readfile(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.1-3.dwg")
    ctx = DrawingContext(doc, "WGWF36DH.3.1-3.dwg")
    entities = ctx.geom_entities
    
    cache = bbox.Cache()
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

    components.sort(key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]), reverse=True)
    merged_components = []
    for comp in components:
        cx1, cy1, cx2, cy2 = comp['bbox']
        placed = False
        for m_comp in merged_components:
            mx1, my1, mx2, my2 = m_comp['bbox']
            comp_in_m = (mx1 <= cx1 and cx2 <= mx2 and my1 <= cy1 and cy2 <= my2)
            if comp_in_m:
                m_comp['entities'].extend(comp['entities'])
                placed = True
                break
        if not placed:
            merged_components.append(comp)

    components = merged_components
    closed_components = [c for c in components if check_component_closed(c['entities'])]
    active_components = closed_components if closed_components else components

    print(f"Total active components (N): {len(active_components)}")
    if active_components:
        min_comp = min(active_components, key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]))
        w = min_comp['bbox'][2] - min_comp['bbox'][0]
        h = min_comp['bbox'][3] - min_comp['bbox'][1]
        area = w * h
        dims = get_dimensions_on_component(ctx, min_comp)
        print(f"Smallest shape: bbox={min_comp['bbox']}, area={area:.2f}")
        print(f"Associated dimensions: {dims}")

if __name__ == "__main__":
    test()
