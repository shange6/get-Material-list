# cad_analyzer.py
import re
import math
import material_info

ANGLE_RE = re.compile(r'(?:∠|[lL])\s*\d+')
CHANNEL_RE = re.compile(r'(?:\[|槽钢|[cC])\s*\d+')
H_RE = re.compile(r'[hH]\s*\d+')
I_RE = re.compile(r'[iI]\s*\d+')

PLATE_TYPES = ("钢板", "不锈钢板", "花纹板", "锰板")

from cad_config import (
    PROFILE_KEYWORDS,
    PLATE_KEYWORDS,
    ASSEMBLY_KEYWORDS,
    PURCHASED_KEYWORDS,
    PROFILE_TYPE_MAP,
    COMMON_PLATE_THICKNESSES,
    FALLBACK_TARGET_MATERIALS,
    FALLBACK_TARGET_PROFILE_TYPES,
    WEIGHT_TAGS,
    WEIGHT_SUBSTRINGS,
    IGNORABLE_WEIGHT_VALUES,
    SLEEVE_KEYWORDS,
    COPPER_KEYWORDS,
    SHAFT_KEYWORDS,
    SHAFT_EXCLUDE_KEYWORDS,
    MAX_THICKNESS_CANDIDATE,
    THICKNESS_PATTERN,
    PLATE_SUFFIX_PATTERN,
    SPEC_PATTERN_THREE_DIM,
    SPEC_PATTERN_ANGLE,
    SPEC_PATTERN_CHANNEL,
    SPEC_PATTERN_PIPE,
    SPEC_PATTERN_LENGTH,
    SPEC_IGNORED_KEYWORDS,
    DIAMETER_REPLACE_RE
)

def parse_num_from_str(s: str) -> int | float:
    """
    自适应解析数字：如果输入字符串在数学上表示整数，则转换为 int，否则为 float。
    """
    if not s:
        return 0
    try:
        val = float(s)
        if val.is_integer():
            return int(val)
        return val
    except ValueError:
        return 0


def clean_num_type(v: float) -> int | float:
    """
    清洗数字类型：若是整数（如 200.0），转换为 int；否则保留 float。
    """
    if isinstance(v, (int, float)) and float(v).is_integer():
        return int(v)
    return v


def fmt_num(v: float) -> str:
    """
    格式化浮点数为字符串，如果是整数则去除小数点，否则保留两位有效小数并去除末尾多余的零。
    """
    return str(int(v)) if float(v).is_integer() else f"{v:.2f}".rstrip('0').rstrip('.')


def check_if_purchased(data) -> bool:
    """
    检查零件是否为外购件。
    """
    for kw in PURCHASED_KEYWORDS:
        if any(kw in txt for txt in data.flattened_texts):
            return True
    return False


def classify_assembly_or_part(data) -> str:
    """
    判断是组合件还是零件。
    """
    for kw in ASSEMBLY_KEYWORDS:
        if any(kw in txt for txt in data.flattened_texts):
            return "组合件"
    for name_upper in data.insert_block_names:
        if any(k in name_upper for k in ("明细", "BOM", "PARTSLIST", "PARTS LIST")):
            return "组合件"
    return "零件"


def extract_weight(data) -> str:
    """
    提取零件的重量。
    """
    for block_name, tag, raw, clean in data.insert_attributes:
        t_lower = tag.strip().lower()
        if t_lower in WEIGHT_TAGS or any(w in t_lower for w in WEIGHT_SUBSTRINGS):
            val = clean.strip()
            if val and val not in IGNORABLE_WEIGHT_VALUES:
                return val
    return "-"


