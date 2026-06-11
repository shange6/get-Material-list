# cad_extractor.py
import os
import re
import math
import ezdxf
from ezdxf.addons import odafc
from ezdxf import bbox
from cad_config import IGNORED_LAYERS, CAD_INLINE_FORMAT_RE, DIAMETER_REPLACE_RE, DIA_PATTERN

class DrawingRawData:
    """
    保存单张图纸原始提取数据的普通数据类 (DTO)。
    不包含任何复杂的业务分类和分析算法，以便于解耦。
    """
    def __init__(self, filename: str):
        self.filename = filename
        self.filename_lower = filename.lower()
        self.part_name = "未知"
        self.material_and_spec = ""
        self.raw_texts = []          # 元素为 (raw_text, clean_text)
        self.insert_attributes = []   # 元素为 (block_name, tag, raw_text, clean_text)
        self.insert_block_names = []  # 存储大写的块名称列表
        self.dimension_data = []     # 元素为 (measurement, override_val, clean_text, dimtype, dp2, dp3, angle)
        self.geom_entities = []      # 存储结构化的几何实体数据字典
        self.has_diameter_info = False

    @property
    def flattened_texts(self) -> list[str]:
        """
        生成扁平化小写文本列表，供快速关键字匹配。
        """
        texts = []
        for _, clean in self.raw_texts:
            if clean:
                texts.append(clean.lower())
        for _, _, _, clean in self.insert_attributes:
            if clean:
                texts.append(clean.lower())
        if self.material_and_spec:
            texts.append(self.material_and_spec.lower())
        texts.append(self.part_name.lower())
        texts.append(self.filename_lower)
        return texts

    @property
    def rich_texts_for_spec(self) -> list[str]:
        """
        生成包含原始大小写文本的列表，供规格抽取。
        """
        texts = [self.part_name, self.filename, self.material_and_spec]
        for _, clean in self.raw_texts:
            if clean:
                texts.append(clean)
        for _, _, _, clean in self.insert_attributes:
            if clean:
                texts.append(clean)
        return [t for t in texts if t]


def _clean_text(raw_text: str) -> str:
    """
    清洗 CAD 特殊代码标记，保留核心文字。规范化直径符号。
    """
    if not raw_text:
        return ""
    # 剥离 CAD 各种内联格式编码（如 \\fSimSun; \\C3; 等）
    clean = CAD_INLINE_FORMAT_RE.sub('', raw_text)
    clean = clean.replace('{', '').replace('}', '').replace(r'\P', ' ').replace('\n', ' ').strip()
    # 将常见的各种直径符号变体统一规范化为 '∮'
    clean = DIAMETER_REPLACE_RE.sub('∮', clean)
    return clean.strip()


