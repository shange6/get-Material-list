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
            val = parse_num_from_str(m.group(1))
            if val > 0.0:
                if max_val is None or val <= max_val:
                    numeric_vals.append(val)
    return numeric_vals


def _has_numeric_or_diameter_dimensions(data, comp, tol=15.0) -> bool:
    """
    检查组件是否有数字标注或直径标注。
    """
    if not data or not hasattr(data, "dimension_data") or not data.dimension_data:
        return False
    dims = get_dimensions_on_component(data, comp, tol=tol)
    for d in dims:
        d_clean = d.strip()
        # 1. 检查是否为纯数字标注
        if re.match(r'^(\d+(?:\.\d+)?)$', d_clean):
            return True
        # 2. 检查是否包含直径符号 '∮' 或 '直径' 或 'diameter' 等
        if '∮' in d_clean or '直径' in d_clean or 'diameter' in d_clean:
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

    # 1. 闭合过滤：仅保留完全闭合的图形。如果没有闭合的图形，直接返回 0。
    closed_components = [c for c in merged_components if _check_component_closed(c['entities'])]
    if not closed_components:
        return 0, None, []

    # 2. 面积过滤：把面积小于 1.0 的图形过滤掉
    valid_components = []
    for c in closed_components:
        x1, y1, x2, y2 = c['bbox']
        area = (x2 - x1) * (y2 - y1)
        if area >= 1.0:
            valid_components.append(c)

    # 3. 标注过滤：过滤掉既没有数字标注也没有直径标注的图形
    final_components = []
    if data is not None:
        for c in valid_components:
            if _has_numeric_or_diameter_dimensions(data, c, tol=15.0):
                final_components.append(c)
    else:
        final_components = valid_components

    # 4. 获取最小面积的图形（作为 fallback 计算厚度的依据）
    min_comp = None
    if final_components:
        min_comp = min(final_components, key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]))

    return len(final_components), min_comp, final_components


def extract_dimensions_normal(data, max_comp: dict | None, is_profile: bool) -> tuple[float, float]:
    """
    正常提取逻辑（有效闭合图形数 > 0）：根据标注分类（水平/垂直）和最大图形包围盒计算长宽。
    """
    horiz_vals = []
    vert_vals = []
    
    # 第一阶段：先提取纯数字的标注（即完全只有数字或数字带小数点的文本）
    for meas, clean_text, _, dp2, dp3, angle in data.dimension_data:
        clean_text_strip = clean_text.strip()
        # 排除直径标注以防止污染长度和宽度计算
        if any(sym in clean_text_strip for sym in ('∮', '直径', 'diameter')):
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

    # 第二阶段：如果没有找到任何纯数字的标注，则提取带有公差的标注（提取前面的数字）
    if not horiz_vals and not vert_vals:
        for meas, clean_text, _, dp2, dp3, angle in data.dimension_data:
            clean_text_strip = clean_text.strip()
            # 排除直径标注以防止污染长度 and 宽度计算
            if any(sym in clean_text_strip for sym in ('∮', '直径', 'diameter')):
                continue
            # 匹配数字开头且带有公差修饰符的标注（如 29%%P0.05, 29±0.05, 29+0.1, 29-0.2 等）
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
        # 如果是板材且没有找到任何线性标注，但有直径标注，说明是圆形板材
        # 直接使用最大直径作为长和宽，防止包围盒被其他辅助线/引线拉长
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
    """
    空间几何聚类与零件主尺寸 (长、宽、图形数、计算厚度) 解析核心算法。
    """
    entities = data.geom_entities
    
    # 判断是否为型材零件（对于型材，若有图面尺寸标注则强行使用标注尺寸，无需通过包围盒修正）
    part_type = classify_part_type(data, thickness_val)
    is_profile = part_type not in ("板材", "外购", "结合件")

    if not entities:
        # 兜底：物理图元为空，调用正常尺寸计算函数（由于物理图元为空，max_comp为None）
        length, width = extract_dimensions_normal(data, max_comp=None, is_profile=is_profile)
        print(f"  [图形数为0兜底] 物理图元为空，调用正常尺寸计算函数: 长度={length}, 宽度={width}")
        return length, width, 0, 0.0

    shapes_count, min_comp, active_components = get_shape_count_and_min_area_shape(entities, data=data)
    if shapes_count == 0:
        # 兜底：图形数为0，调用正常尺寸计算函数（由于图形数为0，max_comp为None）
        length, width = extract_dimensions_normal(data, max_comp=None, is_profile=is_profile)
        print(f"  [图形数为0兜底] 图形数为0，调用正常尺寸计算函数: 长度={length}, 宽度={width}")
        return length, width, 0, 0.0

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

    # 调用抽离出的正常尺寸计算函数
    best_l, best_w = extract_dimensions_normal(data, max_comp, is_profile)

    return clean_num_type(best_l), clean_num_type(best_w), shapes_count, clean_num_type(min_shape_thickness_fallback)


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