def extract_thickness(data) -> float:
    """
    从文本中匹配并提取设计的板厚 (δ 或 t)。
    """
    candidates = []

    for _, clean in data.raw_texts:
        m = THICKNESS_PATTERN.search(clean)
        if m:
            candidates.append(parse_num_from_str(m.group(1)))

    for block_name, tag, raw, clean in data.insert_attributes:
        m = THICKNESS_PATTERN.search(clean)
        if m:
            candidates.append(parse_num_from_str(m.group(1)))

    if not candidates:
        return 0.0

    freq = {}
    for val in candidates:
        if val <= MAX_THICKNESS_CANDIDATE:
            freq[val] = freq.get(val, 0) + 1

    if not freq:
        return 0.0

    sorted_freq = sorted(freq.items(), key=lambda x: (x[1], x[0]), reverse=True)
    return sorted_freq[0][0]


def get_profile_type(data) -> str:
    """
    细化型材的具体截面形状子类型。
    """
    if "不等边角钢" in data.part_name or "不等边角钢" in data.filename_lower:
        return "不等边角钢"
    return classify_part_type(data, 0.0)


def classify_part_type(data, thickness_val: float) -> str:
    """
    智能判定零件大类是钢板/细化板材还是具体的型材名称。
    """
    item = {
        "spec": data.part_name,
        "material": data.material_and_spec,
        "remark": ""
    }
    matched_material = material_info.get_material(item, material_info.MATERIAL_RULES_CONFIG)
    if matched_material:
        if matched_material == "钢管":
            return "圆管"
        return matched_material

    for txt in data.flattened_texts:
        if '∠' in txt or ANGLE_RE.search(txt):
            return "角钢"

    for txt in data.flattened_texts:
        if '[' in txt or CHANNEL_RE.search(txt):
            return "槽钢"

    for txt in data.flattened_texts:
        if H_RE.search(txt):
            return "H钢"

    for txt in data.flattened_texts:
        if I_RE.search(txt):
            return "工字钢"

    for txt in data.flattened_texts:
        has_dia = 'φ' in txt
        if has_dia and '×' in txt:
            return "圆管"

    for txt in data.flattened_texts:
        has_dia = 'φ' in txt
        if has_dia and '×' not in txt:
            return "圆钢"

    return ""


def _point_to_segment_dist(p: tuple[float, float], s1: tuple[float, float], s2: tuple[float, float]) -> float:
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


def _check_component_closed(entities: list, tol=1.0) -> bool:
    for ent in entities:
        if ent["closed"]:
            return True

    segments = []
    for ent in entities:
        segments.extend(ent["segments"])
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
            if math.hypot(p[0] - up[0], p[1] - up[1]) < tol:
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


def _get_component_vertices_and_segments(entities: list):
    vertices = []
    segments = []
    for ent in entities:
        vertices.extend(ent["vertices"])
        segments.extend(ent["segments"])
    return list(set(vertices)), segments


def _are_components_connected(comp_a: dict, comp_b: dict, tol=1.0) -> bool:
    ax1, ay1, ax2, ay2 = comp_a['bbox']
    bx1, by1, bx2, by2 = comp_b['bbox']
    if ax2 + tol < bx1 or bx2 + tol < ax1 or ay2 + tol < by1 or by2 + tol < ay1:
        return False
    vA, segsA = _get_component_vertices_and_segments(comp_a['entities'])
    vB, segsB = _get_component_vertices_and_segments(comp_b['entities'])
    for pA in vA:
        for pB in vB:
            if math.hypot(pA[0] - pB[0], pA[1] - pB[1]) < tol:
                return True
    for pA in vA:
        for s1, s2 in segsB:
            if _point_to_segment_dist(pA, s1, s2) < tol:
                return True
    for pB in vB:
        for s1, s2 in segsA:
            if _point_to_segment_dist(pB, s1, s2) < tol:
                return True
    return False


