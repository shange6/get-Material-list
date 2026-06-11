import os
import re
import math
import functools
import ezdxf
from ezdxf.addons import odafc
from ezdxf import bbox
from rich.console import Console
from rich.table import Table
from rich.live import Live

# 🌟 ODA File Converter configuration
ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")


# ─────────────────────────────────────────────────────────────────────────────
# 核心缓存上下文：DrawingContext
# 对每张图纸只做一次实体扫描，所有后续判定函数共享缓存数据
# ─────────────────────────────────────────────────────────────────────────────

class DrawingContext:
    """
    封装 ezdxf doc 实例，使用 @cached_property 实现属性的惰性加载与缓存：
    - 每个属性（文本列表、属性块、尺寸标注等）只在第一次被访问时触发扫描
    - 后续所有判定函数直接读取缓存，避免重复 query() 遍历
    """
    def __init__(self, doc, filename: str):
        self._doc = doc
        self._filename = filename
        self.filename_lower = filename.lower()

    @functools.cached_property
    def msp(self):
        return self._doc.modelspace()

    # ── 标题栏属性 ─────────────────────────────────────────────────────────────

    @functools.cached_property
    def part_name(self) -> str:
        """从 INSERT 属性中提取零件名称（只扫描一次）"""
        for ins in self.msp.query("INSERT"):
            for attr in ins.attribs:
                if attr.dxf.tag in ("名称", "零件名称"):
                    val = attr.dxf.text.strip()
                    if val:
                        return val
        return "未知"

    @functools.cached_property
    def material_and_spec(self) -> str:
        """从 INSERT 属性中提取材料/规格（只扫描一次）"""
        for ins in self.msp.query("INSERT"):
            for attr in ins.attribs:
                if attr.dxf.tag in ("材料", "规格", "备注"):
                    val = attr.dxf.text.strip()
                    if val:
                        return val
        return ""

    # ── 文本扁平化缓存 ─────────────────────────────────────────────────────────

    @functools.cached_property
    def raw_texts(self) -> list[tuple[str, str]]:
        """
        扫描所有 TEXT / MTEXT 实体，返回 [(raw, clean)] 列表（只扫描一次）
        clean 已去除 CAD 格式标记（\\f...; \\C...; 等）
        """
        results = []
        for ent in self.msp.query("TEXT MTEXT"):
            raw = ent.dxf.text if ent.dxftype() == "TEXT" else ent.text
            clean = re.sub(r'\\[a-zA-Z][^;]*;', '', raw)
            clean = clean.replace('{', '').replace('}', '').replace(r'\P', ' ').replace('\n', ' ').strip()
            results.append((raw, clean))
        return results

    @functools.cached_property
    def insert_attributes(self) -> list[tuple[str, str, str, str]]:
        """
        扫描所有 INSERT 实体的属性，返回 [(block_name, tag, raw, clean)] 列表（只扫描一次）
        """
        results = []
        for ins in self.msp.query("INSERT"):
            block_name = ins.dxf.name
            for attr in ins.attribs:
                raw = attr.dxf.text
                clean = re.sub(r'\\[a-zA-Z][^;]*;', '', raw)
                clean = clean.replace('{', '').replace('}', '').replace(r'\P', ' ').replace('\n', ' ').strip()
                results.append((block_name, attr.dxf.tag, raw, clean))
        return results

    @functools.cached_property
    def insert_block_names(self) -> list[str]:
        """所有 INSERT 实体的块名称列表（大写，用于结合件 BOM 检测）"""
        return [ins.dxf.name.upper() for ins in self.msp.query("INSERT")]

    @functools.cached_property
    def flattened_texts(self) -> list[str]:
        """
        将所有来源文本（TEXT/MTEXT 清理值、INSERT 属性清理值、材料规格）
        合并为一个扁平化小写文本列表，用于快速关键字匹配
        """
        texts = []
        # 来自 TEXT/MTEXT
        for _, clean in self.raw_texts:
            if clean:
                texts.append(clean.lower())
        # 来自 INSERT 属性
        for _, _, _, clean in self.insert_attributes:
            if clean:
                texts.append(clean.lower())
        # 材料/规格
        mat = self.material_and_spec
        if mat:
            texts.append(mat.lower())
        # 零件名称和文件名
        texts.append(self.part_name.lower())
        texts.append(self.filename_lower)
        return texts

    @functools.cached_property
    def rich_texts_for_spec(self) -> list[str]:
        """
        用于规格提取的原始文本列表（含原始值，供 parse_dimensions / parse_diameter_value 使用）
        包含：零件名称、文件名、材料规格、所有 TEXT/MTEXT 清理值、INSERT 属性清理值
        """
        texts = [self.part_name, self.filename, self.material_and_spec]
        for _, clean in self.raw_texts:
            if clean:
                texts.append(clean)
        for _, _, _, clean in self.insert_attributes:
            if clean:
                texts.append(clean)
        return [t for t in texts if t]

    @property
    def filename(self) -> str:
        return self._filename

    # ── 尺寸标注缓存 ─────────────────────────────────────────────────────────

    @functools.cached_property
    def dimension_data(self) -> list[tuple[float, float, str, int]]:
        """
        扫描所有 DIMENSION 实体，返回 [(measurement, override_val, clean_text, dimtype)] 列表
        """
        results = []
        for dim in self.msp.query("DIMENSION"):
            if not hasattr(dim, 'get_measurement'):
                continue
            try:
                meas = dim.get_measurement()
                user_text = dim.dxf.text.strip() if hasattr(dim.dxf, 'text') else ""
                # 去掉 DXF 内联格式码，但保留 <> 占位符内容
                clean_text = re.sub(r'\\{[^}]*}', '', user_text)
                clean_text = re.sub(r'%%C|%%c', '∮', clean_text)
                # <> 是实际测量值的占位符，用 meas 替换而非删除
                if '<>' in clean_text:
                    meas_str = str(int(meas)) if isinstance(meas, float) and meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')
                    clean_text = clean_text.replace('<>', meas_str)
                clean_text = clean_text.strip()
                if not clean_text:
                    clean_text = str(int(meas)) if isinstance(meas, float) and meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')
                dimtype = dim.dxf.dimtype if hasattr(dim.dxf, 'dimtype') else 0
                override_val = 0.0
                if clean_text:
                    nm = re.search(r'([0-9]+(?:\.[0-9]+)?)', clean_text)
                    if nm:
                        override_val = float(nm.group(1))
                results.append((meas, override_val, clean_text, dimtype))
            except Exception:
                pass
        return results

    # ── 几何实体缓存 ──────────────────────────────────────────────────────────

    @functools.cached_property
    def geom_entities(self):
        """
        过滤后的几何实体列表（排除标注、文字、图框线），只扫描一次
        """
        ignored_types = {"DIMENSION", "TEXT", "MTEXT", "LEADER", "HATCH", "INSERT"}
        ignored_layers = {"defpoints", "中心线", "尺寸标注", "标注层", "标注线", "文字标注", "文字", "双点划", "双点", "phantom", "双划"}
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
            if any(il in layer_name for il in ignored_layers) or "˫" in layer_name or "㻭" in layer_name:
                continue
            ext = bbox.extents([ent], cache=cache)
            if not ext.has_data:
                continue
            ex1, ey1 = ext.extmin.x, ext.extmin.y
            ex2, ey2 = ext.extmax.x, ext.extmax.y
            ew = ex2 - ex1
            eh = ey2 - ey1
            tol = 10.0
            if (abs(ex1 - ox1) < tol and abs(ex2 - ox2) < tol and ew > 0.7 * ow) or \
               (abs(ey1 - oy1) < tol and abs(ey2 - oy2) < tol and eh > 0.7 * oh):
                continue
            if ew > 0.8 * ow or eh > 0.8 * oh:
                continue
            # 过滤完全落在图纸四个外边缘（ ox1, ox2, oy1, oy2 ）上的图框碎线/边线段
            if (abs(ex1 - ox1) < tol and abs(ex2 - ox1) < tol) or \
               (abs(ex1 - ox2) < tol and abs(ex2 - ox2) < tol) or \
               (abs(ey1 - oy1) < tol and abs(ey2 - oy1) < tol) or \
               (abs(ey1 - oy2) < tol and abs(ey2 - oy2) < tol):
                continue
            entities.append(ent)
        return entities

    # ── 属性快捷访问 ──────────────────────────────────────────────────────────

    @functools.cached_property
    def has_diameter_info(self) -> bool:
        """图纸中是否包含直径信息（ф / %%c / 直径 / 直径标注）"""
        dia_pattern = re.compile(r'(?:ф|%%c|%%C|diameter|直径|∮)', re.IGNORECASE)
        dim_dia_pattern = re.compile(r'(?:ф|%%c|%%C|diameter|直径|∮|)\s*\d+', re.IGNORECASE)
        for raw, _ in self.raw_texts:
            if dia_pattern.search(raw):
                return True
        for _, _, raw, _ in self.insert_attributes:
            if dia_pattern.search(raw):
                return True
        for _, _, clean_text, dimtype in self.dimension_data:
            if dim_dia_pattern.search(clean_text):
                return True
            if (dimtype & 7) == 3:
                return True
        return False

    @functools.cached_property
    def geom_bbox(self) -> tuple[float, float, float, float] | None:
        """全部几何实体的总包围盒 (x1, y1, x2, y2)，无聚类，用于置信度参考"""
        if not self.geom_entities:
            return None
        c = bbox.Cache()
        ext = bbox.extents(self.geom_entities, cache=c)
        if not ext.has_data:
            return None
        return (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y)

    @functools.cached_property
    def linear_dims(self) -> list[dict]:
        """
        扫描所有线性 DIMENSION（dimtype 0=旋转线性, 1=对齐），已过滤：
          - 角度、直径、半径标注
          - 倒角标注（N×45°/30°/60°）
        每项字段:
          value          : 尺寸值（覆盖文本优先，否则用测量值）
          meas           : ezdxf 几何测量值（模型空间距离）
          is_horizontal  : True=水平方向，False=垂直方向
          has_global_label: 图纸中是否存在"总长"/"L=" 文字
        """
        has_label = any(
            '总长' in t or bool(re.search(r'\bl\s*=\s*\d+', t))
            for t in self.flattened_texts
        )

        results = []
        for dim in self.msp.query("DIMENSION"):
            dimtype = dim.dxf.dimtype if hasattr(dim.dxf, 'dimtype') else -1
            base_type = dimtype & 15
            # 只保留线性(0)和对齐(1)
            if base_type not in (0, 1):
                continue

            try:
                meas = dim.get_measurement() if hasattr(dim, 'get_measurement') else 0.0
            except Exception:
                meas = 0.0
            if meas <= 0:
                continue

            # 读取并清理覆盖文本
            raw_text = dim.dxf.text.strip() if hasattr(dim.dxf, 'text') else ""
            clean = re.sub(r'\\{[^}]*}|<.*?>|%%[Cc]', '', raw_text).strip()

            # ── 噪声过滤 ────────────────────────────────────────────────────
            # 倒角：N×45° / N×30° / N×60°（含 %%D 转义）
            if re.search(r'\d+(?:\.\d+)?\s*[xX]\s*(?:30|45|60)\s*(?:°|%%[Dd])', clean):
                continue
            # 半径文本 R.../r...
            if re.match(r'^[Rr]\s*\d', clean):
                continue
            # 直径文本 %%C... / ф... / ∮...
            if re.match(r'^(?:%%[Cc]|ф|∮)', clean):
                continue

            # ── 尺寸值（覆盖文本 or 测量值）──────────────────────────────
            value = meas
            if clean:
                nm = re.search(r'([0-9]+(?:\.[0-9]+)?)', clean)
                if nm:
                    parsed = float(nm.group(1))
                    # 覆盖值在 0.3~5 倍测量值之间才采用
                    if meas > 0 and 0.3 <= parsed / meas <= 5.0:
                        value = parsed

            # ── 方向判断 ────────────────────────────────────────────────────
            dim_angle = 0.0
            try:
                if hasattr(dim.dxf, 'angle'):
                    dim_angle = float(dim.dxf.angle) % 180
            except Exception:
                dim_angle = 0.0

            # 对齐标注：从两定义点的坐标差计算主方向
            if base_type == 1:
                try:
                    dp2 = dim.dxf.defpoint2
                    dp3 = dim.dxf.defpoint3
                    dx = abs(dp3.x - dp2.x)
                    dy = abs(dp3.y - dp2.y)
                    dim_angle = 0.0 if dx >= dy else 90.0
                except Exception:
                    pass

            is_h = dim_angle < 45 or dim_angle >= 135

            results.append({
                'value': value,
                'meas': meas,
                'is_horizontal': is_h,
                'has_global_label': has_label,
            })

        return results

    @functools.cached_property
    def profile_type(self) -> str:
        """判定型材的具体子类型，返回如'角钢', '槽钢', '圆管', '铜套', '销轴'等，若不是型材则返回''"""
        part_name_lower = self.part_name.lower()
        filename_lower = self.filename_lower

        # 1. 词意或关键字匹配
        type_map = [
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
        
        # 优先在零件名和文件名中寻找
        for ptype, keywords in type_map:
            if any(kw in part_name_lower or kw in filename_lower for kw in keywords):
                return ptype
                
        # 针对套类、轴类特型件做剥离识别
        if "套" in part_name_lower or "套" in filename_lower:
            if "铜" in part_name_lower or "铜" in filename_lower: 
                return "铜管"
            return "钢管"
        if "轴" in part_name_lower or "销" in part_name_lower or "轴" in filename_lower or "销" in filename_lower:
            if not ("轴承" in part_name_lower or "轴承" in filename_lower):
                return "圆钢"

        # 2. 扫描图纸文本中的关键字
        for txt in self.flattened_texts:
            for ptype, keywords in type_map:
                if any(kw in txt for kw in keywords):
                    return ptype

        # 3. 符号兜底
        for txt in self.flattened_texts:
            if '∠' in txt:
                return "角钢"
            if '[' in txt:
                return "槽钢"
            if any(s in txt for s in ('∮', 'ф', '%%c', 'ø')):
                return "圆管" if any(x in txt for x in ('x', '*', '×')) else "圆钢"

        return ""


# ─────────────────────────────────────────────────────────────────────────────
# 文件查找
# ─────────────────────────────────────────────────────────────────────────────

def find_dwg_files(directory: str) -> list[str]:
    """读取给定目录的所有 .dwg 文件"""
    if not os.path.exists(directory):
        return []
    return sorted(
        os.path.join(directory, f)
        for f in os.listdir(directory)
        if f.lower().endswith(".dwg")
    )


# ─────────────────────────────────────────────────────────────────────────────
# 分类判定函数（均消费 DrawingContext 缓存）
# ─────────────────────────────────────────────────────────────────────────────

def check_if_purchased(ctx: DrawingContext) -> bool:
    """检查零件图纸信息里面是否有外购标识"""
    purchased_keywords = ["外购", "外购件", "采购", "采购件"]
    for kw in purchased_keywords:
        if any(kw in txt for txt in ctx.flattened_texts):
            return True
    return False


def classify_assembly_or_part(ctx: DrawingContext) -> str:
    """判断是结合件还是零件"""
    assembly_keywords = ["焊接", "组件", "组合", "装配", "部件", "结合", "总装"]
    for kw in assembly_keywords:
        if any(kw in txt for txt in ctx.flattened_texts):
            return "结合件"
    # 检查是否有明细表 / BOM 块
    for name_upper in ctx.insert_block_names:
        if any(k in name_upper for k in ("明细", "BOM", "PARTSLIST", "PARTS LIST")):
            return "结合件"
    return "零件"


def extract_weight(ctx: DrawingContext) -> str:
    """从图纸的 INSERT 属性中寻找重量值"""
    weight_tags = {"重量", "单重", "自重", "质量", "weight", "weight(kg)", "重量(kg)", "单重(kg)", "kg"}
    for block_name, tag, raw, clean in ctx.insert_attributes:
        t_lower = tag.strip().lower()
        if t_lower in weight_tags or any(w in t_lower for w in ("重量", "单重", "自重", "质量", "kg")):
            val = clean.strip()
            if val and val not in ("-", "—", "_", "/", "None", "null"):
                return val
    return "-"


def extract_thickness(ctx: DrawingContext) -> float:
    """从图纸文本及块属性中提取厚度（δ 或 t）"""
    pattern = re.compile(r'(?:δ|t)\s*(?:=)?\s*([0-9]+(?:\.[0-9]+)?)', re.IGNORECASE)
    candidates = []

    print("  [图纸文本数据汇总]")
    for raw, clean in ctx.raw_texts:
        if clean:
            print(f"    [TEXT/MTEXT]: {repr(raw)} -> 清理后: {repr(clean)}")
        m = pattern.search(clean)
        if m:
            try:
                candidates.append((float(m.group(1)), clean, "TEXT/MTEXT"))
            except ValueError:
                pass

    for block_name, tag, raw, clean in ctx.insert_attributes:
        if clean:
            print(f"    [INSERT {block_name} 属性 {tag}]: {repr(raw)} -> 清理后: {repr(clean)}")
        m = pattern.search(clean)
        if m:
            try:
                candidates.append((float(m.group(1)), f"块 {block_name} 属性 {tag}: {clean}", "INSERT_ATTRIB"))
            except ValueError:
                pass

    if not candidates:
        print("  [厚度提取] 未匹配到任何包含 δ 或 t 的厚度候选值")
        return 0.0

    print(f"  [厚度提取] 匹配到以下 {len(candidates)} 个候选数值:")
    for val, src, stype in candidates:
        print(f"    - 匹配值: {val:<5} | 来源[{stype}]: {src}")

    freq: dict[float, int] = {}
    for val, _, _ in candidates:
        if val <= 100:
            freq[val] = freq.get(val, 0) + 1

    if not freq:
        print("  [厚度提取] 过滤异常大数值后，无有效厚度值")
        return 0.0

    sorted_freq = sorted(freq.items(), key=lambda x: (x[1], x[0]), reverse=True)
    chosen = sorted_freq[0][0]
    print(f"  [厚度提取比较] 统计频次为 {freq}，选择频次最高（且在合理范围）的厚度值: {chosen}")
    return chosen


def classify_part_type(ctx: DrawingContext, thickness_val: float) -> str:
    """智能判断零件类型是"板材"还是具体的型材名称（多维度特征判定）"""
    part_name = ctx.part_name
    part_name_lower = part_name.lower()
    filename_lower = ctx.filename_lower

    # 0. 特殊判定：轴类、套类
    if "套" in part_name_lower or "套" in filename_lower:
        return ctx.profile_type if ctx.profile_type else "钢管"
    if "轴" in part_name_lower or "销" in part_name_lower or "轴" in filename_lower or "销" in filename_lower:
        if not ("轴承" in part_name_lower or "轴承" in filename_lower):
            return ctx.profile_type if ctx.profile_type else "圆钢"

    # 1. 词尾主语判定
    if re.search(r'(?:板|垫|片|盖|座)\d*$', part_name_lower) or \
       re.search(r'(?:板|垫|片|盖|座)\d*$', filename_lower):
        return "板材"

    # 2. 强关键字匹配
    profile_keywords = [
        "角钢", "型钢", "槽钢", "工字钢", "扁钢", "圆钢", "钢管", "管材", "方管", "矩形管",
        "c型钢", "z型钢", "h型钢", "l型钢", "方通", "槽铁", "角铁", "型材", "i字钢", "h型",
        "槽型钢", "方钢", "圆管", "无缝钢管", "轴", "销轴"
    ]
    plate_keywords = [
        "钢板", "底板", "侧板", "连接板", "盖板", "筋板", "垫片", "垫板", "薄板",
        "弯板", "折弯板", "面板", "翼板", "腹板", "墙板", "挡板", "封板", "支撑板"
    ]
    for kw in profile_keywords:
        if kw in part_name_lower or kw in filename_lower:
            if kw == "轴" and ("轴承" in part_name_lower or "轴承" in filename_lower):
                continue
            return ctx.profile_type if ctx.profile_type else "型材"
    for kw in plate_keywords:
        if kw in part_name_lower or kw in filename_lower:
            return "板材"

    # 3. 规格文本标注匹配（从缓存读取）
    three_dim = re.compile(r'\d+\s*[xX*]\s*\d+\s*[xX*]\s*\d+')
    angle_pat = re.compile(r'(?:∠|l)\s*\d+')
    channel_pat = re.compile(r'(?:\[|槽钢)\s*\d+')
    pipe_pat = re.compile(r'(?:ф|%%c|圆管|圆钢)\s*\d+')
    length_pat = re.compile(r'\bl\s*=\s*\d+')

    for txt in ctx.flattened_texts:
        if not txt:
            continue
        if three_dim.search(txt):
            return ctx.profile_type if ctx.profile_type else "型材"
        if angle_pat.search(txt):
            return ctx.profile_type if ctx.profile_type else "型材"
        if channel_pat.search(txt):
            return ctx.profile_type if ctx.profile_type else "型材"
        if length_pat.search(txt):
            return ctx.profile_type if ctx.profile_type else "型材"
        if pipe_pat.search(txt) and ("x" in txt or "*" in txt or "×" in txt):
            return ctx.profile_type if ctx.profile_type else "型材"

    # 5. 几何外框长宽比判定（从缓存读取）
    if ctx.geom_entities:
        cache = bbox.Cache()
        ext = bbox.extents(ctx.geom_entities, cache=cache)
        if ext.has_data:
            w = ext.extmax.x - ext.extmin.x
            h = ext.extmax.y - ext.extmin.y
            aspect_ratio = max(w, h) / min(w, h) if min(w, h) > 0 else 1.0
            if aspect_ratio > 10.0 and thickness_val == 0.0:
                return ctx.profile_type if ctx.profile_type else "型材"

    # 6. 兜底
    if thickness_val > 0:
        return "板材"
    return "板材"



def get_entity_segments(ent) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Extract 2D segments (start, end) from an entity for path tracing"""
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


def check_component_closed(entities, tol=1.0) -> bool:
    """Check if the set of entities contains a closed shape (either single closed entity or a loop of segments)"""
    # 1. First check if there is any entity that is closed by definition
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
                else: # POLYLINE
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

    # 2. Gather all segments
    segments = []
    for ent in entities:
        segments.extend(get_entity_segments(ent))

    if not segments:
        return False

    # Group endpoints that are within tol distance.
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

    # Build adjacency list
    adj = {i: [] for i in range(len(unique_points))}
    for s, e in segments:
        idx_s = point_to_idx[s]
        idx_e = point_to_idx[e]
        if idx_s != idx_e:
            adj[idx_s].append(idx_e)
            adj[idx_e].append(idx_s)

    # Find cycles in the graph using DFS.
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



def point_to_segment_dist(p, s1, s2) -> float:
    """Calculate the distance from point p to line segment (s1, s2)"""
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
    """Extract vertices and segments from all entities in a component"""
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
    """Check if two components are connected (touching or intersecting)"""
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

    # 1. Check vertex-to-vertex proximity
    for pA in vA:
        for pB in vB:
            if math.hypot(pA[0] - pB[0], pA[1] - pB[1]) < tol:
                return True

    # 2. Check vertex-to-segment proximity (T-junctions/midpoint touch)
    for pA in vA:
        for s1, s2 in segsB:
            if point_to_segment_dist(pA, s1, s2) < tol:
                return True
    for pB in vB:
        for s1, s2 in segsA:
            if point_to_segment_dist(pB, s1, s2) < tol:
                return True

    return False



def get_dimensions_on_component(ctx: DrawingContext, comp, tol=5.0) -> list[str]:
    """Find all dimension text/values associated with the given component"""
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
                # <> 是实际测量值占位符，用 meas 替换而非删除，确保 "2-<>" → "2-R16"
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


def calculate_part_dimensions(ctx: DrawingContext) -> tuple[float, float, int]:
    """获取零件 of Drawing length and width, and count of graphics"""
    entities = ctx.geom_entities
    if not entities:
        return 0.0, 0.0, 0, 0.0

    cache = bbox.Cache()

    # 1. 基础聚类：根据实体之间的包围盒重叠（无 dist_tol 容差）进行初步的分组
    components = []
    for ent in entities:
        ext = bbox.extents([ent], cache=cache)
        if not ext.has_data:
            continue
        ebbox = (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y)
        merged = False
        for comp in components:
            cx1, cy1, cx2, cy2 = comp['bbox']
            # 判断重叠 (无 dist_tol 容差)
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
        return 0.0, 0.0, 0

    # 1.5 连通性合并：计算两个图形是否相连，如果相连，合并为同一个图形，图形数不变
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

    # 2. 判断一个图形是否在另一个图形内部的逻辑
    # 按照包围盒面积降序排序，保证大的图形（容器）优先在 merged_components 中注册，避免多子图顺序导致的合并遗漏
    components.sort(key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]), reverse=True)

    # 如果在内部，则这两个图形属于同一个图形，合并为同一个图形，图形数不变
    merged_components = []
    for comp in components:
        cx1, cy1, cx2, cy2 = comp['bbox']
        placed = False
        for m_comp in merged_components:
            mx1, my1, mx2, my2 = m_comp['bbox']
            
            # 因为已排序，m_comp 面积更大，只需判断较小的 comp 是否在较大的 m_comp 内部
            comp_in_m = (mx1 <= cx1 and cx2 <= mx2 and my1 <= cy1 and cy2 <= my2)
            
            if comp_in_m:
                m_comp['entities'].extend(comp['entities'])
                placed = True
                break
        if not placed:
            merged_components.append(comp)

    components = merged_components

    # Filter out non-closed components
    closed_components = [c for c in components if check_component_closed(c['entities'])]
    active_components = closed_components if closed_components else components

    # 计算最小图形的标注值（用于厚度兜底）
    min_shape_thickness_fallback = 0.0
    if active_components:
        min_comp = min(active_components, key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]))
        w_min = min_comp['bbox'][2] - min_comp['bbox'][0]
        h_min = min_comp['bbox'][3] - min_comp['bbox'][1]
        area_min = w_min * h_min
        # 放大到 30.0 容差，确保能关联到断面尺寸
        dims_min = get_dimensions_on_component(ctx, min_comp, tol=30.0)
        print(f"  [最小图形标注] 面积最小的图形: bbox={min_comp['bbox']}, 面积={area_min:.2f}, 标注值={dims_min}")
        
        numeric_dims = []
        for d in dims_min:
            # 只提取纯数字标注，排除类似 2-R16, 2-M8 等数量标注
            pure_num = re.match(r'^(\d+(?:\.\d+)?)$', d.strip())
            if pure_num:
                try:
                    val = float(pure_num.group(1))
                    if 0 < val <= 100:  # 合理厚度范围
                        numeric_dims.append(val)
                except ValueError:
                    pass
        if numeric_dims:
            min_shape_thickness_fallback = min(numeric_dims)
            print(f"  [最小图形标注] 提取到厚度计算值: {min_shape_thickness_fallback}")

    # 如果最小图形未提取到有效厚度，则在全图范围内寻找最小的纯数字合理标注
    if min_shape_thickness_fallback == 0.0:
        all_pure_nums = []
        for meas, override_val, clean_text, _ in ctx.dimension_data:
            pure_num = re.match(r'^(\d+(?:\.\d+)?)$', clean_text.strip())
            if pure_num:
                try:
                    val = float(pure_num.group(1))
                    if 0 < val <= 100:
                        all_pure_nums.append(val)
                except ValueError:
                    pass
        if all_pure_nums:
            min_shape_thickness_fallback = min(all_pure_nums)
            print(f"  [全图标注计算] 提取到全图最小合理厚度: {min_shape_thickness_fallback}")

    # 找出最大面积的几何组件作为兜底参考
    max_comp = None
    max_area = 0.0
    for comp in active_components:
        x1, y1, x2, y2 = comp['bbox']
        w = x2 - x1; h = y2 - y1
        if w * h > max_area:
            max_area = w * h
            max_comp = comp

    # 优先用标注实体在水平/垂直方向上的最大几何测量值对应的文本值，来作为最终的宽和高
    horiz_vals = []
    vert_vals = []
    for dim in ctx.msp.query("DIMENSION"):
        if not hasattr(dim, "get_measurement"):
            continue
        try:
            meas = dim.get_measurement()
            user_text = dim.dxf.text.strip() if hasattr(dim.dxf, 'text') else ""
            clean_text = re.sub(r'\\{[^}]*}', '', user_text)
            clean_text = re.sub(r'%%C|%%c', '∮', clean_text)
            if '<>' in clean_text:
                meas_str = str(int(meas)) if isinstance(meas, float) and meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')
                clean_text = clean_text.replace('<>', meas_str)
            clean_text = clean_text.strip()
            if not clean_text:
                clean_text = str(int(meas)) if isinstance(meas, float) and meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')
            
            # 过滤非纯数字的辅助标注（如 2-R16 等），只提取纯数字做宽高
            pure_num_match = re.match(r'^(\d+(?:\.\d+)?)$', clean_text)
            if not pure_num_match:
                continue
            val = float(pure_num_match.group(1))
            if val <= 0:
                continue
                
            dp2 = dim.dxf.defpoint2
            dp3 = dim.dxf.defpoint3
            dx = abs(dp2.x - dp3.x)
            dy = abs(dp2.y - dp3.y)
            
            if dx >= dy:
                horiz_vals.append((meas, val))
            else:
                vert_vals.append((meas, val))
        except Exception:
            pass

    has_override = False
    override_w, override_h = 0.0, 0.0
    if horiz_vals:
        max_h_meas, max_h_val = max(horiz_vals, key=lambda x: x[0])
        override_w = max_h_val
        has_override = True
    if vert_vals:
        max_v_meas, max_v_val = max(vert_vals, key=lambda x: x[0])
        override_h = max_v_val
        has_override = True

    if has_override:
        # 如果只获取到单方向标注，另一个方向退回到 max_comp 的几何大小
        if override_w == 0.0 and max_comp is not None:
            override_w = max_comp['bbox'][2] - max_comp['bbox'][0]
        if override_h == 0.0 and max_comp is not None:
            override_h = max_comp['bbox'][3] - max_comp['bbox'][1]
        best_w, best_h = override_w, override_h
        print(f"  [尺寸标注覆盖] 使用最大测度方向标注值: {best_w} x {best_h}")
    else:
        # 如果图纸没有任何标注，退回到 max_comp 的几何大小
        if max_comp is not None:
            best_w = max_comp['bbox'][2] - max_comp['bbox'][0]
            best_h = max_comp['bbox'][3] - max_comp['bbox'][1]

    return max(best_w, best_h), min(best_w, best_h), len(active_components), min_shape_thickness_fallback





def get_profile_specification(ctx: DrawingContext, length: float, thickness_val: float) -> str:
    """根据型材类型和模板，从图纸中提取匹配的规格/型号"""

    def fmt_num(v: float) -> str:
        return str(int(v)) if v.is_integer() else f"{v:.2f}".rstrip('0').rstrip('.')

    def parse_dimensions(text: str) -> list[float]:
        n = text.lower().replace('×', 'x').replace('*', 'x')
        m3 = re.search(r'(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)', n)
        if m3:
            return [float(m3.group(1)), float(m3.group(2)), float(m3.group(3))]
        m2 = re.search(r'(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)', n)
        if m2:
            return [float(m2.group(1)), float(m2.group(2))]
        return []

    def parse_diameter(text: str) -> float:
        n = text.lower().replace('%%c', '∮').replace('ф', '∮').replace('ø', '∮')
        m = re.search(r'∮\s*(\d+(?:\.\d+)?)', n)
        if m:
            return float(m.group(1))
        m = re.search(r'直径\s*(\d+(?:\.\d+)?)', n)
        if m:
            return float(m.group(1))
        return 0.0

    def parse_model_no(text: str) -> str:
        m = re.search(r'(\d+)\s*#', text)
        return f"{m.group(1)}#" if m else ""

    # 过滤含有 倒角, 锐角, 钝角, "°"、"%%d"、"%%D" 其中之一的文本
    texts = []
    for t in ctx.rich_texts_for_spec:
        if any(ignored in t for ignored in ("倒角", "锐角", "钝角", "°", "%%d", "%%D")):
            continue
        texts.append(t)

    part_name_lower = ctx.part_name.lower()
    filename_lower = ctx.filename_lower

    # 判定型材子类型
    profile_type = ctx.profile_type

    L = fmt_num(length)
    res = ""

    if profile_type == "不等边角钢":
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 3 and dims[0] != dims[1]:
                sorted_dims = sorted(dims, reverse=True)
                a, b = sorted_dims[0], sorted_dims[1]
                t = sorted_dims[2]  # 最小值作为厚度
                res = f"{fmt_num(a)}x{fmt_num(b)}x{fmt_num(t)}，L={L}"; break

    elif profile_type in ("圆管", "铜管", "钢管"):
        for txt in texts:
            n = txt.lower().replace('%%c', '∮').replace('ф', '∮').replace('ø', '∮').replace('×', 'x').replace('*', 'x')
            m1 = re.search(r'∮\s*([0-9]+(?:\.[0-9]+)?)\s*x\s*([0-9]+(?:\.[0-9]+)?)', n)
            m2 = re.search(r'([0-9]+(?:\.[0-9]+)?)\s*x\s*∮\s*([0-9]+(?:\.[0-9]+)?)', n)
            if m1:
                diameter = float(m1.group(1))
                thickness = float(m1.group(2))
                res = f"∮{fmt_num(diameter)}x{fmt_num(thickness)}，L={L}"; break
            elif m2:
                thickness = float(m2.group(1))
                diameter = float(m2.group(2))
                res = f"∮{fmt_num(diameter)}x{fmt_num(thickness)}，L={L}"; break
        if not res:
            for txt in texts:
                dims = parse_dimensions(txt)
                if len(dims) == 2:
                    diameter = max(dims)
                    thickness = min(dims)
                    res = f"∮{fmt_num(diameter)}x{fmt_num(thickness)}，L={L}"; break
        if not res:
            for txt in texts:
                d = parse_diameter(txt)
                if d > 0:
                    res = f"∮{fmt_num(d)}，L={L}"; break

    elif profile_type == "圆钢":
        for txt in texts:
            d = parse_diameter(txt)
            if d > 0:
                res = f"∮{fmt_num(d)}，L={L}"; break

    elif profile_type == "方管":
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 3:
                sorted_dims = sorted(dims)
                t = sorted_dims[0]
                w = (sorted_dims[1] + sorted_dims[2]) / 2
                res = f"{fmt_num(w)}x{fmt_num(t)}，L={L}"; break
            elif len(dims) == 2:
                t = min(dims)
                w = max(dims)
                res = f"{fmt_num(w)}x{fmt_num(t)}，L={L}"; break

    elif profile_type == "H钢":
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 3:
                sorted_dims = sorted(dims, reverse=True)
                a, b = sorted_dims[0], sorted_dims[1]
                t = sorted_dims[2]  # 最小值作为厚度
                res = f"{fmt_num(a)}x{fmt_num(b)}x{fmt_num(t)}，L={L}"; break

    elif profile_type == "角钢":
        model_no = next((parse_model_no(t) for t in texts if parse_model_no(t)), "")
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 3:
                sorted_dims = sorted(dims)
                t = sorted_dims[0]
                w = (sorted_dims[1] + sorted_dims[2]) / 2
                res = f"{fmt_num(w)}x{fmt_num(t)}，L={L}"; break
            elif len(dims) == 2:
                t = min(dims)
                w = max(dims)
                res = f"{fmt_num(w)}x{fmt_num(t)}，L={L}"; break
        if not res and model_no:
            res = f"{model_no}，L={L}"

    elif profile_type == "槽钢":
        model_no = next((parse_model_no(t) for t in texts if parse_model_no(t)), "")
        if not model_no:
            for txt in texts:
                m = re.search(r'\[\s*(\d+)', txt)
                if m:
                    model_no = f"{m.group(1)}#"; break
        if model_no:
            res = f"{model_no}，L={L}"

    elif profile_type == "扁钢":
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 2:
                t, w = min(dims), max(dims)
                res = f"{fmt_num(t)}x{fmt_num(w)}，L={L}"; break

    elif profile_type == "工字钢":
        model_no = next((parse_model_no(t) for t in texts if parse_model_no(t)), "")
        if model_no:
            res = f"{model_no}，L={L}"

    elif profile_type == "矩管":
        for txt in texts:
            dims = parse_dimensions(txt)
            if len(dims) == 3:
                sorted_dims = sorted(dims, reverse=True)
                a, b = sorted_dims[0], sorted_dims[1]
                t = sorted_dims[2]  # 最小值作为厚度
                res = f"{fmt_num(a)}x{fmt_num(b)}x{fmt_num(t)}，L={L}"; break

    elif profile_type in ("轻轨", "重轨"):
        for txt in texts:
            m = re.search(r'([pP]\d+|\d+\s*kg(?:/m)?)', txt)
            if m:
                res = f"{m.group(1).upper()}，L={L}"; break

    # 兜底匹配
    if not res:
        model_no = next((parse_model_no(t) for t in texts if parse_model_no(t)), "")
        if model_no:
            res = f"{model_no}，L={L}"
        else:
            for txt in texts:
                dims = parse_dimensions(txt)
                if len(dims) == 3:
                    sorted_dims = sorted(dims, reverse=True)
                    res = f"{fmt_num(sorted_dims[0])}x{fmt_num(sorted_dims[1])}x{fmt_num(sorted_dims[2])}，L={L}"; break
                elif len(dims) == 2:
                    res = f"{fmt_num(max(dims))}x{fmt_num(min(dims))}，L={L}"; break
        if not res:
            res = f"无，L={L}"

    return res


# ─────────────────────────────────────────────────────────────────────────────
# 主处理生成器
# ─────────────────────────────────────────────────────────────────────────────

def process_dwgs_generator(directory: str, filter_name: str = None):
    """生成器：遍历目录并处理所有的 dwg 文件，生成表格每一行的数据"""
    dwg_files = find_dwg_files(directory)
    if not dwg_files:
        print(f"Warning: No .dwg files found in '{directory}'")
        return

    row_idx = 1
    for idx, filepath in enumerate(dwg_files, 1):
        filename = os.path.basename(filepath)
        if filter_name and filter_name not in filename:
            continue
        print(f"\n>>> [{idx}/{len(dwg_files)}] 正在处理文件: {filename}")
        try:
            doc = odafc.readfile(filepath)
            # ── 创建上下文对象，所有后续函数共享此缓存 ──────────────────────
            ctx = DrawingContext(doc, filename)
            print(f"  [零件名称] {ctx.part_name}")
            weight_val = extract_weight(ctx)
            print(f"  [重量] {weight_val}")

            # 0. 外购判定（最优先）
            if check_if_purchased(ctx):
                print(f"  [外购记录] 文件 {filename} 是外购件，输出到表格中。")
                yield (str(row_idx), filename, ctx.part_name, "外购", "-", "-", "-", "-", weight_val, "-", "外购")
                row_idx += 1
                continue

            # 1. 结合件判定
            if classify_assembly_or_part(ctx) == "结合件":
                print(f"  [结合件记录] 文件 {filename} 是结合件，输出到表格中。")
                yield (str(row_idx), filename, ctx.part_name, "结合件", "-", "-", "-", "-", weight_val, "-", "结合件")
                row_idx += 1
                continue

            # 2. 厚度 → 类型 → 尺寸（均从共享缓存读取实体）
            thickness = extract_thickness(ctx)
            part_type = classify_part_type(ctx, thickness)
            length, width, shapes_count, min_shape_thickness_fallback = calculate_part_dimensions(ctx)

            # 如果未能取到厚度，使用最小图形的最小标注值作为厚度计算
            status_str = "正常"
            if thickness == 0.0 and min_shape_thickness_fallback > 0:
                thickness = min_shape_thickness_fallback
                status_str = "计算厚度"
                print(f"  [厚度计算] 使用最小图形标注值作为厚度: {thickness}")

            if part_type == "板材":
                thickness_str = f"{thickness:.1f}" if thickness > 0 else "未标明"
                spec_str = "-"
                length_str = f"{length:.2f}"
                width_str = f"{width:.2f}"
            else:  # 型材
                thickness_str = "-"
                spec_str = get_profile_specification(ctx, length, thickness)
                length_str = f"{length:.2f}"
                width_str = "-"

            yield (str(row_idx), filename, ctx.part_name, part_type,
                   spec_str, thickness_str, length_str, width_str, weight_val, str(shapes_count), status_str)
            row_idx += 1

        except Exception as e:
            yield (str(row_idx), filename, "解析失败", "-", "-", "-", "-", "-", "-", "-", f"错误: {str(e)}")
            row_idx += 1


# ─────────────────────────────────────────────────────────────────────────────
# 结果表格渲染
# ─────────────────────────────────────────────────────────────────────────────

def print_result_table(directory: str, filter_name: str = None):
    """绘制精美的 Rich Table 展示结果"""
    console = Console(width=155)
    table = Table(title="[CAD 图纸零件尺寸与厚度提取结果]", show_header=True, header_style="bold magenta")

    table.add_column("序号",     width=7,  justify="center")
    table.add_column("图纸文件名", width=22, justify="left")
    table.add_column("零件名称",  width=18, justify="center")
    table.add_column("材料",  width=8,  justify="center")
    table.add_column("规格/型号", width=18, justify="left")
    table.add_column("厚度", width=10, justify="right")
    table.add_column("图面长度",  width=10, justify="right")
    table.add_column("图面宽度",  width=10, justify="right")
    table.add_column("单重", width=10, justify="right")
    table.add_column("图形数", width=8, justify="center")
    table.add_column("备注", width=15, justify="left")

    with Live(table, refresh_per_second=4, console=console):
        for row in process_dwgs_generator(directory, filter_name):
            table.add_row(*row)


if __name__ == "__main__":
    target_dir = r"C:\Users\panzheng\Desktop\check_cad\1"

    if odafc.is_installed():
        print("ODAFileConverter 已成功连接！开始读取图纸...\n")
        print_result_table(target_dir)
    else:
        print("错误：ODAFileConverter 路径未正确配置，请核实路径。")