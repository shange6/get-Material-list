# cad_config.py
import re

# ==============================================================================
# 1. CAD 基础清洗与提取配置 (用于 cad_extractor 提取阶段)
# ==============================================================================

# 忽略的图层名称集合，用以在几何线段提取时剔除非物理边界轮廓线
IGNORED_LAYERS = {"defpoints", "中心线", "尺寸标注", "标注层", "标注线", "文字标注", "文字", "双点划", "双点", "phantom", "双划"}

# 匹配 CAD 特殊内联格式编码的正则表达式（例如 \fSimSun; \C3; 等）
CAD_INLINE_FORMAT_RE = re.compile(r'\\[a-zA-Z][^;]*;', re.IGNORECASE)

# 匹配常见各种直径符号变体正则表达式，用于在提取阶段统一替换为标准 ∮ 符号
DIAMETER_REPLACE_RE = re.compile(r'%%c|ф|ø|φ|∅', re.IGNORECASE)

# 直径检测与包含判定正则表达式，用于触发 has_diameter_info 判定
DIA_PATTERN = re.compile(r'(?:%%c|ф|ø|φ|∅|∮|diameter|直径)', re.IGNORECASE)


# ==============================================================================
# 2. 材料类型分类配置 (用于 get_material_type & classify_part_type 识别)
# ==============================================================================

# 外购件识别属性/文本关键字
PURCHASED_KEYWORDS = ["外购", "外购件", "采购", "采购件"]

# 结合件/装配体识别属性/文本关键字
ASSEMBLY_KEYWORDS = ["焊接", "组件", "组合", "装配", "部件", "结合", "总装"]

# 型材大类判定关键字（图纸名/文件名包含即可初判为型材）
PROFILE_KEYWORDS = [
    "角钢", "角铁", "型钢", "槽钢", "工字钢", "扁钢", "圆钢", "钢管", "管材", "方管", "矩形管",
    "c型钢", "z型钢", "h型钢", "l型钢", "方通", "槽铁", "型材", "i字钢", "h型",
    "槽型钢", "方钢", "圆管", "无缝钢管", "轴", "销轴", "柱"
]

# 板材大类判定关键字（图纸名/文件名包含即可初判为板材）
PLATE_KEYWORDS = [
    "钢板", "底板", "侧板", "连接板", "盖板", "筋板", "垫片", "垫板", "薄板",
    "弯板", "折弯板", "面板", "翼板", "腹板", "墙板", "挡板", "封板", "支撑板",
    "法兰"
]

# 细化具体型材大类的映射映射关键字列表
PROFILE_TYPE_MAP = [
    ("不等边角钢", ["不等边角钢"]),
    ("圆管", ["圆管", "钢管"]),
    ("圆钢", ["圆钢"]),
    ("方管", ["方管"]),
    ("矩管", ["矩形管", "矩管", "方通"]),
    ("H钢", ["h型钢", "h钢", "h型"]),
    ("角钢", ["角钢", "角铁"]),
    ("槽钢", ["槽钢", "槽铁", "槽型钢"]),
    ("工字钢", ["工字钢", "i字钢"]),
    ("扁钢", ["扁钢"]),
    ("轻轨", ["轻轨"]),
    ("重轨", ["重轨"]),
]

# 判定为套筒类零件的特征关键字
SLEEVE_KEYWORDS = {"套"}

# 判定为铜质套筒零件的铜材质特征关键字
COPPER_KEYWORDS = {"铜"}

# 判定为轴、销、立柱类零件的特征关键字
SHAFT_KEYWORDS = ("轴", "销", "柱")

# 轴类判定中应予以拦截排斥的特例关键字
SHAFT_EXCLUDE_KEYWORDS = {"轴承"}

# 用于在 classify_part_type 中快速判定是否为型材的图纸标注规格文本匹配正则
SPEC_PATTERN_THREE_DIM = re.compile(r'\d+\s*[xX*]\s*\d+\s*[xX*]\s*\d+')
SPEC_PATTERN_ANGLE = re.compile(r'(?:∠|l)\s*\d+')
SPEC_PATTERN_CHANNEL = re.compile(r'(?:\[|槽钢)\s*\d+')
SPEC_PATTERN_PIPE = re.compile(r'(?:∮|ф|%%c|圆管|圆钢)\s*\d+')
SPEC_PATTERN_LENGTH = re.compile(r'\bl\s*=\s*\d+')