def _extract_geometry_info(ent, ext) -> dict | None:
    """
    将 ezdxf 几何实体转化为纯 Python 字典描述，完全隔离对 ezdxf 实体的后续依赖。
    """
    dtype = ent.dxftype()
    closed = False
    vertices = []
    segments = []
    center = (0.0, 0.0)
    radius = 0.0

    # 获取几何实体包围盒
    ebbox = (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y)

    if dtype == "LINE":
        s = ent.dxf.start
        e = ent.dxf.end
        segments.append(((s.x, s.y), (e.x, e.y)))
        vertices.extend([(s.x, s.y), (e.x, e.y)])

    elif dtype == "ARC":
        try:
            s = ent.start_point
            e = ent.end_point
            segments.append(((s.x, s.y), (e.x, e.y)))
            vertices.extend([(s.x, s.y), (e.x, e.y)])
        except AttributeError:
            return None

    elif dtype == "LWPOLYLINE":
        try:
            pts = ent.get_points()
            if len(pts) > 1:
                for i in range(len(pts) - 1):
                    segments.append(((pts[i][0], pts[i][1]), (pts[i+1][0], pts[i+1][1])))
                if ent.closed:
                    segments.append(((pts[-1][0], pts[-1][1]), (pts[0][0], pts[0][1])))
                    closed = True
                else:
                    # 容差范围内的闭合检查
                    dx = pts[0][0] - pts[-1][0]
                    dy = pts[0][1] - pts[-1][1]
                    if math.hypot(dx, dy) < 1.0:
                        closed = True
                for p in pts:
                    vertices.append((p[0], p[1]))
        except Exception:
            return None

    elif dtype == "POLYLINE":
        try:
            pts = [v.dxf.location for v in ent.vertices]
            if len(pts) > 1:
                for i in range(len(pts) - 1):
                    segments.append(((pts[i].x, pts[i].y), (pts[i+1].x, pts[i+1].y)))
                if ent.closed:
                    segments.append(((pts[-1].x, pts[-1].y), (pts[0].x, pts[0].y)))
                    closed = True
                else:
                    dx = pts[0].x - pts[-1].x
                    dy = pts[0].y - pts[-1].y
                    if math.hypot(dx, dy) < 1.0:
                        closed = True
                for p in pts:
                    vertices.append((p.x, p.y))
        except Exception:
            return None

    elif dtype == "SPLINE":
        try:
            pts = ent.control_points
            if len(pts) >= 2:
                for i in range(len(pts) - 1):
                    segments.append(((pts[i].x, pts[i].y), (pts[i+1].x, pts[i+1].y)))
                if ent.closed:
                    segments.append(((pts[-1].x, pts[-1].y), (pts[0].x, pts[0].y)))
                    closed = True
                else:
                    dx = pts[0].x - pts[-1].x
                    dy = pts[0].y - pts[-1].y
                    if math.hypot(dx, dy) < 1.0:
                        closed = True
                for p in pts:
                    vertices.append((p.x, p.y))
        except AttributeError:
            return None

    elif dtype == "CIRCLE":
        try:
            cx, cy = ent.dxf.center.x, ent.dxf.center.y
            r = ent.dxf.radius
            closed = True
            center = (cx, cy)
            radius = r
            vertices.extend([(cx, cy), (cx+r, cy), (cx-r, cy), (cx, cy+r), (cx, cy-r)])
        except Exception:
            return None

    elif dtype == "ELLIPSE":
        try:
            cx, cy = ent.dxf.center.x, ent.dxf.center.y
            r = max(ent.dxf.major_axis.magnitude, ent.dxf.minor_axis.magnitude)
            closed = True
            center = (cx, cy)
            radius = r
            vertices.extend([(cx, cy), (cx+r, cy), (cx-r, cy), (cx, cy+r), (cx, cy-r)])
        except Exception:
            return None
    elif dtype == "INSERT":
        closed = True
        try:
            ip = ent.dxf.insert
            vertices.append((ip.x, ip.y))
        except Exception:
            pass
    else:
        return None

    return {
        "dxftype": dtype,
        "closed": closed,
        "bbox": ebbox,
        "segments": segments,
        "vertices": list(set(vertices)),
        "center": center,
        "radius": radius
    }


