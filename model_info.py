# -*- coding: utf-8 -*-
"""
@File        : model_info.py
@Description : 规格尺寸及型号（Model）提取与解析模块。
               包含：
               1. spec_info 中的规格维度拆分逻辑（从 Excel BOM 解析长宽厚直径等）
               2. cad_info 中的 CAD 图纸规格型号提取逻辑（从 DWG 图纸文本/几何提取型号字符串）
                  注意：所有输出均不含 L=[长度] 后缀。
"""

import re


# ==============================================================================
# 原 spec_info.py 中的规格维度提取逻辑（保持不变）
# ==============================================================================

def unify_diameter_symbol(text: str, target: str = "φ") -> str:
    """
    将各种不同的直径符号变体统一替换为同一个直径符号。
    支持替换的符号包括：%%c, %%C, ∮, ф, Ф, ø, Ø, ∅, φ, Φ。
    """
    if not text:
        return ""
    pattern = re.compile(r'%%[cC]|∮|ф|Ф|ø|Ø|φ|Φ|∅')
    return pattern.sub(target, text)


def unify_thickness_symbol(text: str, target: str = "δ") -> str:
    """
    将各种不同的厚度符号变体统一替换为同一个厚度符号。
    支持替换的符号包括：δ, t, T。
    """
    if not text:
        return ""
    pattern = re.compile(r'δ|(?<=\b)[tT](?=\d|=)|(?<=\d)[tT](?=\b)')
    return pattern.sub(target, text)


def extract_dimensions_from_spec(item: dict) -> None:
    """
    从规格中按顺序提取长、宽、厚、直径、型号、长度并写入 item 中。
    """
    result = {
        "long_side": None,
        "short_side": None,
        "thickness": None,
        "diameter": None,
        "model": None,
        "length": None
    }

    # 编译 regex 模式，无首尾锚定，使用捕获组获取所有数字，支持大小写 X
    re_3d = re.compile(r"(\d+(?:\.\d+)?)[xX*×](\d+(?:\.\d+)?)[xX*×](\d+(?:\.\d+)?)")
    re_phi2 = re.compile(r"φ(\d+(?:\.\d+)?)[xX*×](\d+(?:\.\d+)?)")
    re_2d = re.compile(r"(\d+(?:\.\d+)?)[xX*×](\d+(?:\.\d+)?)")
    re_phi1 = re.compile(r"φ(\d+(?:\.\d+)?)")
    re_md1 = re.compile(r"(\d+(?:\.\d+)?)#")
    re_md2 = re.compile(r"#(\d+(?:\.\d+)?)")
    re_len = re.compile(r"[Ll]\s*=\s*(\d+(?:\.\d+)?)")
    re_thick = re.compile(r"δ\s*=?\s*(\d+(?:\.\d+)?)")

    spec = item.get("spec", "") or ""
    if not spec:
        item.update(result)
        return

    # 统一直径符号为 φ，统一厚度符号为 δ
    spec_clean = unify_diameter_symbol(spec, "φ")
    spec_clean = unify_thickness_symbol(spec_clean, "δ")

    # 按照定义的顺序进行搜索匹配，匹配到就处理并从 spec 字符串中删除被匹配的部分

    # 3D 尺寸
    m = re_3d.search(spec_clean)
    if m:
        num_strs = m.groups()
        parsed = [(float(x), x) for x in num_strs]
        parsed.sort(key=lambda x: x[0], reverse=True)
        result["long_side"] = parsed[0][1]
        result["short_side"] = parsed[1][1]
        result["thickness"] = parsed[2][1]
        spec_clean = spec_clean[:m.start()] + spec_clean[m.end():]

    # Phi2 直径 x 厚度
    m = re_phi2.search(spec_clean)
    if m:
        result["diameter"] = m.group(1)
        result["thickness"] = m.group(2)
        spec_clean = spec_clean[:m.start()] + spec_clean[m.end():]

    # 2D 尺寸
    m = re_2d.search(spec_clean)
    if m:
        num_strs = m.groups()
        parsed = [(float(x), x) for x in num_strs]
        parsed.sort(key=lambda x: x[0], reverse=True)
        result["long_side"] = parsed[0][1]
        result["thickness"] = parsed[1][1]
        spec_clean = spec_clean[:m.start()] + spec_clean[m.end():]

    # Phi1 直径
    m = re_phi1.search(spec_clean)
    if m:
        result["diameter"] = m.group(1)
        spec_clean = spec_clean[:m.start()] + spec_clean[m.end():]

    # Model1 (数字#) 或 槽钢特殊匹配
    if item.get("true_material") == "槽钢":
        from cad_config import CHANNEL_STEEL
        sorted_keys = sorted(CHANNEL_STEEL.keys(), key=len, reverse=True)
        matched_key = None
        spec_clean_lower = spec_clean.lower()
        spec_lower = spec.lower()
        for key in sorted_keys:
            key_lower = key.lower()
            if (key_lower in spec_clean_lower) or (key_lower in spec_lower):
                matched_key = key
                idx = spec_clean_lower.find(key_lower)
                if idx != -1:
                    spec_clean = spec_clean[:idx] + spec_clean[idx + len(key_lower):]
                break
        if matched_key:
            result["model"] = matched_key
    else:
        m = re_md1.search(spec_clean)
        if m:
            result["model"] = m.group(0)
            spec_clean = spec_clean[:m.start()] + spec_clean[m.end():]

        # Model2 (#数字)
        m = re_md2.search(spec_clean)
        if m:
            result["model"] = m.group(0)
            spec_clean = spec_clean[:m.start()] + spec_clean[m.end():]

    # Length (L=长度)
    m = re_len.search(spec_clean)
    if m:
        result["length"] = m.group(1)
        spec_clean = spec_clean[:m.start()] + spec_clean[m.end():]

    # Thickness (δ/t)
    m = re_thick.search(spec_clean)
    if m:
        if result["thickness"] is None:
            result["thickness"] = m.group(1)
        spec_clean = spec_clean[:m.start()] + spec_clean[m.end():]

    item.update(result)