# 板材零件名或文件名的尾部识别正则模式（如以板、垫、片、盖、座等结尾）
PLATE_SUFFIX_PATTERN = re.compile(r'(?:板|垫|片|盖|座)\d*$', re.IGNORECASE)


# ==============================================================================
# 3. 规格型号解析配置 (用于 get_specification & get_profile_specification 提取)
# ==============================================================================

# 生成规格说明时需要忽略的非尺寸规格关键字文本
SPEC_IGNORED_KEYWORDS = {"倒角", "锐角", "制造", "锐角倒钝", "°", "%%d", "%%D"}

# 兜底匹配的型材目标关键字列表，用于在找不到规格型号时，作为提取最小面积图形进行型号解析的依据
FALLBACK_TARGET_MATERIALS = {
    "角钢", "角铁", "方管", "方钢", "矩形管",
    "槽钢", "h钢", "H型钢", "h型钢", "工钢", "工字钢"
}

# 兜底匹配的目标型材子类型集合。如果通过几何分析得到的 profile_type 在此集合中，则允许触发基于最小面积图形的型号解析
FALLBACK_TARGET_PROFILE_TYPES = {
    "角钢", "方管", "矩管", "槽钢", "H钢", "工字钢"
}


# ==============================================================================
# 4. 厚度计算配置 (用于 get_thickness & analyze_dimensions 提取)
# ==============================================================================

# 厚度设计值（t或δ）匹配的最高频检测上限（毫米）
MAX_THICKNESS_CANDIDATE = 100.0

# 匹配设计板厚 (如 δ=6, t=10) 的正则表达式
THICKNESS_PATTERN = re.compile(r'(?:δ|t)\s*(?:=)?\s*([0-9]+(?:\.[0-9]+)?)', re.IGNORECASE)

# 常用钢板厚度集合，用于校验非标计算厚度
COMMON_PLATE_THICKNESSES = {1, 2, 3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 30, 32, 35, 40, 45, 50, 60}


# ==============================================================================
# 5. 重量与单重判定配置 (用于 get_weight & extract_weight 提取)
# ==============================================================================

# 重量识别的属性标签名集合（全小写）
WEIGHT_TAGS = {"重量", "单重", "自重", "质量", "weight", "weight(kg)", "重量(kg)", "单重(kg)", "kg"}

# 重量识别属性标签的模糊匹配关键字
WEIGHT_SUBSTRINGS = ("重量", "单重", "自重", "质量", "kg")

# 重量解析时应过滤/忽略的无意义字符
IGNORABLE_WEIGHT_VALUES = {"-", "—", "_", "/", "None", "null"}

# 等边角钢 ∠b×b×d
EQUAL_ANGLE_STEEL = {
    # 小型支架 2#~5#
    20: ([3, 4], [0.889, 1.145]),
    25: ([3, 4], [1.124, 1.459]),
    30: ([3, 4], [1.373, 1.786]),
    40: ([3, 4, 5], [1.852, 2.422, 2.976]),
    50: ([4, 5, 6], [3.059, 3.770, 4.465]),
    # 中型厂房 6.3#~10#
    63: ([4, 5, 6, 8], [3.907, 4.822, 5.721, 7.469]),
    70: ([5, 6, 7, 8], [5.397, 6.406, 7.398, 8.373]),
    75: ([5, 6, 7, 8, 10], [5.818, 6.905, 7.976, 9.030, 11.089]),
    80: ([5, 6, 7, 8, 10], [6.211, 7.376, 8.525, 9.658, 11.874]),
    90: ([6, 7, 8, 10], [8.350, 9.656, 10.946, 13.476]),
    100: ([6, 8, 10, 12, 14], [9.366, 12.276, 15.120, 17.898, 20.611]),
    # 大型承重
    125: ([8, 10, 12, 14, 16], [15.504, 19.133, 22.696, 26.193, 29.625]),
    140: ([10, 12, 14, 16], [21.488, 25.522, 29.490, 33.393]),
    160: ([10, 12, 14, 16, 18], [24.729, 29.391, 33.987, 38.518, 43.542]),
    180: ([12, 14, 16, 18, 20], [33.159, 38.383, 43.542, 48.634, 53.661]),
    200: ([14, 16, 18, 20, 24], [42.894, 48.680, 54.401, 60.056, 71.168])
}