def extract_drawing_data(filepath: str) -> DrawingRawData:
    """
    单次图纸遍历函数。
    打开图纸并遍历且仅遍历一次模型空间 msp，收集全部有用实体。
    """
    filename = os.path.basename(filepath)
    raw_data = DrawingRawData(filename)

    # 1. 载入图纸
    doc = odafc.readfile(filepath)
    msp = doc.modelspace()

    # 2. 预先计算总包围盒用于边框过滤
    cache = bbox.Cache()
    overall = bbox.extents(msp, cache=cache)
    ox1 = oy1 = ox2 = oy2 = 0.0
    ow = oh = 0.0
    if overall.has_data:
        ox1, oy1 = overall.extmin.x, overall.extmin.y
        ox2, oy2 = overall.extmax.x, overall.extmax.y
        ow = ox2 - ox1
        oh = oy2 - oy1

    # 3. 核心单次循环
    for ent in msp:
        dtype = ent.dxftype()
        layer_name = ent.dxf.layer.lower()

        # A. 提取文本与多行文本
        if dtype in ("TEXT", "MTEXT"):
            raw = ent.dxf.text if dtype == "TEXT" else ent.text
            clean = _clean_text(raw)
            raw_data.raw_texts.append((raw, clean))
            if DIA_PATTERN.search(raw):
                raw_data.has_diameter_info = True

        # B. 提取属性块引用
        elif dtype == "INSERT":
            block_name = ent.dxf.name.upper()
            raw_data.insert_block_names.append(block_name)
            for attr in ent.attribs:
                tag = attr.dxf.tag
                raw_val = attr.dxf.text
                clean_val = _clean_text(raw_val)
                raw_data.insert_attributes.append((block_name, tag, raw_val, clean_val))
                if DIA_PATTERN.search(raw_val):
                    raw_data.has_diameter_info = True

                # 优先读取零件元数据
                if tag in ("名称", "零件名称") and clean_val and raw_data.part_name == "未知":
                    raw_data.part_name = clean_val
                elif tag in ("材料", "规格", "备注") and clean_val and not raw_data.material_and_spec:
                    raw_data.material_and_spec = clean_val
            
            # 同时将小型的 INSERT 块作为几何图形提取，以避免部分型件截面图以块的形式存在而被遗漏
            try:
                ext = bbox.extents([ent], cache=cache)
                if ext.has_data:
                    ex1, ey1 = ext.extmin.x, ext.extmin.y
                    ex2, ey2 = ext.extmax.x, ext.extmax.y
                    ew = ex2 - ex1
                    eh = ey2 - ey1
                    if ow > 0 and oh > 0:
                        is_border = (
                            (abs(ex1 - ox1) < tol and abs(ex2 - ox2) < tol and ew > 0.7 * ow) or
                            (abs(ey1 - oy1) < tol and abs(ey2 - oy2) < tol and eh > 0.7 * oh) or
                            ew > 0.8 * ow or eh > 0.8 * oh
                        )
                        if not is_border:
                            geom_dict = _extract_geometry_info(ent, ext)
                            if geom_dict:
                                raw_data.geom_entities.append(geom_dict)
            except Exception:
                pass

        # C. 提取尺寸标注
        elif dtype == "DIMENSION":
            if not hasattr(ent, 'get_measurement'):
                continue
            try:
                meas = ent.get_measurement()
                raw_text = ent.dxf.text.strip() if hasattr(ent.dxf, 'text') else ""
                clean_text = _clean_text(raw_text)

                # 将尺寸占位符 <> 替换为真实测量值
                if '<>' in clean_text:
                    meas_str = str(int(meas)) if isinstance(meas, float) and meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')
                    clean_text = clean_text.replace('<>', meas_str)
                elif not clean_text:
                    clean_text = str(int(meas)) if isinstance(meas, float) and meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')

                dimtype = ent.dxf.dimtype if hasattr(ent.dxf, 'dimtype') else 0
                dp2 = ent.dxf.defpoint2
                dp3 = ent.dxf.defpoint3
                dp2_tup = (dp2.x, dp2.y) if dp2 else (0.0, 0.0)
                dp3_tup = (dp3.x, dp3.y) if dp3 else (0.0, 0.0)
                angle = float(ent.dxf.angle) % 180 if hasattr(ent.dxf, 'angle') else 0.0

                raw_data.dimension_data.append((meas, clean_text, dimtype, dp2_tup, dp3_tup, angle))

                if (dimtype & 7) == 3 or DIA_PATTERN.search(clean_text):
                    raw_data.has_diameter_info = True
            except Exception:
                pass

        # D. 提取几何图形（过滤图层、过滤图框）
        else:
            # 过滤不需要的标注、文字等几何实体
            if dtype in ("LEADER", "HATCH"):
                continue
            # 过滤特定忽略图层
            if any(il in layer_name for il in IGNORED_LAYERS) or "˫" in layer_name or "㻭" in layer_name:
                continue

            # 包围盒检测与大型图纸外边框过滤
            try:
                ext = bbox.extents([ent], cache=cache)
            except Exception:
                continue
            if not ext.has_data:
                continue

            ex1, ey1 = ext.extmin.x, ext.extmin.y
            ex2, ey2 = ext.extmax.x, ext.extmax.y
            ew = ex2 - ex1
            eh = ey2 - ey1
            tol = 10.0

            # 过滤占据图纸大部比例的外部粗边框线段
            if ow > 0 and oh > 0:
                if (abs(ex1 - ox1) < tol and abs(ex2 - ox2) < tol and ew > 0.7 * ow) or \
                   (abs(ey1 - oy1) < tol and abs(ey2 - oy2) < tol and eh > 0.7 * oh):
                    continue
                if ew > 0.8 * ow or eh > 0.8 * oh:
                    continue
                if (abs(ex1 - ox1) < tol and abs(ex2 - ox1) < tol) or \
                   (abs(ex1 - ox2) < tol and abs(ex2 - ox2) < tol) or \
                   (abs(ey1 - oy1) < tol and abs(ey2 - oy1) < tol) or \
                   (abs(ey1 - oy2) < tol and abs(ey2 - oy2) < tol):
                    continue

            # 抽取端点与形状特征
            geom_dict = _extract_geometry_info(ent, ext)
            if geom_dict:
                raw_data.geom_entities.append(geom_dict)

    return raw_data