# ==============================================================================
# 公共辅助/业务抽取函数 (满足第 5 条要求，有可能被其他函数调用的公共函数单独抽离)
# ==============================================================================

def calculate_diameter(data) -> float:
    """
    计算直径：获取图中所有的标注，找到带有φ符号的所有标注，取最大的那个值，为直径。
    """
    dia_vals = []
    # ezdxf 把 %%c, φ 等符号在 clean_text 中统一规范化为了 '∮'
    for meas, clean_text, dimtype, _, _, _ in data.dimension_data:
        # 找到带有 φ 符号（在 clean_text 中表现为 '∮'，或者是直径标注类型）的标注
        if '∮' in clean_text or (dimtype & 7) == 3:
            # 优先提取紧跟在 ∮ 之后的数字
            m = re.search(r'∮\s*(\d+(?:\.\d+)?)', clean_text)
            if m:
                val = float(m.group(1))
            else:
                # 否则，如果 text 中有任何数字，提取所有的数字
                nums = [float(x) for x in re.findall(r'(\d+(?:\.\d+)?)', clean_text)]
                if nums:
                    val = max(nums)
                else:
                    # 否则使用几何测量值
                    val = meas
            dia_vals.append(val)
    if dia_vals:
        return max(dia_vals)
    return 0.0


def extract_thickness_from_spec(spec_str: str) -> float:
    """
    从规格/型号文本中提取型材厚度值（例如从 '50x50x5'、'∮50x5' 提取最小数值 5.0 作为厚度）。
    """
    if not spec_str or spec_str == "-":
        return 0.0
    # 提取标明长度前的型号部分
    cross_section = spec_str.split('，L=')[0].split(',L=')[0].split('，l=')[0].split(',l=')[0].strip()
    cross_norm = cross_section.lower().replace('×', 'x').replace('*', 'x')
    if 'x' in cross_norm:
        parts = cross_norm.split('x')
        nums = []
        for p in parts:
            m = re.search(r'(\d+(?:\.\d+)?)', p)
            if m:
                nums.append(float(m.group(1)))
        if nums:
            return min(nums)
    return 0.0


# ==============================================================================
# 高效几何计算缓存机制 (避免 get_length/get_width/get_shape_count 等多次运算慢速几何聚类)
# ==============================================================================

def _analyze_dimensions_cached(data, initial_thickness: float) -> tuple[float, float, int, float]:
    """
    针对 DTO 实例缓存并共享高开销的几何空间解析结果 (长度、宽度、图形数、Fallback 计算厚度)。
    """
    cache_key = f"_cached_dims_{initial_thickness}"
    if not hasattr(data, cache_key):
        val = analyze_dimensions(data, initial_thickness)
        setattr(data, cache_key, val)
    return getattr(data, cache_key)


# ==============================================================================
# 3. 统一属性获取 Getter 接口 (满足第 3 条要求，全部以 get_ 开头，逻辑保持不变)
# ==============================================================================

def get_part_name(data) -> str:
    """
    获取零件名称。
    """
    return data.part_name


def get_material_type(data, initial_thickness: float) -> str:
    """
    获取材料类型 (例如 "板材", "外购", "结合件", "圆钢", "钢管", "角钢" 等)。
    """
    if check_if_purchased(data):
        return "外购"
    if classify_assembly_or_part(data) == "结合件":
        return "结合件"
    return classify_part_type(data, initial_thickness)


def get_length(data, initial_thickness: float) -> float:
    """
    获取零件图面长度。
    """
    length, _, _, _ = _analyze_dimensions_cached(data, initial_thickness)
    return clean_num_type(length)