def get_dimensions_on_component(data, comp, tol=30.0) -> list[str]:
    x1, y1, x2, y2 = comp['bbox']
    cx1, cy1, cx2, cy2 = x1 - tol, y1 - tol, x2 + tol, y2 + tol
    associated_dims = []
    for meas, clean_text, dimtype, dp2, dp3, angle in data.dimension_data:
        in_comp = (cx1 <= dp2[0] <= cx2 and cy1 <= dp2[1] <= cy2) or \
                  (cx1 <= dp3[0] <= cx2 and cy1 <= dp3[1] <= cy2)
        if in_comp:
            associated_dims.append(clean_text)
    return associated_dims


def get_numeric_dimensions_on_component(data, comp, tol=15.0, max_val=None) -> list[float]:
    """
    获取指定几何组件周围的所有纯数字标注值（过滤非纯数字如直径、度数等）。
    """
    dims = get_dimensions_on_component(data, comp, tol=tol)
    numeric_vals = []
    for d in dims:
        m = re.match(r'^(\d+(?:\.\d+)?)$', d.strip())
        if m:
            val = parse_num_from_str(m.group(1))
            if val > 0.0:
                if max_val is None or val <= max_val:
                    numeric_vals.append(val)
    return numeric_vals


# ==============================================================================
# 新增函数：基于端点匹配的 min_comp 标注提取逻辑（角钢几何兜底）
# ==============================================================================

def _get_component_endpoints(comp: dict, tol=1.0) -> list[tuple[float, float]]:
    """
    提取组件中所有几何图元的端点集合，使用容差去重。

    提取范围包括：
    - 所有线段的起点和终点
    - 多段线的所有顶点
    - 圆弧的起点和终点（已包含在 segments 中）
    - 圆的中心点和四个象限方向点

    Args:
        comp: 组件字典，包含 entities 列表
        tol: 去重容差，距离小于此值的点视为同一点

    Returns:
        去重后的端点坐标列表
    """
    raw_points = []
    for ent in comp['entities']:
        for vert in ent.get('vertices', []):
            raw_points.append(vert)
        for seg_start, seg_end in ent.get('segments', []):
            raw_points.append(seg_start)
            raw_points.append(seg_end)
        if ent.get('dxftype') == 'CIRCLE':
            cx, cy = ent.get('center', (0, 0))
            r = ent.get('radius', 0)
            raw_points.append((cx, cy))
            raw_points.append((cx + r, cy))
            raw_points.append((cx - r, cy))
            raw_points.append((cx, cy + r))
            raw_points.append((cx, cy - r))
        if ent.get('dxftype') == 'ELLIPSE':
            cx, cy = ent.get('center', (0, 0))
            r = ent.get('radius', 0)
            raw_points.append((cx, cy))
            raw_points.append((cx + r, cy))
            raw_points.append((cx - r, cy))
            raw_points.append((cx, cy + r))
            raw_points.append((cx, cy - r))

    unique_points = []
    for p in raw_points:
        found = False
        for up in unique_points:
            if math.hypot(p[0] - up[0], p[1] - up[1]) < tol:
                found = True
                break
        if not found:
            unique_points.append(p)

    return unique_points


def get_numeric_dimensions_by_endpoints(data, comp, tol=30.0, max_val=None) -> list[float]:
    """
    通过端点匹配方式获取指定组件的所有纯数字标注值。

    核心逻辑：
    1. 提取组件中所有几何图元的端点集合
    2. 遍历所有尺寸标注的定义点(dp2, dp3)
    3. 如果任一标注定义点与组件端点匹配（容差范围内），则该标注属于该组件
    4. 提取匹配标注的纯数字值

    相比 bounding-box 方式，此方法更精确，避免将组件附近的无关标注纳入。

    Args:
        data: DrawingRawData 对象
        comp: 组件字典
        tol: 端点匹配容差（mm），默认 30.0
        max_val: 最大值过滤，超过此值的标注将被忽略

    Returns:
        匹配的纯数字标注值列表
    """
    endpoints = _get_component_endpoints(comp, tol=1.0)
    if not endpoints:
        return []

    numeric_vals = []
    for meas, clean_text, dimtype, dp2, dp3, angle in data.dimension_data:
        dp2_match = any(math.hypot(dp2[0] - ep[0], dp2[1] - ep[1]) < tol for ep in endpoints)
        dp3_match = any(math.hypot(dp3[0] - ep[0], dp3[1] - ep[1]) < tol for ep in endpoints)

        if not (dp2_match or dp3_match):
            continue

        clean_text_strip = clean_text.strip()
        if any(sym in clean_text_strip for sym in ('∮', '直径', 'diameter', 'φ')):
            continue

        m = re.match(r'^(\d+(?:\.\d+)?)$', clean_text_strip)
        if m:
            val = parse_num_from_str(m.group(1))
            if val > 0.0:
                if max_val is None or val <= max_val:
                    numeric_vals.append(val)

    return numeric_vals


