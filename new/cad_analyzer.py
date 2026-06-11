# cad_analyzer.py
import re
import math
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

def check_if_purchased(data) -> bool:
    """
    检查零件是否为外购件。
    """
    # [中文功能描述]
    # 遍历 PURCHASED_KEYWORDS，如果任意关键字出现在 data.flattened_texts 中，返回 True，否则返回 False。
    for kw in PURCHASED_KEYWORDS:
        if any(kw in txt for txt in data.flattened_texts):
            return True
    return False


def classify_assembly_or_part(data) -> str:
    """
    判断是结合件还是零件。
    """
    # [中文功能描述]
    # 1. 遍历 ASSEMBLY_KEYWORDS，如果出现在 data.flattened_texts 中，返回 "结合件"。
    # 2. 遍历 data.insert_block_names，如果含有 "明细"、"BOM"、"PARTSLIST" 等，返回 "结合件"。
    # 3. 否则返回 "零件"。
    for kw in ASSEMBLY_KEYWORDS:
        if any(kw in txt for txt in data.flattened_texts):
            return "结合件"
    for name_upper in data.insert_block_names:
        if any(k in name_upper for k in ("明细", "BOM", "PARTSLIST", "PARTS LIST")):
            return "结合件"
    return "零件"


def extract_weight(data) -> str:
    """
    提取零件的重量。
    """
    # [中文功能描述]
    # 1. 搜寻元数据属性，匹配表示重量的标签名（如 "重量", "单重", "质量", "kg"）。
    # 2. 剔除 "-", "/", "none" 等无意义字符，返回合法的重量字符串，无结果返回 "-"。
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
    # [中文功能描述]
    # 1. 正则匹配 "δ=...", "t=..." 等数值。
    # 2. 遍历图纸所有文本和属性，提取合理的厚度候选值（<= 100）。
    # 3. 统计频次，返回出现次数最多的最高频值，若无返回 0.0。
    candidates = []

    for _, clean in data.raw_texts:
        m = THICKNESS_PATTERN.search(clean)
        if m:
            try:
                candidates.append(float(m.group(1)))
            except ValueError:
                pass

    for block_name, tag, raw, clean in data.insert_attributes:
        m = THICKNESS_PATTERN.search(clean)
        if m:
            try:
                candidates.append(float(m.group(1)))
            except ValueError:
                pass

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
    # [中文功能描述]
    # 1. 根据特殊零件名判断：含"套"且含"铜"返回"铜管"，不含"铜"返回"钢管"。含"轴"或"销"返回"圆钢"。
    # 2. 遍历 PROFILE_TYPE_MAP 进行关键字识别。
    # 3. 若无匹配，通过特殊符号判定（∠: 角钢, [: 槽钢, ∮: 圆管/圆钢）。
    part_name_lower = data.part_name.lower()
    filename_lower = data.filename_lower

    # 优先匹配具体映射
    for ptype, keywords in PROFILE_TYPE_MAP:
        if any(kw in part_name_lower or kw in filename_lower for kw in keywords):
            return ptype

    # 针对套类、轴类特型件做剥离识别
    if any(k in part_name_lower or k in filename_lower for k in SLEEVE_KEYWORDS):
        if any(k in part_name_lower or k in filename_lower for k in COPPER_KEYWORDS):
            return "铜管"
        return "钢管"
    if any(k in part_name_lower or k in filename_lower for k in SHAFT_KEYWORDS):
        if not any(k in part_name_lower or k in filename_lower for k in SHAFT_EXCLUDE_KEYWORDS):
            return "圆钢"

    # 扫描图纸扁平化文本中的关键字
    for txt in data.flattened_texts:
        for ptype, keywords in PROFILE_TYPE_MAP:
            if any(kw in txt for kw in keywords):
                return ptype

    # 符号兜底判定
    for txt in data.flattened_texts:
        if '∠' in txt:
            return "角钢"
        if '[' in txt:
            return "槽钢"
        if any(s in txt for s in ('∮', 'ф', 'Ф', '%%c', 'ø', 'Ø', 'φ', 'Φ', '∅')):
            return "圆管" if any(x in txt for x in ('x', '*', '×')) else "圆钢"

    return ""