# 不等边角钢 ∠B×b×d
UNEQUAL_ANGLE_STEEL = {
    # 小型
    (25, 16): [3, 4],
    (32, 20): [3, 4],
    (40, 25): [3, 4, 5],
    (45, 28): [3, 4, 5],
    (50, 32): [3, 4, 5, 6],
    # 工程高频中型
    (63, 40): [4, 5, 6, 7, 8],
    (70, 45): [4, 5, 6, 7, 8],
    (75, 50): [5, 6, 7, 8, 10],
    (80, 50): [5, 6, 7, 8, 10],
    (90, 56): [5, 6, 7, 8, 10],
    (100, 63): [6, 7, 8, 10, 12],
    (110, 70): [6, 7, 8, 10, 12],
    (125, 80): [7, 8, 10, 12, 14],
    # 大型
    (140, 90): [8, 10, 12, 14, 16],
    (160, 100): [10, 12, 14, 16, 18],
    (180, 110): [10, 12, 14, 16, 18, 20],
    (200, 125): [12, 14, 16, 18, 20, 24]
}


# 国标热轧槽钢 GB/T 706-2016
# 字典key: 型号字符串，value: (高度h, 腿宽b, 腰厚d, 每米理论重量kg/m)
CHANNEL_STEEL = {
    # 小型槽钢 5# ~ 12#
    "5#":    (50, 37, 4.5, 5.438),
    "6.3#":  (63, 40, 4.8, 6.634),
    "8#":    (80, 43, 5.0, 8.045),
    "10#":   (100, 48, 5.3, 10.007),
    "12#":   (120, 53, 5.5, 12.059),

    # 中型14~20 工程最常用
    "14a":  (140, 58, 6.0, 14.535),
    "14b":  (140, 60, 8.0, 16.733),
    "16a":  (160, 63, 6.5, 17.240),
    "16b":  (160, 65, 8.5, 19.752),
    "18a":  (180, 68, 7.0, 20.174),
    "18b":  (180, 70, 9.0, 23.000),
    "20a":  (200, 73, 7.0, 22.637),
    "20b":  (200, 75, 9.0, 25.777),

    # 中大型22~30
    "22a":  (220, 77, 7.0, 24.999),
    "22b":  (220, 79, 9.0, 28.453),
    "25a":  (250, 78, 7.0, 27.410),
    "25b":  (250, 80, 9.0, 31.335),
    "25c":  (250, 82, 11.0, 35.260),
    "27a":  (270, 82, 7.5, 30.838),
    "27b":  (270, 84, 9.5, 35.077),
    "30a":  (300, 85, 7.5, 34.453),
    "30b":  (300, 87, 9.5, 39.163),
    "30c":  (300, 89, 11.5, 43.873),

    # 超大规格 32/36/40
    "32a":  (320, 88, 8.0, 38.083),
    "32b":  (320, 90, 10.0, 43.107),
    "32c":  (320, 92, 12.0, 48.131),
    "36a":  (360, 96, 9.0, 47.814),
    "36b":  (360, 98, 11.0, 53.466),
    "36c":  (360, 100, 13.0, 59.118),
    "40a":  (400, 100, 10.5, 58.928),
    "40b":  (400, 102, 12.5, 65.208),
    "40c":  (400, 104, 14.5, 71.488),
}

# H型钢国标 GB/T 11263-2017
H_BEAM = {
    # HN 窄翼缘 梁
    "HN100×50":    (100, 50, 3.2, 4.5, 6.88),
    "HN150×75":    (150, 75, 3.6, 5.0, 10.7),
    "HN200×100":   (200, 100, 5.5, 8.0, 21.7),
    "HN250×125":   (250, 125, 6.0, 9.0, 29.1),
    "HN300×150":   (300, 150, 6.5, 9.0, 37.3),
    "HN350×175":   (350, 175, 7.0, 11.0, 50.0),
    "HN400×200":   (400, 200, 8.0, 13.0, 66.0),
    "HN450×200":   (450, 200, 9.0, 14.0, 76.5),
    "HN500×200":   (500, 200, 10.0, 16.0, 89.6),
    "HN600×200":   (600, 200, 11.0, 17.0, 106),

    # HM 中翼缘 梁柱两用
    "HM150×100":   (150, 100, 6.0, 9.0, 18.5),
    "HM200×150":   (200, 150, 6.0, 9.0, 29.1),
    "HM250×175":   (250, 175, 7.0, 11.0, 40.2),
    "HM300×200":   (300, 200, 8.0, 12.0, 48.8),
    "HM350×250":   (350, 250, 9.0, 14.0, 66.1),
    "HM400×300":   (400, 300, 10.0, 16.0, 85.8),

    # HW 宽翼缘 立柱
    "HW100×100":   (100, 100, 6.0, 8.0, 17.2),
    "HW150×150":   (150, 150, 7.0, 10.0, 31.9),
    "HW200×200":   (200, 200, 8.0, 12.0, 49.9),
    "HW250×250":   (250, 250, 9.0, 14.0, 72.4),
    "HW300×300":   (300, 300, 10.0, 15.0, 94.5),
    "HW350×350":   (350, 350, 12.0, 19.0, 135),
    "HW400×400":   (400, 400, 13.0, 21.0, 172),
}