def _has_numeric_or_diameter_dimensions(data, comp, tol=15.0) -> bool:
    if not data or not hasattr(data, "dimension_data") or not data.dimension_data:
        return False
    dims = get_dimensions_on_component(data, comp, tol=tol)
    for d in dims:
        d_clean = d.strip()
        if re.match(r'^(\d+(?:\.\d+)?)$', d_clean) or re.match(r'^\s*(\d+(?:\.\d+)?)\s*(?:%%[pP]|±|[+-]\s*\d)', d_clean):
            return True
        if any(sym in d_clean for sym in ('φ', '∮', '直径', 'diameter')):
            return True
    return False


def get_shape_count_and_min_area_shape(entities: list, data=None) -> tuple[int, dict | None, list]:
    if not entities:
        return 0, None, []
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
    if not components:
        return 0, None, []
    merged = True
    while merged:
        merged = False
        i = 0
        while i < len(components):
            j = i + 1
            while j < len(components):
                if _are_components_connected(components[i], components[j], tol=1.0):
                    components[i]['entities'].extend(components[j]['entities'])
                    ix1, iy1, ix2, iy2 = components[i]['bbox']
                    jx1, jy1, jx2, jy2 = components[j]['bbox']
                    components[i]['bbox'] = (min(ix1, jx1), min(iy1, jy1),
                                             max(ix2, jx2), max(iy2, jy2))
                    components.pop(j)
                    merged = True
                else:
                    j += 1
            i += 1
    # 按照包围盒面积从大到小排序，确保大的组件先被处理，从而让处于其内部的小孔洞能正确被大组件合并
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

    closed_components = [c for c in merged_components if _check_component_closed(c['entities'])]
    if not closed_components:
        return 0, None, []

    valid_components = []
    for c in closed_components:
        x1, y1, x2, y2 = c['bbox']
        area = (x2 - x1) * (y2 - y1)
        if area >= 1.0:
            valid_components.append(c)

    final_components = []
    if data is not None:
        for c in valid_components:
            if _has_numeric_or_diameter_dimensions(data, c, tol=15.0):
                final_components.append(c)
    else:
        final_components = valid_components

    min_comp = None
    if final_components:
        min_comp = min(final_components, key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]))

    return len(final_components), min_comp, final_components