def classify_part_type(data, thickness_val: float) -> str:
    """
    智能判定零件大类是板材还是具体的型材名称。
    """
    # [中文功能描述]
    # 1. 轴类、套类直接判定为型材，并返回具体的 profile_type。
    # 2. 词尾主语判定，若以板/垫/座等结尾，归为板材。
    # 3. 利用 PROFILE_KEYWORDS 和 PLATE_KEYWORDS 词库匹配。
    # 4. 根据长宽比和厚度兜底返回结果。
    part_name = data.part_name
    part_name_lower = part_name.lower()
    filename_lower = data.filename_lower

    # 特殊判定：轴类、套类
    if any(k in part_name_lower or k in filename_lower for k in SLEEVE_KEYWORDS):
        ptype = get_profile_type(data)
        return ptype if ptype else "钢管"
    if any(k in part_name_lower or k in filename_lower for k in SHAFT_KEYWORDS):
        if not any(k in part_name_lower or k in filename_lower for k in SHAFT_EXCLUDE_KEYWORDS):
            ptype = get_profile_type(data)
            return ptype if ptype else "圆钢"

    # 0. 特殊判定：含"套"且有直径信息 -> 型材
    if any(k in part_name for k in SLEEVE_KEYWORDS) and data.has_diameter_info:
        ptype = get_profile_type(data)
        return ptype if ptype else "型材"

    # 1. 词尾主语判定
    if PLATE_SUFFIX_PATTERN.search(part_name_lower) or \
       PLATE_SUFFIX_PATTERN.search(filename_lower):
        return "板材"

    # 2. 强关键字匹配
    for kw in PROFILE_KEYWORDS:
        if kw in part_name_lower or kw in filename_lower:
            if kw == "轴" and any(k in part_name_lower or k in filename_lower for k in SHAFT_EXCLUDE_KEYWORDS):
                continue
            ptype = get_profile_type(data)
            return ptype if ptype else "型材"
    for kw in PLATE_KEYWORDS:
        if kw in part_name_lower or kw in filename_lower:
            return "板材"

    # 3. 规格文本标注匹配
    for txt in data.flattened_texts:
        if not txt:
            continue
        if SPEC_PATTERN_THREE_DIM.search(txt) or SPEC_PATTERN_ANGLE.search(txt) or SPEC_PATTERN_CHANNEL.search(txt) or SPEC_PATTERN_LENGTH.search(txt):
            ptype = get_profile_type(data)
            return ptype if ptype else "型材"
        if SPEC_PATTERN_PIPE.search(txt) and ("x" in txt or "*" in txt or "×" in txt):
            ptype = get_profile_type(data)
            return ptype if ptype else "型材"

    # 4. 兜底
    if thickness_val > 0.0:
        return "板材"
    return "板材"


def _point_to_segment_dist(p: tuple[float, float], s1: tuple[float, float], s2: tuple[float, float]) -> float:
    """
    数学函数：计算点到线段的距离。
    """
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
    """
    核心几何算法：闭合环路分析 (不依赖 ezdxf)。
    """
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
        # 由于 clean_text 中已移除了所有特殊符号，因此直接正则匹配纯数字即可
        m = re.match(r'^(\d+(?:\.\d+)?)$', d.strip())
        if m:
            try:
                val = float(m.group(1))
                if val > 0.0:
                    if max_val is None or val <= max_val:
                        numeric_vals.append(val)
            except ValueError:
                pass
    return numeric_vals


def _has_numeric_dimensions(data, comp, tol=15.0) -> bool:
    if not data or not hasattr(data, "dimension_data") or not data.dimension_data:
        return False
    return len(get_numeric_dimensions_on_component(data, comp, tol=tol)) > 0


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

    # 4. 闭合过滤
    closed_components = [c for c in components if _check_component_closed(c['entities'])]
    active_components = closed_components if closed_components else components

    # 5. 寻找最小面积的有效图形（面积 >= 1.0）
    valid_components = [
        c for c in active_components
        if (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]) >= 1.0
    ]
    
    if data is not None:
        components_with_dims = [
            c for c in valid_components
            if _has_numeric_dimensions(data, c, tol=15.0)
        ]
        if components_with_dims:
            valid_components = components_with_dims

    min_comp = None
    if valid_components:
        min_comp = min(valid_components, key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]))

    return len(active_components), min_comp, active_components