# 方管 key:"边长×壁厚", value:(外边长A mm, 壁厚t mm, 每米理论重量kg/m)
SQUARE_TUBE = {
    # 小型方管
    "20×1.2":  (20, 1.2, 0.703),
    "20×1.5":  (20, 1.5, 0.863),
    "20×2":    (20, 2.0, 1.130),
    "25×1.5":  (25, 1.5, 1.113),
    "25×2":    (25, 2.0, 1.460),
    "30×1.5":  (30, 1.5, 1.363),
    "30×2":    (30, 2.0, 1.790),
    "30×2.5":  (30, 2.5, 2.198),
    "40×2":    (40, 2.0, 2.490),
    "40×2.5":  (40, 2.5, 3.058),
    "40×3":    (40, 3.0, 3.602),
    "50×2":    (50, 2.0, 3.190),
    "50×2.5":  (50, 2.5, 3.910),
    "50×3":    (50, 3.0, 4.602),
    # 中型方管
    "60×2.5":  (60, 2.5, 4.763),
    "60×3":    (60, 3.0, 5.602),
    "80×2.5":  (80, 2.5, 6.463),
    "80×3":    (80, 3.0, 7.602),
    "80×4":    (80, 4.0, 9.796),
    "100×3":   (100, 3.0, 9.602),
    "100×4":   (100, 4.0, 12.396),
    "100×5":   (100, 5.0, 14.982),
    # 大型方管
    "120×4":   (120, 4.0, 14.996),
    "120×5":   (120, 5.0, 18.182),
    "150×4":   (150, 4.0, 18.800),
    "150×5":   (150, 5.0, 22.982),
    "200×5":   (200, 5.0, 30.982),
    "200×6":   (200, 6.0, 36.913),
}

# ====================== 钢板计算常量 ======================
# 矩形钢板系数：长m、宽m、厚mm
PLATE_COEFF = 7.85
# 扁钢/窄条钢板系数：厚mm、宽mm、长度m
FLAT_STEEL_COEFF = 0.00785
# 钢材密度 t/m³
STEEL_DENSITY = 7.85

# 钢材换算系数（方管、角钢、扁钢通用 mm/m 单位体系）
STEEL_COEFF_MM_M = 0.00785

# 圆管钢管专用换算系数
ROUND_PIPE_COEFF = 0.02466

# ====================== 钢板/扁钢换算函数 ======================
def plate_calc_LW(weight: float, thick_mm: float) -> float:
    """
    根据钢板总重量、厚度，计算 L*W 总面积（单位：平方米㎡）
    :param weight: 钢板总重量 kg
    :param thick_mm: 钢板厚度 mm
    :return: S = L × W 面积 ㎡
    """
    return weight / (thick_mm * PLATE_COEFF)


def plate_calc_weight(length_m: float, width_m: float, thick_mm: float) -> float:
    """已知长宽厚，计算钢板总重量 kg"""
    return length_m * width_m * thick_mm * PLATE_COEFF


def flat_per_m_weight(thick_mm: float, width_mm: float) -> float:
    """扁钢：计算每米理论重量 kg/m"""
    return thick_mm * width_mm * FLAT_STEEL_COEFF


def flat_calc_length(total_weight: float, thick_mm: float, width_mm: float) -> float:
    """扁钢：已知总重量求总长度 m"""
    return total_weight / (thick_mm * width_mm * FLAT_STEEL_COEFF)