def extract_dimensions_normal(data, max_comp: dict | None, is_profile: bool) -> tuple[float, float]:
    horiz_vals = []
    vert_vals = []

    for meas, clean_text, _, dp2, dp3, angle in data.dimension_data:
        clean_text_strip = clean_text.strip()
        if any(sym in clean_text_strip for sym in ('φ', '∮', '直径', 'diameter')):
            continue
        pure_num_match = re.match(r'^(\d+(?:\.\d+)?)$', clean_text_strip)
        if pure_num_match:
            val = parse_num_from_str(pure_num_match.group(1))
            if val > 0:
                dx = abs(dp2[0] - dp3[0])
                dy = abs(dp2[1] - dp3[1])
                if dx >= dy:
                    horiz_vals.append((meas, val))
                else:
                    vert_vals.append((meas, val))

    if not horiz_vals and not vert_vals:
        for meas, clean_text, _, dp2, dp3, angle in data.dimension_data:
            clean_text_strip = clean_text.strip()
            if any(sym in clean_text_strip for sym in ('φ', '∮', '直径', 'diameter')):
                continue
            tol_match = re.match(r'^\s*(\d+(?:\.\d+)?)\s*(?:%%[pP]|±|[+-]\s*\d)', clean_text_strip)
            if tol_match:
                val = parse_num_from_str(tol_match.group(1))
                if val > 0:
                    dx = abs(dp2[0] - dp3[0])
                    dy = abs(dp2[1] - dp3[1])
                    if dx >= dy:
                        horiz_vals.append((meas, val))
                    else:
                        vert_vals.append((meas, val))

    has_override = False
    override_w = override_h = 0.0
    if horiz_vals:
        max_h_meas, max_h_val = max(horiz_vals, key=lambda x: x[0])
        override_w = max_h_val
        has_override = True
    if vert_vals:
        max_v_meas, max_v_val = max(vert_vals, key=lambda x: x[0])
        override_h = max_v_val
        has_override = True

    best_w = best_h = 0.0
    if has_override:
        if not is_profile:
            if override_w == 0.0 and max_comp is not None:
                override_w = max_comp['bbox'][2] - max_comp['bbox'][0]
            if override_h == 0.0 and max_comp is not None:
                override_h = max_comp['bbox'][3] - max_comp['bbox'][1]
        best_w, best_h = override_w, override_h
    else:
        if not is_profile:
            dia = calculate_diameter(data)
            if dia > 0.0:
                best_w = best_h = dia

        if best_w == 0.0 and best_h == 0.0:
            if max_comp is not None:
                best_w = max_comp['bbox'][2] - max_comp['bbox'][0]
                best_h = max_comp['bbox'][3] - max_comp['bbox'][1]

    res_max = max(best_w, best_h)
    res_min = min(best_w, best_h)
    return clean_num_type(res_max), clean_num_type(res_min)


def analyze_dimensions(data, thickness_val: float) -> tuple[float, float, int, float]:
    entities = data.geom_entities

    part_type = classify_part_type(data, thickness_val)
    is_profile = part_type not in PLATE_TYPES and part_type not in ("外购件", "组合件")

    if not entities:
        length, width = extract_dimensions_normal(data, max_comp=None, is_profile=is_profile)
        return length, width, 0, 0.0

    shapes_count, min_comp, active_components = get_shape_count_and_min_area_shape(entities, data=data)
    if shapes_count == 0:
        length, width = extract_dimensions_normal(data, max_comp=None, is_profile=is_profile)
        return length, width, 0, 0.0

    min_shape_thickness_fallback = 0.0
    if min_comp:
        numeric_dims = get_numeric_dimensions_on_component(data, min_comp, tol=30.0, max_val=MAX_THICKNESS_CANDIDATE)
        if numeric_dims:
            min_shape_thickness_fallback = min(numeric_dims)

    if min_shape_thickness_fallback == 0.0:
        all_pure_nums = []
        for meas, clean_text, _, _, _, _ in data.dimension_data:
            pure_num = re.match(r'^(\d+(?:\.\d+)?)$', clean_text.strip())
            if pure_num:
                val = parse_num_from_str(pure_num.group(1))
                if 0 < val <= MAX_THICKNESS_CANDIDATE:
                    all_pure_nums.append(val)
        if all_pure_nums:
            min_shape_thickness_fallback = min(all_pure_nums)

    if min_shape_thickness_fallback > 0.0:
        is_int = float(min_shape_thickness_fallback).is_integer()
        val_int = int(min_shape_thickness_fallback) if is_int else 0
        if (not is_int) or (val_int not in COMMON_PLATE_THICKNESSES):
            min_shape_thickness_fallback = 0.0

    max_comp = None
    max_area = 0.0
    for comp in active_components:
        x1, y1, x2, y2 = comp['bbox']
        w = x2 - x1
        h = y2 - y1
        if w * h > max_area:
            max_area = w * h
            max_comp = comp

    best_l, best_w = extract_dimensions_normal(data, max_comp, is_profile)

    return clean_num_type(best_l), clean_num_type(best_w), shapes_count, clean_num_type(min_shape_thickness_fallback)