def analyze_dimensions(data, thickness_val: float) -> tuple[float, float, int, float]:
    """
    空间几何聚类与零件主尺寸 (长、宽、图形数、计算厚度) 解析核心算法。
    """
    entities = data.geom_entities
    if not entities:
        return 0.0, 0.0, 0, 0.0

    shapes_count, min_comp, active_components = get_shape_count_and_min_area_shape(entities, data=data)
    if shapes_count == 0:
        return 0.0, 0.0, 0, 0.0

    # 5. Fallback 计算厚度提取与常用厚度拦截校验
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
                try:
                    val = float(pure_num.group(1))
                    if 0 < val <= MAX_THICKNESS_CANDIDATE:
                        all_pure_nums.append(val)
                except ValueError:
                    pass
        if all_pure_nums:
            min_shape_thickness_fallback = min(all_pure_nums)

    # 【最新厚度规则校验拦截点】
    # 若计算厚度不是整数、或者不在常用厚度集（COMMON_PLATE_THICKNESSES）内，则直接废弃设为 0.0 (空)
    if min_shape_thickness_fallback > 0.0:
        is_int = min_shape_thickness_fallback.is_integer()
        val_int = int(min_shape_thickness_fallback) if is_int else 0
        if (not is_int) or (val_int not in COMMON_PLATE_THICKNESSES):
            min_shape_thickness_fallback = 0.0

    # 6. 长宽尺寸提取与标注最大覆盖值覆盖
    max_comp = None
    max_area = 0.0
    for comp in active_components:
        x1, y1, x2, y2 = comp['bbox']
        w = x2 - x1
        h = y2 - y1
        if w * h > max_area:
            max_area = w * h
            max_comp = comp

    horiz_vals = []
    vert_vals = []
    for meas, clean_text, _, dp2, dp3, angle in data.dimension_data:
        pure_num_match = re.match(r'^(\d+(?:\.\d+)?)$', clean_text)
        if not pure_num_match:
            continue
        val = float(pure_num_match.group(1))
        if val <= 0:
            continue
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
        if override_w == 0.0 and max_comp is not None:
            override_w = max_comp['bbox'][2] - max_comp['bbox'][0]
        if override_h == 0.0 and max_comp is not None:
            override_h = max_comp['bbox'][3] - max_comp['bbox'][1]
        best_w, best_h = override_w, override_h
    else:
        if max_comp is not None:
            best_w = max_comp['bbox'][2] - max_comp['bbox'][0]
            best_h = max_comp['bbox'][3] - max_comp['bbox'][1]

    return max(best_w, best_h), min(best_w, best_h), shapes_count, min_shape_thickness_fallback