# ====================== 方管换算函数 ======================
def square_tube_weight_by_length(outer_side_mm: float, thick_mm: float, length_m: float) -> float:
    """
    方管：已知尺寸+长度，计算总重量 kg
    :param outer_side_mm: 外边长 A mm
    :param thick_mm: 壁厚 t mm
    :param length_m: 长度 L m
    :return: 总重量 kg
    """
    per_m = STEEL_COEFF_MM_M * 4 * thick_mm * (outer_side_mm - thick_mm)
    return per_m * length_m

def square_tube_length_by_weight(outer_side_mm: float, thick_mm: float, total_weight_kg: float) -> float:
    """
    方管：已知尺寸+总重量，反算长度 m
    :param outer_side_mm: 外边长 A mm
    :param thick_mm: 壁厚 t mm
    :param total_weight_kg: 总重量 G kg
    :return: 对应长度 m
    """
    per_m = STEEL_COEFF_MM_M * 4 * thick_mm * (outer_side_mm - thick_mm)
    return total_weight_kg / per_m


# ====================== 圆管换算函数 ======================
def pipe_weight_by_length(out_dia_mm: float, thick_mm: float, length_m: float) -> float:
    """已知外径、壁厚、长度，计算钢管总重量(kg)"""
    per_m = ROUND_PIPE_COEFF * (out_dia_mm - thick_mm) * thick_mm
    return per_m * length_m

def pipe_length_by_weight(out_dia_mm: float, thick_mm: float, total_weight_kg: float) -> float:
    """已知外径、壁厚、总重量，反算钢管长度(m)"""
    per_m = ROUND_PIPE_COEFF * (out_dia_mm - thick_mm) * thick_mm
    return total_weight_kg / per_m


# ====================== H型钢换算函数 ======================
def hbeam_calc_weight(model: str, length_m: float) -> float:
    """
    H型钢：已知型号+长度，计算总重量 kg
    :param model: H型钢型号字符串，如 "HN400×200"
    :param length_m: 长度 米(m)
    :return: 总重量 kg
    """
    if model not in H_BEAM:
        raise KeyError(f"不存在该H型钢型号：{model}")
    # 元组第五位：每米理论重量
    _, _, _, _, per_m = H_BEAM[model]
    total_weight = per_m * length_m
    return round(total_weight, 3)


def hbeam_calc_length(model: str, total_weight_kg: float) -> float:
    """
    H型钢：已知型号+总重量，反算对应长度 m
    :param model: H型钢型号字符串
    :param total_weight_kg: 总重量 kg
    :return: 长度 米(m)
    """
    if model not in H_BEAM:
        raise KeyError(f"不存在该H型钢型号：{model}")
    _, _, _, _, per_m = H_BEAM[model]
    if per_m <= 0:
        raise ValueError("每米重量不能为0")
    length = total_weight_kg / per_m
    return round(length, 3)


# ====================== 角钢换算函数 ======================
def parse_angle_steel_dims(model: str) -> tuple[float, float, float] | None:
    """
    解析角钢型号，返回 (边1_mm, 边2_mm, 厚度_mm)。
    支持格式: "63×63×6", "63×40×6", "∠63×6", "L63×6"
    """
    if not model:
        return None
    # 统一换算乘号，剥离角钢前缀
    s = str(model).replace('*', '×').replace('x', '×').replace('X', '×').replace('∠', '').replace('L', '').replace('l', '').strip()
    parts = s.split('×')
    if len(parts) == 3:
        try:
            return float(parts[0]), float(parts[1]), float(parts[2])
        except ValueError:
            pass
    elif len(parts) == 2:
        # ∠63×6 或者是 63×6 -> 63×63×6 (等边角钢)
        try:
            side = float(parts[0])
            t = float(parts[1])
            return side, side, t
        except ValueError:
            pass
    return None