# ==============================================================================
# 公共辅助/业务抽取函数
# ==============================================================================

def calculate_diameter(data) -> float:
    """
    计算直径：获取图中所有的标注，找到带有φ符号的所有标注，取最大的那个值，为直径。
    """
    dia_vals = []
    for meas, clean_text, dimtype, _, _, _ in data.dimension_data:
        if 'φ' in clean_text or '∮' in clean_text or (dimtype & 7) == 3:
            m = re.search(r'[φ∮]\s*(\d+(?:\.\d+)?)', clean_text)
            if m:
                val = float(m.group(1))
            else:
                nums = [float(x) for x in re.findall(r'(\d+(?:\.\d+)?)', clean_text)]
                if nums:
                    val = max(nums)
                else:
                    val = meas
            dia_vals.append(val)
    if dia_vals:
        return max(dia_vals)
    return 0.0


def extract_thickness_from_spec(spec_str: str) -> float:
    """
    从规格/型号文本中提取型材厚度值（例如从 '50×50×5'、'∮50×5' 提取最小数值 5.0 作为厚度）。
    """
    if not spec_str or spec_str == "-":
        return 0.0
    cross_section = spec_str.split('，L=')[0].split(',L=')[0].split('，l=')[0].split(',l=')[0].strip()
    if '×' in cross_section:
        parts = cross_section.split('×')
        nums = []
        for p in parts:
            m = re.search(r'(\d+(?:\.\d+)?)', p)
            if m:
                nums.append(float(m.group(1)))
        if nums:
            return min(nums)
    return 0.0


# ==============================================================================
# 高效几何计算缓存机制
# ==============================================================================

def _analyze_dimensions_cached(data, initial_thickness: float) -> tuple[float, float, int, float]:
    cache_key = f"_cached_dims_{initial_thickness}"
    if not hasattr(data, cache_key):
        val = analyze_dimensions(data, initial_thickness)
        setattr(data, cache_key, val)
    return getattr(data, cache_key)


# ==============================================================================
# 3. 统一属性获取 Getter 接口
# ==============================================================================

def get_part_name(data) -> str:
    return data.part_name


def get_material_type(data, initial_thickness: float) -> str:
    if check_if_purchased(data):
        return "外购件"
    if classify_assembly_or_part(data) == "组合件":
        return "组合件"
    return classify_part_type(data, initial_thickness)


def get_length(data, initial_thickness: float) -> float:
    length, _, _, _ = _analyze_dimensions_cached(data, initial_thickness)
    return clean_num_type(length)


def get_width(data, initial_thickness: float) -> float:
    _, width, _, _ = _analyze_dimensions_cached(data, initial_thickness)
    return clean_num_type(width)


def get_shape_count(data) -> int:
    _, _, shapes_count, _ = _analyze_dimensions_cached(data, 0.0)
    return shapes_count


def get_diameter(data) -> float:
    return clean_num_type(calculate_diameter(data))


def get_specification(data, material_type: str, length: float, initial_thickness: float) -> str:
    """
    获取规格/型号字符串描述。
    委托给 model_info.get_cad_model() 实现，延迟导入以避免循环依赖。
    """
    import model_info
    return model_info.get_cad_model(data, material_type, length, initial_thickness)