def get_width(data, initial_thickness: float) -> float:
    """
    获取零件图面宽度 (若为型材，由调用方负责格式化为 "-")。
    """
    _, width, _, _ = _analyze_dimensions_cached(data, initial_thickness)
    return clean_num_type(width)


def get_shape_count(data) -> int:
    """
    获取零件图面的有效闭合图形个数。
    """
    # 这里的 thickness 对图形数的计算没有影响，故传入 0.0 即可
    _, _, shapes_count, _ = _analyze_dimensions_cached(data, 0.0)
    return shapes_count


def get_specification(data, material_type: str, length: float, initial_thickness: float) -> str:
    """
    获取规格/型号字符串描述。
    """
    if material_type in ("外购", "结合件", "板材"):
        return "-"

    def fmt_num(v: float) -> str:
        return str(int(v)) if v.is_integer() else f"{v:.2f}".rstrip('0').rstrip('.')

    # 1. 针对钢管、铜管、圆管的规格型号更新
    part_name_lower = data.part_name.lower()
    filename_lower = data.filename_lower
    is_pipe_or_sleeve = (
        material_type in ("铜管", "钢管", "圆管") or
        (material_type == "型材" and any(kw in part_name_lower or kw in filename_lower for kw in ("套", "管", "铜", "steel", "copper", "pipe", "sleeve")))
    )

    if is_pipe_or_sleeve:
        spec_str = get_profile_specification(data, length, initial_thickness)
        extracted_thickness = extract_thickness_from_spec(spec_str)
        if extracted_thickness <= 0.0:
            fallback_thickness, max_dia = calculate_pipe_thickness_fallback_and_max_dia(data)
            if fallback_thickness > 0.0 and max_dia > 0.0:
                updated_spec = f"φ{fmt_num(max_dia)}x{fmt_num(fallback_thickness)}，L={fmt_num(length)}"
                print(f"  [规格型号更新] 管类/套类计算厚度完毕，更新规格型号为: {updated_spec}")
                return updated_spec
        return spec_str.replace('∮', 'φ')

    # 2. 针对角钢的规格型号更新
    if material_type == "角钢":
        spec_str = get_profile_specification(data, length, initial_thickness)
        extracted_thickness = extract_thickness_from_spec(spec_str)
        if extracted_thickness <= 0.0:
            shapes_count, min_comp, active_components = get_shape_count_and_min_area_shape(data.geom_entities, data=data)
            # 确定是否存在合法的 fallback 厚度
            fallback_thickness = 0.0
            # 1. 优先从最小图形找
            if min_comp:
                numeric_dims = get_numeric_dimensions_on_component(data, min_comp, tol=30.0, max_val=MAX_THICKNESS_CANDIDATE)
                if numeric_dims:
                    min_val = min(numeric_dims)
                    is_int = min_val.is_integer()
                    val_int = int(min_val) if is_int else 0
                    if is_int and (val_int in COMMON_PLATE_THICKNESSES):
                        fallback_thickness = min_val
            # 2. 兜底从整图找最小纯数字
            if fallback_thickness == 0.0:
                all_pure_nums = []
                for meas, clean_text, _, _, _, _ in data.dimension_data:
                    clean_text_strip = clean_text.strip()
                    if any(sym in clean_text_strip for sym in ('∮', '直径', 'diameter')):
                        continue
                    pure_num_match = re.match(r'^(\d+(?:\.\d+)?)$', clean_text_strip)
                    if pure_num_match:
                        try:
                            val = float(pure_num_match.group(1))
                            if 0 < val <= MAX_THICKNESS_CANDIDATE:
                                all_pure_nums.append(val)
                        except ValueError:
                            pass
                if all_pure_nums:
                    min_val = min(all_pure_nums)
                    is_int = min_val.is_integer()
                    val_int = int(min_val) if is_int else 0
                    if is_int and (val_int in COMMON_PLATE_THICKNESSES):
                        fallback_thickness = min_val
            
            # 如果算出了 fallback 厚度
            if fallback_thickness > 0.0:
                # 寻找包含该厚度标注的组件作为“厚度图形”
                thickness_comp = None
                sorted_comps = sorted(active_components, key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]))
                for c in sorted_comps:
                    c_nums = get_numeric_dimensions_on_component(data, c, tol=30.0)
                    if fallback_thickness in c_nums:
                        thickness_comp = c
                        break
                
                # 如果没找到，退而求其次，找面积最小且有数字标注的闭合图形
                if not thickness_comp:
                    for c in sorted_comps:
                        c_nums = get_numeric_dimensions_on_component(data, c, tol=30.0)
                        if c_nums:
                            thickness_comp = c
                            break
                
                # 获取该厚度图形的所有数字标注
                target_dims = []
                if thickness_comp:
                    target_dims = get_numeric_dimensions_on_component(data, thickness_comp, tol=30.0)
                
                # 如果最终没有找到标注，则使用整图的标注兜底
                if not target_dims:
                    for meas, clean_text, _, _, _, _ in data.dimension_data:
                        clean_text_strip = clean_text.strip()
                        if any(sym in clean_text_strip for sym in ('∮', '直径', 'diameter')):
                            continue
                        pure_num_match = re.match(r'^(\d+(?:\.\d+)?)$', clean_text_strip)
                        if pure_num_match:
                            try:
                                val = float(pure_num_match.group(1))
                                if val > 0:
                                    target_dims.append(val)
                            except ValueError:
                                pass
                
                if target_dims:
                    target_dims.sort(reverse=True)
                    model_str = "x".join([fmt_num(v) for v in target_dims])
                    updated_spec = f"{model_str}，L={fmt_num(length)}"
                    print(f"  [规格型号更新] 角钢计算厚度完毕，更新规格型号为: {updated_spec}")
                    return updated_spec
        return spec_str.replace('∮', 'φ')

    if material_type == "圆钢":
        dia = calculate_diameter(data)
        if dia > 0.0:
            return f"φ{fmt_num(dia)}，L={fmt_num(length)}"
        else:
            orig_spec = get_profile_specification(data, length, initial_thickness)
            return orig_spec.replace('∮', 'φ')

    # 其他型材的规格描述组装
    orig_spec = get_profile_specification(data, length, initial_thickness)
    return orig_spec.replace('∮', 'φ')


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
            if '∮' in d_lower or '直径' in d_lower or 'diameter' in d_lower:
                m = re.search(r'(?:∮|直径|diameter)\s*(\d+(?:\.\d+)?)', d_lower)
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
            return abs(d_list[0] - d_list[1]), d_list[0]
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
    """
    if material_type == "圆钢" or material_type in ("外购", "结合件"):
        return 0

    # 1. 优先获取初始图纸设计厚度 (δ 或 t)
    thickness = extract_thickness(data)

    # 2. 如果是板材
    if material_type == "板材":
        if thickness == 0.0:
            _, _, _, fallback_thickness = _analyze_dimensions_cached(data, 0.0)
            if fallback_thickness > 0.0:
                thickness = fallback_thickness
        return clean_num_type(thickness)

    # 3. 如果是其他型材中的管套类 (铜管、钢管、圆管等)
    part_name_lower = data.part_name.lower()
    filename_lower = data.filename_lower
    is_pipe_or_sleeve = (
        material_type in ("铜管", "钢管", "圆管") or
        (material_type == "型材" and any(kw in part_name_lower or kw in filename_lower for kw in ("套", "管", "铜", "steel", "copper", "pipe", "sleeve")))
    )

    if is_pipe_or_sleeve:
        extracted_thickness = extract_thickness_from_spec(spec_str)
        if extracted_thickness > 0.0:
            return clean_num_type(extracted_thickness)

        # 遍历有效闭合图形，寻找标注中恰好含有两个不同直径标注的图形，将其直径差绝对值作为最终厚度
        return clean_num_type(calculate_pipe_thickness_fallback(data))

    # 4. 如果是其他普通型材，依然沿用原有的几何 Fallback 厚度规则
    extracted_thickness = extract_thickness_from_spec(spec_str)
    if extracted_thickness > 0.0:
        return clean_num_type(extracted_thickness)

    _, _, _, fallback_thickness = _analyze_dimensions_cached(data, 0.0)
    if fallback_thickness > 0.0:
        return clean_num_type(fallback_thickness)

    return 0


def get_weight(data) -> str:
    """
    获取零件的单重。
    """
    return extract_weight(data)