def angle_steel_per_m_weight(model: str) -> float:
    """
    计算角钢的每米理论重量 kg/m。
    优先查询等边角钢标准库，若查不到或属于不等边角钢，使用国标理论公式兜底计算。
    """
    dims = parse_angle_steel_dims(model)
    if not dims:
        return 0.0
    side1, side2, t = dims
    
    # 优先查等边角钢标准库
    if abs(side1 - side2) < 1e-3:
        side_int = int(side1) if side1.is_integer() else side1
        if side_int in EQUAL_ANGLE_STEEL:
            ts, weights = EQUAL_ANGLE_STEEL[side_int]
            if weights:
                try:
                    # 查找最接近的厚度索引（容差设为 0.2mm）
                    diffs = [abs(x - t) for x in ts]
                    min_diff = min(diffs)
                    if min_diff < 0.2:
                        idx = diffs.index(min_diff)
                        return weights[idx]
                except Exception:
                    pass
        # 等边角钢公式兜底
        return 0.00785 * t * (2 * side1 - t)
    else:
        # 不等边角钢公式
        return 0.00785 * t * (side1 + side2 - t)


def angle_steel_calc_weight(model: str, length_m: float) -> float:
    """已知角钢型号和长度，计算理论重量 kg"""
    per_m = angle_steel_per_m_weight(model)
    return round(per_m * length_m, 3)


def angle_steel_calc_length(model: str, total_weight_kg: float) -> float:
    """已知角钢型号和总重量，反算长度 m"""
    per_m = angle_steel_per_m_weight(model)
    if per_m <= 0:
        raise ValueError("角钢型号解析或理论重量计算失败，每米重量不能为0")
    return round(total_weight_kg / per_m, 3)


# ====================== 槽钢换算函数 ======================
def channel_steel_per_m_weight(model: str) -> float:
    """
    获取槽钢的每米理论重量 kg/m。
    """
    if not model:
        return 0.0
    m = model.strip().lower()
    if m in CHANNEL_STEEL:
        return CHANNEL_STEEL[m][3]
    # 兼容带 # 或不带 # 的情况
    m_no_hash = m.replace('#', '')
    if m_no_hash in CHANNEL_STEEL:
        return CHANNEL_STEEL[m_no_hash][3]
    # 兼容 "14" -> "14a"
    if m_no_hash + "a" in CHANNEL_STEEL:
        return CHANNEL_STEEL[m_no_hash + "a"][3]
        
    raise KeyError(f"标准槽钢库中未找到此槽钢型号: {model}")


def channel_steel_calc_weight(model: str, length_m: float) -> float:
    """已知槽钢型号和长度，计算总重量 kg"""
    per_m = channel_steel_per_m_weight(model)
    return round(per_m * length_m, 3)


def channel_steel_calc_length(model: str, total_weight_kg: float) -> float:
    """已知槽钢型号和总重量，反算长度 m"""
    per_m = channel_steel_per_m_weight(model)
    if per_m <= 0:
        raise ValueError("每米重量不能为0")
    return round(total_weight_kg / per_m, 3)


# ====================== 圆钢/实心轴销换算函数 ======================
def round_steel_per_m_weight(diameter_mm: float) -> float:
    """圆钢实心圆柱每米理论重量 kg/m"""
    return 0.00617 * diameter_mm * diameter_mm


def round_steel_calc_weight(diameter_mm: float, length_m: float) -> float:
    """已知直径和长度，计算理论重量 kg"""
    per_m = round_steel_per_m_weight(diameter_mm)
    return round(per_m * length_m, 3)


def round_steel_calc_length(diameter_mm: float, total_weight_kg: float) -> float:
    """已知直径和总重量，反算长度 m"""
    per_m = round_steel_per_m_weight(diameter_mm)
    if per_m <= 0:
        raise ValueError("直径不能为0")
    return round(total_weight_kg / per_m, 3)

def square_tube_weight_by_length(model: str, length_m: float) -> float:
    """
    方管：型号+长度 → 总重量 kg
    :param model: 规格字符串 "40×2.0"
    :param length_m: 长度 m
    :return: 总重量 kg
    """
    if model not in SQUARE_TUBE:
        raise KeyError(f"不存在方管规格：{model}")
    _, _, per_m = SQUARE_TUBE[model]
    total_w = per_m * length_m
    return round(total_w, 3)


def square_tube_length_by_weight(model: str, total_weight_kg: float) -> float:
    """
    方管：型号+总重量 → 对应长度 m
    """
    if model not in SQUARE_TUBE:
        raise KeyError(f"不存在方管规格：{model}")
    _, _, per_m = SQUARE_TUBE[model]
    if per_m <= 0 or total_weight_kg <= 0:
        raise ValueError("重量/单米重不能为0或负数")
    length = total_weight_kg / per_m
    return round(length, 3)