def step5_extract_dimensions(standard_list: list[dict]) -> None:
    """
    步骤五：规格尺寸精准拆分
    功能描述：遍历标准化列表中的所有零件，从其 spec 字段中通过大规则优先、切除匹配的方法，
    精细拆分出零件对应的长、宽、厚、直径、型号、长度等属性。
    """
    print("[步骤五] 正在从规格型号中智能剥离各维度具体数值（diameter, thickness, length, etc.）...")
    for item in standard_list:
        extract_dimensions_from_spec(item)


# ==============================================================================
# CAD 图纸规格型号提取逻辑（从 cad_analyzer.py 迁移并重写）
# ==============================================================================

def get_cad_model(data, material_type: str, length: float, thickness: float) -> str:
    """
    从 CAD 图纸数据中提取零件的规格型号字符串。

    优先级规则（所有输出均不含 L=[长度] 后缀）：
    1.  空/外购件/组合件          → 返回空字符串 ""
    2.  板材（钢板/不锈钢板/花纹板/锰板）→ 返回厚度值字符串（如 "6"、"8.5"），无厚度时返回 ""
    3.  管/套类（圆管/铜管/钢管）  → φ[外径]x[壁厚]
            优先级1: 文本中 φ[D]x[T] 或 [T]xφ[D] 格式
            优先级2: 文本中 2D 连字符（较大值外径，较小值壁厚）
            优先级3: 几何兜底（同心圆差值的一半为壁厚）
    4.  角钢（含不等边角钢）       → [边1]x[边2]x[厚]
            优先级1: 文本 ∠/L 格式或 AxBxT 格式
            优先级2: 几何兜底（最小封闭图形周围标注数值）
    5.  圆钢/轴/销/柱类           → φ[直径]
    6.  方管/矩管                 → [长]x[宽]x[厚]
    7.  槽钢/工字钢               → [型号#]（如 36#、18#）
    8.  扁钢                      → [厚]x[宽]
    9.  H钢                       → [H]x[B]x[t]
    10. 轻轨/重轨                 → P24 或 XX kg/m 格式
    11. 兜底未识别型材             → 打印警告，返回 ""

    Parameters
    ----------
    data          : CAD 图纸 DTO 对象（由 cad_extractor.extract_drawing_data 生成）
    material_type : str   通过 cad_analyzer.get_material_type() 获取的材质类型字符串
    length        : float 通过 cad_analyzer.get_length() 获取的零件图面长度（mm）
    thickness     : float 通过 cad_analyzer.extract_thickness() 获取的初始板厚（mm）

    Returns
    -------
    str  规格型号字符串，不含 L=[长度] 后缀
    """
    # 延迟导入，避免与 cad_analyzer 形成循环引用
    import cad_analyzer
    from cad_config import (
        SPEC_IGNORED_KEYWORDS,
        FALLBACK_TARGET_PROFILE_TYPES,
        FALLBACK_TARGET_MATERIALS,
        MAX_THICKNESS_CANDIDATE,
        COMMON_PLATE_THICKNESSES,
        DIAMETER_REPLACE_RE,
    )

    PLATE_TYPES = ("钢板", "不锈钢板", "花纹板", "锰板")

    # --------------------------------------------------------------------------
    # 规则 1：空字符串 / 外购件 / 组合件 → 返回空字符串
    # --------------------------------------------------------------------------
    if not material_type or material_type in ("外购件", "组合件"):
        return ""

    # --------------------------------------------------------------------------
    # 规则 2：板材类 → 返回厚度值字符串
    # --------------------------------------------------------------------------
    if material_type in PLATE_TYPES:
        if thickness > 0:
            return cad_analyzer.fmt_num(thickness)
        return ""

    # --------------------------------------------------------------------------
    # 内部辅助函数（局部作用域，依赖 cad_analyzer 和 cad_config）
    # --------------------------------------------------------------------------
    def _get_texts() -> list[str]:
        """获取过滤后的规格提取用文本列表。"""
        return [t for t in data.rich_texts_for_spec
                if not any(ign in t for ign in SPEC_IGNORED_KEYWORDS)]

    def _parse_dims(text: str) -> list[float]:
        """从文本中提取以 x/×/* 连接的分段尺寸数值列表。"""
        n = text.lower().replace('×', 'x').replace('*', 'x')
        m3 = re.search(r'(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)', n)
        if m3:
            return [float(m3.group(1)), float(m3.group(2)), float(m3.group(3))]
        m2 = re.search(r'(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)', n)
        if m2:
            return [float(m2.group(1)), float(m2.group(2))]
        return []

    def _parse_dia(text: str) -> float:
        """从文本中提取直径值（φ/∮/直径前缀）。"""
        n = DIAMETER_REPLACE_RE.sub('φ', text.lower())
        m = re.search(r'φ\s*(\d+(?:\.\d+)?)', n)
        if m:
            return float(m.group(1))
        m = re.search(r'直径\s*(\d+(?:\.\d+)?)', n)
        if m:
            return float(m.group(1))
        return 0.0

    def _parse_model_no(text: str) -> str:
        """从文本中提取以 # 结尾的型钢型号编号，如 36#。"""
        m = re.search(r'(\d+)\s*#', text)
        return f"{m.group(1)}#" if m else ""

    def fmt(v: float) -> str:
        return cad_analyzer.fmt_num(v)

    texts = _get_texts()
    profile_type = cad_analyzer.get_profile_type(data)
    part_name_lower = data.part_name.lower()
    filename_lower = data.filename_lower

    # --------------------------------------------------------------------------
    # 规则 3：管/套类 → φ[外径]x[壁厚]
    # --------------------------------------------------------------------------
    is_pipe = (
        material_type in ("铜管", "钢管", "圆管") or
        any(kw in part_name_lower or kw in filename_lower
            for kw in ("管", "套", "铜", "pipe", "sleeve", "steel", "copper"))
    )
    if is_pipe:
        # 优先级1：文本中 φ[OD]x[WT] 或 [WT]xφ[OD]
        for txt in texts:
            n = DIAMETER_REPLACE_RE.sub('φ', txt.lower().replace('×', 'x').replace('*', 'x'))
            m1 = re.search(r'φ\s*([0-9]+(?:\.[0-9]+)?)\s*x\s*([0-9]+(?:\.[0-9]+)?)', n)
            m2 = re.search(r'([0-9]+(?:\.[0-9]+)?)\s*x\s*φ\s*([0-9]+(?:\.[0-9]+)?)', n)
            if m1:
                return f"φ{fmt(float(m1.group(1)))}x{fmt(float(m1.group(2)))}"
            if m2:
                return f"φ{fmt(float(m2.group(2)))}x{fmt(float(m2.group(1)))}"

        # 优先级2：文本中 2D 连字符（较大值为外径，较小值为壁厚）
        for txt in texts:
            dims = _parse_dims(txt)
            if len(dims) == 2:
                return f"φ{fmt(max(dims))}x{fmt(min(dims))}"

        # 优先级3：几何兜底（双重同心圆计算内外径差的一半为壁厚）
        geom_t, max_dia = cad_analyzer.calculate_pipe_thickness_fallback_and_max_dia(data)
        if geom_t > 0.0 and max_dia > 0.0:
            print(f"  [规格型号] 管/套类几何兜底: φ{fmt(max_dia)}x{fmt(geom_t)}")
            return f"φ{fmt(max_dia)}x{fmt(geom_t)}"

        # 仅提取到直径（无壁厚）
        for txt in texts:
            d = _parse_dia(txt)
            if d > 0:
                return f"φ{fmt(d)}"

        print(f"  [型号警告] 管/套类零件 '{data.part_name}' 未能提取规格型号")
        return ""

    # --------------------------------------------------------------------------
    # 规则 4：角钢（含不等边角钢）→ [边1]x[边2]x[厚]
    # --------------------------------------------------------------------------
    if profile_type in ("角钢", "不等边角钢"):
        # 优先级1：文本提取 ∠63x6 / L63x6 / 63x63x6
        for txt in texts:
            n = txt.replace('×', 'x').replace('*', 'x')
            # 匹配 ∠A 或 L/l 开头格式，如 ∠63x6、L63x6
            m_angle = re.search(r'(?:∠|[lL])\s*(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)', n)
            if m_angle:
                side = float(m_angle.group(1))
                t = float(m_angle.group(2))
                return f"{fmt(side)}x{fmt(side)}x{fmt(t)}"
            dims = _parse_dims(txt)
            if len(dims) == 3:
                if profile_type == "不等边角钢":
                    sorted_dims = sorted(dims, reverse=True)
                    return f"{fmt(sorted_dims[0])}x{fmt(sorted_dims[1])}x{fmt(sorted_dims[2])}"
                else:
                    # 等边角钢：取最大两个值中最小者作为边长（两边相等），最小值为厚度
                    sorted_dims = sorted(dims, reverse=True)
                    return f"{fmt(sorted_dims[0])}x{fmt(sorted_dims[1])}x{fmt(sorted_dims[2])}"
            if len(dims) == 2:
                # [边长]x[厚] → [边长]x[边长]x[厚]（等边角钢）
                big, small = max(dims), min(dims)
                return f"{fmt(big)}x{fmt(big)}x{fmt(small)}"

        # 型号 36# 格式
        for txt in texts:
            mn = _parse_model_no(txt)
            if mn:
                return mn

        # 优先级2：几何兜底 — 基于端点匹配方式提取 min_comp 的标注值
        shapes_count, min_comp, active_components = cad_analyzer.get_shape_count_and_min_area_shape(
            data.geom_entities, data=data)

        if min_comp:
            # 使用端点匹配方式提取 min_comp 的所有纯数字标注值
            # 容差设为 30.0，最大约束为 MAX_THICKNESS_CANDIDATE
            min_comp_dims = cad_analyzer.get_numeric_dimensions_by_endpoints(
                data, min_comp, tol=30.0)
            
            if min_comp_dims:
                # 最小的值为厚度，最大的两个值为边长
                thickness = min(min_comp_dims)
                side_vals = sorted([v for v in min_comp_dims if v != thickness], reverse=True)
                if len(side_vals) >= 2:
                    side1, side2 = side_vals[0], side_vals[1]
                elif len(side_vals) == 1:
                    # 只有一个边长值，两个边相等（等边角钢）
                    side1 = side2 = side_vals[0]
                else:
                    # 只有厚度值，没有边长值
                    side1 = side2 = thickness
                
                result_str = f"{fmt(side1)}x{fmt(side2)}x{fmt(thickness)}"
                print(f"  [规格型号] 角钢几何兜底(端点匹配): {result_str}")
                return result_str

        # 优先级3：标注及标准库兜底匹配（等边/不等边角钢）
        # 1. 获取图中所有尺寸标注的文本，过滤出纯数字标注
        pure_numbers = []
        for meas, clean_text, dimtype, dp2, dp3, angle in data.dimension_data:
            clean_text_strip = clean_text.strip()
            # 过滤出纯数字标注（删除带直径，带加减符号，带厚度符号等标注）
            bad_symbols = ('φ', '∮', '直径', 'diameter', '%%p', '±', '+', '-', 'δ', 't', 'T')
            if any(sym in clean_text_strip for sym in bad_symbols):
                continue
            m = re.match(r'^(\d+(?:\.\d+)?)$', clean_text_strip)
            if m:
                val = float(m.group(1))
                if val > 0:
                    pure_numbers.append(int(val) if val.is_integer() else val)

        if pure_numbers:
            from collections import Counter
            from cad_config import EQUAL_ANGLE_STEEL, UNEQUAL_ANGLE_STEEL
            
            num_counts = Counter(pure_numbers)
            duplicates = [num for num, count in num_counts.items() if count >= 2]
            
            # 2. 如果有重复的数字标注，且数字能匹配上等边角钢的key值，则把这个重复数字设为边长
            matched_equal = None
            for dup in sorted(duplicates, reverse=True):
                if dup in EQUAL_ANGLE_STEEL:
                    matched_equal = dup
                    break
                    
            if matched_equal is not None:
                side1 = side2 = matched_equal
                valid_ts = EQUAL_ANGLE_STEEL[matched_equal][0]
                
                # 寻找匹配标准库的厚度
                thickness_val = None
                for num in pure_numbers:
                    if num in valid_ts:
                        thickness_val = num
                        break
                if thickness_val is None:
                    calc_t = cad_analyzer.get_thickness(data, material_type, "")
                    if calc_t in valid_ts:
                        thickness_val = calc_t
                    elif calc_t > 0:
                        thickness_val = calc_t
                    else:
                        thickness_val = valid_ts[0] if valid_ts else 0
                
                result_str = f"{fmt(side1)}x{fmt(side2)}x{fmt(thickness_val)}"
                print(f"  [规格型号] 角钢标注兜底(等边匹配): {result_str}")
                return result_str

            # 3. 如果没有重复的数字标注，但其中任意两个数字可以同时匹配不等边角钢的key值，则把这2个数字设为边长
            unique_nums = list(set(pure_numbers))
            found_pair = None
            for i in range(len(unique_nums)):
                for j in range(i + 1, len(unique_nums)):
                    n1, n2 = unique_nums[i], unique_nums[j]
                    if (n1, n2) in UNEQUAL_ANGLE_STEEL:
                        found_pair = (n1, n2)
                        break
                    elif (n2, n1) in UNEQUAL_ANGLE_STEEL:
                        found_pair = (n2, n1)
                        break
                if found_pair:
                    break
                    
            if found_pair is not None:
                side1, side2 = max(found_pair), min(found_pair)
                valid_ts = UNEQUAL_ANGLE_STEEL[found_pair]
                
                # 寻找匹配标准库的厚度
                thickness_val = None
                for num in pure_numbers:
                    if num in valid_ts:
                        thickness_val = num
                        break
                if thickness_val is None:
                    calc_t = cad_analyzer.get_thickness(data, material_type, "")
                    if calc_t in valid_ts:
                        thickness_val = calc_t
                    elif calc_t > 0:
                        thickness_val = calc_t
                    else:
                        thickness_val = valid_ts[0] if valid_ts else 0
                        
                result_str = f"{fmt(side1)}x{fmt(side2)}x{fmt(thickness_val)}"
                print(f"  [规格型号] 角钢标注兜底(不等边匹配): {result_str}")
                return result_str

        print(f"  [型号警告] 角钢零件 '{data.part_name}' 未能提取规格型号")
        return ""

    # --------------------------------------------------------------------------
    # 规则 5：圆钢/轴/销/柱类 → φ[直径]
    # --------------------------------------------------------------------------
    is_shaft = (
        profile_type == "圆钢" or
        any(kw in part_name_lower or kw in filename_lower
            for kw in ("轴", "销", "柱", "shaft", "pin", "column"))
    )
    if is_shaft:
        dia = cad_analyzer.calculate_diameter(data)
        if dia > 0.0:
            return f"φ{fmt(dia)}"
        for txt in texts:
            d = _parse_dia(txt)
            if d > 0:
                return f"φ{fmt(d)}"
        print(f"  [型号警告] 圆钢/轴/销/柱类零件 '{data.part_name}' 未能提取直径")
        return ""

    # --------------------------------------------------------------------------
    # 规则 6：方管/矩管 → [长]x[宽]x[厚]
    # --------------------------------------------------------------------------
    if profile_type in ("方管", "矩管"):
        for txt in texts:
            dims = _parse_dims(txt)
            if len(dims) == 3:
                sorted_dims = sorted(dims, reverse=True)
                return f"{fmt(sorted_dims[0])}x{fmt(sorted_dims[1])}x{fmt(sorted_dims[2])}"
            if len(dims) == 2:
                return f"{fmt(max(dims))}x{fmt(min(dims))}"
        print(f"  [型号警告] 方管/矩管零件 '{data.part_name}' 未能提取规格型号")
        return ""

    # --------------------------------------------------------------------------
    # 规则 7：槽钢/工字钢 → [型号#]（如 36#、18#）
    # --------------------------------------------------------------------------
    if profile_type == "槽钢":
        from cad_config import CHANNEL_STEEL
        matched_key = ""
        # 按照 key 长度降序排序，优先匹配较长的 key
        sorted_keys = sorted(CHANNEL_STEEL.keys(), key=len, reverse=True)
        for txt in texts:
            txt_lower = txt.lower()
            for key in sorted_keys:
                if key.lower() in txt_lower:
                    matched_key = key
                    break
            if matched_key:
                break
        return matched_key

    if profile_type == "工字钢":
        for txt in texts:
            mn = _parse_model_no(txt)
            if mn:
                return mn
        print(f"  [型号警告] 工字钢零件 '{data.part_name}' 未能提取型号")
        return ""

    # --------------------------------------------------------------------------
    # 规则 8：扁钢 → [厚]x[宽]
    # --------------------------------------------------------------------------
    if profile_type == "扁钢":
        for txt in texts:
            dims = _parse_dims(txt)
            if len(dims) == 2:
                return f"{fmt(min(dims))}x{fmt(max(dims))}"
        print(f"  [型号警告] 扁钢零件 '{data.part_name}' 未能提取规格型号")
        return ""

    # --------------------------------------------------------------------------
    # 规则 9：H钢 → [H]x[B]x[t]
    # --------------------------------------------------------------------------
    if profile_type == "H钢":
        for txt in texts:
            dims = _parse_dims(txt)
            if len(dims) == 3:
                sorted_dims = sorted(dims, reverse=True)
                return f"{fmt(sorted_dims[0])}x{fmt(sorted_dims[1])}x{fmt(sorted_dims[2])}"
        print(f"  [型号警告] H钢零件 '{data.part_name}' 未能提取规格型号")
        return ""

    # --------------------------------------------------------------------------
    # 规则 10：轻轨/重轨 → P24 或 XX kg/m
    # --------------------------------------------------------------------------
    if profile_type in ("轻轨", "重轨"):
        for txt in texts:
            m = re.search(r'([pP]\d+|\d+\s*kg(?:/m)?)', txt)
            if m:
                return m.group(1).upper()
        print(f"  [型号警告] 轻轨/重轨零件 '{data.part_name}' 未能提取型号")
        return ""

    # --------------------------------------------------------------------------
    # 规则 11：兜底匹配（目标型材 + 几何分析）
    # --------------------------------------------------------------------------
    is_target = (
        profile_type in FALLBACK_TARGET_PROFILE_TYPES or
        any(km in part_name_lower or km in filename_lower for km in FALLBACK_TARGET_MATERIALS)
    )
    if is_target:
        _, min_comp, _ = cad_analyzer.get_shape_count_and_min_area_shape(
            data.geom_entities, data=data)
        if min_comp:
            nv = cad_analyzer.get_numeric_dimensions_on_component(data, min_comp, tol=15.0)
            if nv:
                nv.sort(reverse=True)
                result_str = "x".join([fmt(v) for v in nv])
                print(f"  [型材自动提取型号] 几何兜底结果: {result_str}")
                return result_str

    # 最终文本兜底：尝试从文本中找型号或尺寸
    for txt in texts:
        mn = _parse_model_no(txt)
        if mn:
            return mn
    for txt in texts:
        dims = _parse_dims(txt)
        if len(dims) == 3:
            sorted_dims = sorted(dims, reverse=True)
            return f"{fmt(sorted_dims[0])}x{fmt(sorted_dims[1])}x{fmt(sorted_dims[2])}"
        if len(dims) == 2:
            return f"{fmt(max(dims))}x{fmt(min(dims))}"

    print(f"  [型号警告] 未识别型材 '{data.part_name}' (类型: {material_type}, 子类: {profile_type})，无法提取规格型号")
    return ""