def calculate_pipe_thickness_fallback_and_max_dia(data) -> tuple[float, float]:
    """
    计算管类零件 fallback 厚度及最大直径。
    """
    _, _, final_components = get_shape_count_and_min_area_shape(data.geom_entities, data=data)
    for c in final_components:
        dims = get_dimensions_on_component(data, c, tol=30.0)
        diameters = set()
        for d in dims:
            d_lower = d.lower()
            if 'φ' in d_lower or '∮' in d_lower or '直径' in d_lower or 'diameter' in d_lower:
                m = re.search(r'(?:φ|∮|直径|diameter)\s*(\d+(?:\.\d+)?)', d_lower)
                if m:
                    val = float(m.group(1))
                    if val > 0.0:
                        diameters.add(val)
                else:
                    m2 = re.search(r'(\d+(?:\.\d+)?)', d_lower)
                    if m2:
                        val = float(m2.group(1))
                        if val > 0.0:
                            diameters.add(val)
        if len(diameters) >= 2:
            d_list = sorted(list(diameters), reverse=True)
            return abs(d_list[0] - d_list[1]) / 2.0, d_list[0]
    return 0.0, 0.0


def calculate_pipe_thickness_fallback(data) -> float:
    """
    几何 Fallback 算法：针对管类/套类等型材零件在无壁厚规格时，计算其厚度。
    """
    thickness, _ = calculate_pipe_thickness_fallback_and_max_dia(data)
    return thickness


def get_thickness(data, material_type: str, spec_str: str) -> float:
    """
    获取零件的最终厚度。
    按照以下优先级：
    1、先提取规格（spec_str）
    2、提取图纸文本中的显式厚度标志（如 δ5）
    3、当有壁厚几何特征时，提取几何特征
    """
    if material_type == "圆钢" or material_type in ("外购件", "组合件"):
        return 0

    extracted_thickness = extract_thickness_from_spec(spec_str)
    if extracted_thickness > 0.0:
        return clean_num_type(extracted_thickness)

    thickness = extract_thickness(data)
    if thickness > 0.0:
        return clean_num_type(thickness)

    part_name_lower = data.part_name.lower()
    filename_lower = data.filename_lower
    is_pipe_or_sleeve = (
        material_type in ("铜管", "钢管", "圆管") or
        (material_type == "型材" and any(kw in part_name_lower or kw in filename_lower for kw in ("套", "管", "铜", "steel", "copper", "pipe", "sleeve")))
    )

    if is_pipe_or_sleeve:
        geom_thickness = calculate_pipe_thickness_fallback(data)
        if geom_thickness > 0.0:
            return clean_num_type(geom_thickness)

    _, _, _, fallback_thickness = _analyze_dimensions_cached(data, 0.0)
    if fallback_thickness > 0.0:
        return clean_num_type(fallback_thickness)

    return 0


def get_weight(data) -> str:
    """
    获取零件的单重。
    """
    return extract_weight(data)


def get_section_dimensions(data) -> tuple[float, float]:
    """
    根据面积最小的封闭图形获取截面尺寸，返回 (边长, 边宽)。
    长的为边长，短的为边宽。
    """
    entities = data.geom_entities
    if not entities:
        return 0.0, 0.0
    shapes_count, min_comp, active_components = get_shape_count_and_min_area_shape(entities, data=data)
    if not min_comp:
        return 0.0, 0.0
        
    w_bbox = min_comp['bbox'][2] - min_comp['bbox'][0]
    h_bbox = min_comp['bbox'][3] - min_comp['bbox'][1]
    
    best_w = w_bbox
    best_h = h_bbox
    
    # 尝试通过端点匹配获取相关的尺寸标注值（以防缩放图纸非1:1比例）
    dims = get_numeric_dimensions_by_endpoints(data, min_comp, tol=30.0)
    if dims:
        candidates_w = [d for d in dims if abs(d - w_bbox) < 10.0]
        candidates_h = [d for d in dims if abs(d - h_bbox) < 10.0]
        if candidates_w:
            best_w = candidates_w[0]
        if candidates_h:
            best_h = candidates_h[0]
            
    return clean_num_type(max(best_w, best_h)), clean_num_type(min(best_w, best_h))