# 无查表、仅靠尺寸手动计算函数（备用）
def square_tube_calc_per_m(A_mm: float, t_mm: float) -> float:
    """输入边长、壁厚，算出每米重量"""
    return 0.00785 * 4 * t_mm * (A_mm - t_mm)


# 工字钢 GB/T 706-2016
# 键: 型号, 值: (高度h mm, 腿宽b mm, 腰厚d mm, 每米理论重量 kg/m)
I_BEAM = {
    "10":   (100, 68, 4.5, 11.261),
    "12":   (120, 74, 5.0, 13.987),
    "14":   (140, 80, 5.5, 16.890),
    "16":   (160, 88, 6.0, 20.513),
    "18":   (180, 94, 6.5, 24.143),
    "20a":  (200, 100, 7.0, 27.929),
    "20b":  (200, 102, 9.0, 31.069),
    "22a":  (220, 110, 7.5, 33.070),
    "22b":  (220, 112, 9.5, 36.524),
    "25a":  (250, 116, 8.0, 38.105),
    "25b":  (250, 118, 10.0, 42.030),
    "28a":  (280, 122, 8.5, 43.492),
    "28b":  (280, 124, 10.5, 47.888),
    "32a":  (320, 130, 9.5, 52.717),
    "32b":  (320, 132, 11.5, 57.741),
    "32c":  (320, 134, 13.5, 62.765),
    "36a":  (360, 136, 10.0, 60.037),
    "36b":  (360, 138, 12.0, 65.689),
    "36c":  (360, 140, 14.0, 71.341),
    "40a":  (400, 142, 10.5, 67.598),
    "40b":  (400, 144, 12.5, 73.878),
    "40c":  (400, 146, 14.5, 80.158)
}

# 钢轨理论重量 (kg/m)
RAIL_STEEL = {
    "P9": 8.94,
    "P12": 12.2,
    "P15": 15.2,
    "P18": 18.06,
    "P22": 22.3,
    "P24": 24.46,
    "P30": 30.1,
    "P38": 38.733,
    "P43": 44.653,
    "P50": 51.514,
    "P60": 60.64
}


def ibeam_calc_weight(model: str, length_m: float) -> float:
    """工字钢：型号+长度 → 总重量 kg"""
    m = str(model).strip().lower().replace('#', '')
    if m not in I_BEAM:
        if m + "a" in I_BEAM:
            m = m + "a"
        else:
            raise KeyError(f"不存在工字钢规格：{model}")
    _, _, _, per_m = I_BEAM[m]
    return round(per_m * length_m, 3)


def ibeam_calc_length(model: str, total_weight_kg: float) -> float:
    """工字钢：型号+总重量 → 长度 m"""
    m = str(model).strip().lower().replace('#', '')
    if m not in I_BEAM:
        if m + "a" in I_BEAM:
            m = m + "a"
        else:
            raise KeyError(f"不存在工字钢规格：{model}")
    _, _, _, per_m = I_BEAM[m]
    if per_m <= 0:
        raise ValueError("每米重量不能为0")
    return round(total_weight_kg / per_m, 3)


def rail_calc_weight(model: str, length_m: float) -> float:
    """钢轨：型号+长度 → 总重量 kg"""
    m = str(model).strip().upper()
    if m not in RAIL_STEEL:
        # 兼容 P24 或者是 24kg/m 这种写法
        # 如果是 24kg/m，尝试提取数字 24 并匹配 P24
        match = re.search(r'(\d+)', m)
        if match:
            key = f"P{match.group(1)}"
            if key in RAIL_STEEL:
                m = key
        if m not in RAIL_STEEL:
            raise KeyError(f"不存在钢轨规格：{model}")
    per_m = RAIL_STEEL[m]
    return round(per_m * length_m, 3)


def rail_calc_length(model: str, total_weight_kg: float) -> float:
    """钢轨：型号+总重量 → 长度 m"""
    m = str(model).strip().upper()
    if m not in RAIL_STEEL:
        match = re.search(r'(\d+)', m)
        if match:
            key = f"P{match.group(1)}"
            if key in RAIL_STEEL:
                m = key
        if m not in RAIL_STEEL:
            raise KeyError(f"不存在钢轨规格：{model}")
    per_m = RAIL_STEEL[m]
    if per_m <= 0:
        raise ValueError("每米重量不能为0")
    return round(total_weight_kg / per_m, 3)