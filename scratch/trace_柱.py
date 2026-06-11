import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")

from check_cad_info import extract_drawing_data
import cad_analyzer
import re

filepath = r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.14-5.dwg"
data = extract_drawing_data(filepath)
thickness = cad_analyzer.extract_thickness(data)

print("Part Name:", data.part_name)
print("Filename:", data.filename)
print("Explicit Thickness:", thickness)
print("Dimension Data:", data.dimension_data)
print("Geom Entities count:", len(data.geom_entities))

length, width, shapes_count, fallback_thickness = cad_analyzer.analyze_dimensions(data, thickness)
print("Length:", length, "Width:", width, "Shapes count:", shapes_count, "Fallback thickness:", fallback_thickness)

# Let's manually run the fallback_thickness logic to see what values were found
print("\n--- Manual Fallback Debug ---")
active_components = []
entities = data.geom_entities
# Recreate clustering to check min_shape_thickness_fallback
components = []
for ent in entities:
    ebbox = ent["bbox"]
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

# 2. 连通性物理合并
merged = True
while merged:
    merged = False
    i = 0
    while i < len(components):
        j = i + 1
        while j < len(components):
            if cad_analyzer._are_components_connected(components[i], components[j], tol=1.0):
                components[i]['entities'].extend(components[j]['entities'])
                ix1, iy1, ix2, iy2 = components[i]['bbox']
                jx1, jy1, jx2, jy2 = components[j]['bbox']
                components[i]['bbox'] = (min(ix1, jx1), min(iy1, jy1),
                                         max(ix2, jx2), max(jy2, jy2))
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
closed_components = [c for c in components if cad_analyzer._check_component_closed(c['entities'])]
active_components = closed_components if closed_components else components

print("Active components count:", len(active_components))
for idx, c in enumerate(active_components):
    w = c['bbox'][2] - c['bbox'][0]
    h = c['bbox'][3] - c['bbox'][1]
    print(f"Component {idx}: bbox={c['bbox']} Area={w*h}")

min_shape_thickness_fallback = 0.0
if active_components:
    min_comp = min(active_components, key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]))
    dims_min = cad_analyzer._get_dimensions_on_component(data, min_comp, tol=30.0)
    print("Min component dims found within tol 30:", dims_min)
    numeric_dims = []
    for d in dims_min:
        pure_num = re.match(r'^(\d+(?:\.\d+)?)$', d.strip())
        if pure_num:
            val = float(pure_num.group(1))
            print(f"Found numeric dim {val} on min component")
            if 0 < val <= 100:
                numeric_dims.append(val)
    if numeric_dims:
        min_shape_thickness_fallback = min(numeric_dims)
        print("Initial fallback from min component:", min_shape_thickness_fallback)

if min_shape_thickness_fallback == 0.0:
    all_pure_nums = []
    for meas, clean_text, _, _, _, _ in data.dimension_data:
        pure_num = re.match(r'^(\d+(?:\.\d+)?)$', clean_text.strip())
        if pure_num:
            val = float(pure_num.group(1))
            print(f"Found pure numeric dim {val} in whole drawing")
            if 0 < val <= 100:
                all_pure_nums.append(val)
    if all_pure_nums:
        min_shape_thickness_fallback = min(all_pure_nums)
        print("Fallback from whole drawing:", min_shape_thickness_fallback)

if min_shape_thickness_fallback > 0.0:
    is_int = min_shape_thickness_fallback.is_integer()
    val_int = int(min_shape_thickness_fallback) if is_int else 0
    print(f"Checking filter for {min_shape_thickness_fallback}: is_int={is_int}, val_int={val_int}")
    if (not is_int) or (val_int not in cad_analyzer.COMMON_PLATE_THICKNESSES):
        print("REJECTED by filter!")
    else:
        print("ACCEPTED!")