def get_profile_specification(data, length: float, thickness: float) -> str:
    """
    组装型材规格说明字符串。
    """
    def fmt_num(v: float) -> str:
        """
        格式化浮点数为字符串，如果是整数则去除小数点，否则保留两位有效小数并去除末尾多余的零。
        """
        return str(int(v)) if v.is_integer() else f"{v:.2f}".rstrip('0').rstrip('.')

    def parse_dimensions(text: str) -> list[float]:
        """
        从规格/标注文本中提取以 x/×/* 连接的分段尺寸数值列表（如 100x50x5 提取为 [100.0, 50.0, 5.0]）。
        """
        n = text.lower().replace('×', 'x').replace('*', 'x')
        m3 = re.search(r'(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)', n)
        if m3:
            return [float(m3.group(1)), float(m3.group(2)), float(m3.group(3))]
        m2 = re.search(r'(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)', n)
        if m2:
            return [float(m2.group(1)), float(m2.group(2))]
        return []

    def parse_diameter(text: str) -> float:
        """
        从文本中匹配并提取圆弧/圆形直径数值（支持 %%c, ∮, ф, ø, 直径等前缀符号）。
        """
        n = DIAMETER_REPLACE_RE.sub('∮', text.lower())
        m = re.search(r'∮\s*(\d+(?:\.\d+)?)', n)
        if m:
            return float(m.group(1))
        m = re.search(r'直径\s*(\d+(?:\.\d+)?)', n)
        if m:
            return float(m.group(1))
        return 0.0

    def parse_model_no(text: str) -> str:
        """
        从文本中提取以 # 结尾的型钢型号编号（例如 36#）。
        """
        m = re.search(r'(\d+)\s*#', text)
        return f"{m.group(1)}#" if m else ""

    texts = []
    for t in data.rich_texts_for_spec:
        if any(ignored in t for ignored in SPEC_IGNORED_KEYWORDS):
            continue
        texts.append(t)

    profile_type = get_profile_type(data)
    L = fmt_num(length)
    res = ""

    if profile_type == "不等边角钢":
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 3 and dims[0] != dims[1]:
                sorted_dims = sorted(dims, reverse=True)
                res = f"{fmt_num(sorted_dims[0])}x{fmt_num(sorted_dims[1])}x{fmt_num(sorted_dims[2])}，L={L}"
                break

    elif profile_type in ("圆管", "铜管", "钢管"):
        for txt in texts:
            n = DIAMETER_REPLACE_RE.sub('∮', txt.lower().replace('×', 'x').replace('*', 'x'))
            m1 = re.search(r'∮\s*([0-9]+(?:\.[0-9]+)?)\s*x\s*([0-9]+(?:\.[0-9]+)?)', n)
            m2 = re.search(r'([0-9]+(?:\.[0-9]+)?)\s*x\s*∮\s*([0-9]+(?:\.[0-9]+)?)', n)
            if m1:
                res = f"∮{fmt_num(float(m1.group(1)))}x{fmt_num(float(m1.group(2)))}，L={L}"
                break
            elif m2:
                res = f"∮{fmt_num(float(m2.group(2)))}x{fmt_num(float(m2.group(1)))}，L={L}"
                break
        if not res:
            for txt in texts:
                dims = parse_dimensions(txt)
                if len(dims) == 2:
                    res = f"∮{fmt_num(max(dims))}x{fmt_num(min(dims))}，L={L}"
                    break
        if not res:
            for txt in texts:
                d = parse_diameter(txt)
                if d > 0:
                    res = f"∮{fmt_num(d)}，L={L}"
                    break

    elif profile_type == "圆钢":
        for txt in texts:
            d = parse_diameter(txt)
            if d > 0:
                res = f"∮{fmt_num(d)}，L={L}"
                break

    elif profile_type == "方管":
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 3:
                sorted_dims = sorted(dims)
                res = f"{fmt_num((sorted_dims[1]+sorted_dims[2])/2)}x{fmt_num(sorted_dims[0])}，L={L}"
                break
            elif len(dims) == 2:
                res = f"{fmt_num(max(dims))}x{fmt_num(min(dims))}，L={L}"
                break

    elif profile_type == "H钢":
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 3:
                sorted_dims = sorted(dims, reverse=True)
                res = f"{fmt_num(sorted_dims[0])}x{fmt_num(sorted_dims[1])}x{fmt_num(sorted_dims[2])}，L={L}"
                break

    elif profile_type == "角钢":
        model_no = next((parse_model_no(t) for t in texts if parse_model_no(t)), "")
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 3:
                sorted_dims = sorted(dims)
                res = f"{fmt_num((sorted_dims[1]+sorted_dims[2])/2)}x{fmt_num(sorted_dims[0])}，L={L}"
                break
            elif len(dims) == 2:
                res = f"{fmt_num(max(dims))}x{fmt_num(min(dims))}，L={L}"
                break
        if not res and model_no:
            res = f"{model_no}，L={L}"

    elif profile_type == "槽钢":
        model_no = next((parse_model_no(t) for t in texts if parse_model_no(t)), "")
        if not model_no:
            for txt in texts:
                m = re.search(r'\[\s*(\d+)', txt)
                if m:
                    model_no = f"{m.group(1)}#"
                    break
        if model_no:
            res = f"{model_no}，L={L}"

    elif profile_type == "扁钢":
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 2:
                res = f"{fmt_num(min(dims))}x{fmt_num(max(dims))}，L={L}"
                break

    elif profile_type == "工字钢":
        model_no = next((parse_model_no(t) for t in texts if parse_model_no(t)), "")
        if model_no:
            res = f"{model_no}，L={L}"

    elif profile_type == "矩管":
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 3:
                sorted_dims = sorted(dims, reverse=True)
                res = f"{fmt_num(sorted_dims[0])}x{fmt_num(sorted_dims[1])}x{fmt_num(sorted_dims[2])}，L={L}"
                break

    elif profile_type in ("轻轨", "重轨"):
        for txt in texts:
            m = re.search(r'([pP]\d+|\d+\s*kg(?:/m)?)', txt)
            if m:
                res = f"{m.group(1).upper()}，L={L}"
                break

    # 兜底匹配
    if not res:
        part_name_lower = data.part_name.lower()
        filename_lower = data.filename_lower
        
        is_target_material = (
            profile_type in FALLBACK_TARGET_PROFILE_TYPES or
            any(m in part_name_lower or m in filename_lower for m in FALLBACK_TARGET_MATERIALS)
        )
        
        if is_target_material:
            shapes_count, min_comp, active_components = get_shape_count_and_min_area_shape(data.geom_entities, data=data)
            if min_comp:
                numeric_vals = get_numeric_dimensions_on_component(data, min_comp, tol=15.0)
                if numeric_vals:
                    numeric_vals.sort(reverse=True)
                    fmt_num_fn = lambda v: str(int(v)) if v.is_integer() else f"{v:.2f}".rstrip('0').rstrip('.')
                    model_str = "x".join([fmt_num_fn(v) for v in numeric_vals])
                    res = f"{model_str}，L={L}"
                    print(f"  [型材自动提取型号] 针对 {profile_type or '目标型材'} 提取到的最小面积图形型号为: {res}")

    if not res:
        model_no = next((parse_model_no(t) for t in texts if parse_model_no(t)), "")
        if model_no:
            res = f"{model_no}，L={L}"
        else:
            for txt in texts:
                dims = parse_dimensions(txt)
                if len(dims) == 3:
                    sorted_dims = sorted(dims, reverse=True)
                    res = f"{fmt_num(sorted_dims[0])}x{fmt_num(sorted_dims[1])}x{fmt_num(sorted_dims[2])}，L={L}"
                    break
                elif len(dims) == 2:
                    res = f"{fmt_num(max(dims))}x{fmt_num(min(dims))}，L={L}"
                    break
        if not res:
            res = f"无，L={L}"

    return res
