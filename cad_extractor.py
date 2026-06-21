# cad_extractor.py
import os
import re
import sys
import math
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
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
        self.dimension_associations = {}  # 尺寸标注与几何图形实体的关联映射 (索引 -> 句柄列表)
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
    # 将常见的各种直径符号变体统一规范化为 'φ'
    clean = DIAMETER_REPLACE_RE.sub('φ', clean)
    # 统一乘号为 ×
    clean = clean.replace('*', '×').replace('x', '×').replace('X', '×')
    return clean.strip()


def get_dimension_precision_settings(entity, doc) -> tuple[int, int]:
    """
    获取标注实体的实际精度设置 (dimdec, dimzin)。
    优先从 XDATA 中提取单独覆盖的样式，如果没有则查询关联的 DimStyle。
    """
    dimdec = None
    dimzin = None
    try:
        if entity.xdata:
            acad_xdata = entity.get_xdata("ACAD")
            if acad_xdata:
                i = 0
                while i < len(acad_xdata) - 1:
                    code, val = acad_xdata[i]
                    if code == 1070:
                        if val == 271:
                            next_code, next_val = acad_xdata[i+1]
                            if next_code == 1070:
                                dimdec = int(next_val)
                                i += 1
                        elif val == 78:
                            next_code, next_val = acad_xdata[i+1]
                            if next_code == 1070:
                                dimzin = int(next_val)
                                i += 1
                    i += 1
    except Exception:
        pass

    if dimdec is None or dimzin is None:
        try:
            style_name = entity.dxf.dimstyle
            style = doc.dimstyles.get(style_name)
            if style:
                if dimdec is None:
                    dimdec = style.get_dxf_attrib("dimdec", 4)
                if dimzin is None:
                    dimzin = style.get_dxf_attrib("dimzin", 0)
        except Exception:
            pass

    if dimdec is None:
        dimdec = 4
    if dimzin is None:
        dimzin = 0
    return dimdec, dimzin


def format_dimension_measurement(meas: float, dimdec: int, dimzin: int) -> str:
    """
    根据标注的精度样式格式化测量值，模拟 AutoCAD 图面上的四舍五入与消零渲染。
    """
    # 消除浮点数极小的转换误差（如 44.49999999999999 -> 44.5）
    clean_meas = round(meas, 9)
    
    if dimdec == 0:
        val = int(clean_meas + 0.5) if clean_meas >= 0 else int(clean_meas - 0.5)
    else:
        shift = 10 ** dimdec
        val = (int(clean_meas * shift + 0.5) if clean_meas >= 0 else int(clean_meas * shift - 0.5)) / shift
        
    fmt_str = f"{val:.{dimdec}f}"
    
    if (dimzin & 8) != 0:
        if '.' in fmt_str:
            fmt_str = fmt_str.rstrip('0').rstrip('.')
            
    return fmt_str


def get_correct_dimension_data(entity, doc) -> tuple[float, str]:
    """
    获取标注实体的正确标注数据，包含测量值和经过精度样式处理后的清洗文本。
    让每个获取标注的地方都要调用这个函数，才能获取正确的标注数据。
    """
    meas = entity.get_measurement() if hasattr(entity, 'get_measurement') else 0.0
    raw_text = entity.dxf.text.strip() if hasattr(entity.dxf, 'text') else ""
    clean_text = _clean_text(raw_text)

    dimtype = entity.dxf.dimtype if hasattr(entity.dxf, 'dimtype') else 0

    # 获取实际的精度与消零样式并进行格式化
    dimdec, dimzin = get_dimension_precision_settings(entity, doc)
    meas_str = format_dimension_measurement(meas, dimdec, dimzin)

    # 将尺寸占位符 <> 替换为经过精度样式格式化后的测量值
    if '<>' in clean_text:
        clean_text = clean_text.replace('<>', meas_str)
    elif not clean_text:
        clean_text = meas_str

    # 如果是直径标注且文本中没有直径符号，自动加回直径符号
    if (dimtype & 7) == 3:
        if 'φ' not in clean_text:
            clean_text = 'φ' + clean_text

    return meas, clean_text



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
        "handle": ent.dxf.handle if hasattr(ent.dxf, 'handle') else None,
        "dxftype": dtype,
        "closed": closed,
        "bbox": ebbox,
        "segments": segments,
        "vertices": list(set(vertices)),
        "center": center,
        "radius": radius
    }


def _convert_single_dwg(filepath: str, tmp_dir: str) -> tuple:
    """
    将单个 DWG 转换为 tmp_dir 下的 DXF，返回 (原路径, dxf路径 或 None)。
    在线程池中并行调用。
    使用 odafc.convert(source, dest) 将 DWG 文件直接转为 DXF 文件。
    """
    try:
        stem = os.path.splitext(os.path.basename(filepath))[0]
        dest = os.path.join(tmp_dir, stem + ".dxf")
        # odafc.convert 将 DWG 源文件转换为指定路径的 DXF 文件
        odafc.convert(filepath, dest, version="R2010", audit=False, replace=True)
        if os.path.exists(dest):
            return filepath, dest
        else:
            raise RuntimeError("转换后 DXF 文件不存在")
    except Exception as e:
        print(f"  [转换失败] {os.path.basename(filepath)}: {e}", file=sys.stderr)
        return filepath, None


def batch_convert_to_dxf(
    filepaths: list,
    max_workers: int = 10
) -> tuple:
    """
    并行将多个 DWG 转换为 DXF，返回 ({dwg_path: dxf_path}, tmp_dir) 元组。
    转换失败的文件对应值为 None。
    调用方负责在使用完毕后清理 tmp_dir（shutil.rmtree）。
    """
    tmp_dir = tempfile.mkdtemp(prefix="cad_parallel_")
    result = {}
    print(f">>> [转换] 启动 {max_workers} 线程并行转换 {len(filepaths)} 个文件", file=sys.stderr)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_convert_single_dwg, fp, tmp_dir): fp for fp in filepaths}
        done_count = 0
        for future in as_completed(futures):
            orig, dxf = future.result()
            result[orig] = dxf
            done_count += 1
            status = "转换 ✓" if dxf else "转换 ✗"
            print(
                f"  [{status}] ({done_count}/{len(filepaths)}) {os.path.basename(orig)}",
                file=sys.stderr
            )
    ok = sum(1 for v in result.values() if v is not None)
    fail = len(filepaths) - ok
    summary = f"成功 {ok}/{len(filepaths)} 个"
    if fail:
        summary += f"，失败 {fail} 个"
    print(f">>> [转换完成] {summary}", file=sys.stderr)
    return result, tmp_dir


def get_dim_linked_handles(doc, dim, tol=1.0) -> list[str]:
    """
    通过 DIMASSOC 关联或几何点匹配，获取标注绑定的图元句柄列表。
    """
    dim_handle = dim.dxf.handle if hasattr(dim.dxf, 'handle') else None
    if not dim_handle:
        return []

    # 1. 优先采用方案 1：DIMASSOC 精准关联
    try:
        for assoc in doc.objects.query("DIMASSOC"):
            if assoc.dxf.get("330") == dim_handle:
                target_hdl = assoc.dxf.get("332")
                if target_hdl:
                    target_ent = doc.entitydb.get(target_hdl)
                    if target_ent and target_ent.dxftype() in ("LINE", "CIRCLE", "ARC", "LWPOLYLINE", "POLYLINE", "SPLINE"):
                        return [target_hdl]
    except Exception:
        pass

    # 2. 方案 2：几何点匹配兜底
    matched_handles = []
    try:
        dimtype = dim.dxf.dimtype if hasattr(dim.dxf, 'dimtype') else 0
        dimtype_sub = dimtype & 7

        pts = []
        # 区分标注类型，提取关键附着点
        if dimtype_sub in (3, 4): # 直径/半径标注
            mpoint = dim.dxf.mpoint if hasattr(dim.dxf, 'mpoint') else None
            if mpoint:
                pts = [(mpoint.x, mpoint.y)]
        else: # 线性、对齐、角度标注等
            p2 = dim.dxf.defpoint2 if hasattr(dim.dxf, 'defpoint2') else None
            p3 = dim.dxf.defpoint3 if hasattr(dim.dxf, 'defpoint3') else None
            if p2:
                pts.append((p2.x, p2.y))
            if p3:
                pts.append((p3.x, p3.y))

        if not pts:
            return []

        # 辅助函数：判断点是否在线段上
        def is_pt_on_seg(p, s, e, t):
            px, py = p[0], p[1]
            sx, sy = s[0], s[1]
            ex, ey = e[0], e[1]
            if not (min(sx, ex) - t <= px <= max(sx, ex) + t and min(sy, ey) - t <= py <= max(sy, ey) + t):
                return False
            seg_len = math.hypot(ex - sx, ey - sy)
            if seg_len < 1e-6:
                return math.hypot(px - sx, py - sy) < t
            dist = abs((ey - sy) * px - (ex - sx) * py + ex * sy - ey * sx) / seg_len
            return dist < t

        msp = doc.modelspace()
        # 遍历同布局（msp）下的所有几何实体进行匹配
        for ent in msp:
            etype = ent.dxftype()
            if etype not in ("LINE", "CIRCLE", "ARC", "LWPOLYLINE", "POLYLINE", "SPLINE"):
                continue

            if etype == "LINE":
                s = ent.dxf.start
                e = ent.dxf.end
                if len(pts) >= 2:
                    p1_on = is_pt_on_seg(pts[0], (s.x, s.y), (e.x, e.y), tol)
                    p2_on = is_pt_on_seg(pts[1], (s.x, s.y), (e.x, e.y), tol)
                    if p1_on and p2_on:
                        matched_handles.append(ent.dxf.handle)
                        break
                    elif (p1_on or p2_on) and dimtype_sub == 2: # 角度标注分别落在两条直线上
                        matched_handles.append(ent.dxf.handle)
                        if len(matched_handles) >= 2:
                            break
                elif len(pts) == 1:
                    if is_pt_on_seg(pts[0], (s.x, s.y), (e.x, e.y), tol):
                        matched_handles.append(ent.dxf.handle)
                        break

            elif etype in ("CIRCLE", "ARC"):
                cx, cy = ent.dxf.center.x, ent.dxf.center.y
                radius = ent.dxf.radius
                all_on = True
                for p in pts:
                    if abs(math.hypot(p[0] - cx, p[1] - cy) - radius) > tol:
                        all_on = False
                        break
                if all_on:
                    matched_handles.append(ent.dxf.handle)
                    break

            elif etype in ("LWPOLYLINE", "POLYLINE"):
                try:
                    points = ent.get_points() if etype == "LWPOLYLINE" else [v.dxf.location for v in ent.vertices]
                    if len(points) >= 2:
                        pts_on_count = 0
                        for p in pts:
                            on_any = False
                            for i in range(len(points) - 1):
                                s, e = points[i], points[i+1]
                                if is_pt_on_seg(p, (s[0], s[1]), (e[0], e[1]), tol):
                                    on_any = True
                                    break
                            if not on_any and ent.closed:
                                s, e = points[-1], points[0]
                                if is_pt_on_seg(p, (s[0], s[1]), (e[0], e[1]), tol):
                                    on_any = True
                            if on_any:
                                pts_on_count += 1
                        if pts_on_count == len(pts):
                            matched_handles.append(ent.dxf.handle)
                            break
                except Exception:
                    pass

            elif etype == "SPLINE":
                try:
                    cpts = ent.control_points
                    if cpts:
                        pts_on_count = 0
                        for p in pts:
                            on_any = False
                            for i in range(len(cpts) - 1):
                                s, e = cpts[i], cpts[i+1]
                                if is_pt_on_seg(p, (s.x, s.y), (e.x, e.y), tol * 3): # 宽公差
                                    on_any = True
                                    break
                            if on_any:
                                pts_on_count += 1
                        if pts_on_count == len(pts):
                            matched_handles.append(ent.dxf.handle)
                            break
                except Exception:
                    pass
    except Exception:
        pass

    return matched_handles


def extract_drawing_data(filepath: str, already_dxf: bool = False) -> DrawingRawData:
    """
    单次图纸遍历函数。
    打开图纸并遍历且仅遍历一次模型空间 msp，收集全部有用实体。

    参数:
        filepath: DWG 或 DXF 文件路径。
        already_dxf: 若为 True，表示 filepath 已是 DXF 文件，
                     直接用 ezdxf.readfile() 读取，跳过 ODA 转换步骤。
    """
    filename = os.path.basename(filepath)
    raw_data = DrawingRawData(filename)
    extracted_dim_ents = []

    # 1. 载入图纸
    if already_dxf:
        doc = ezdxf.readfile(filepath)
    else:
        doc = odafc.readfile(filepath)
    msp = doc.modelspace()

    # 2. 预先计算总包围盒用于边框过滤
    cache = bbox.Cache()
    overall = bbox.extents(msp, cache=cache)
    ox1 = oy1 = ox2 = oy2 = 0.0
    ow = oh = 0.0
    tol = 10.0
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
                meas, clean_text = get_correct_dimension_data(ent, doc)
                dimtype = ent.dxf.dimtype if hasattr(ent.dxf, 'dimtype') else 0

                dp2 = ent.dxf.defpoint2
                dp3 = ent.dxf.defpoint3
                dp2_tup = (dp2.x, dp2.y) if dp2 else (0.0, 0.0)
                dp3_tup = (dp3.x, dp3.y) if dp3 else (0.0, 0.0)
                
                # 如果定义点 dp2 和 dp3 均为 (0.0, 0.0)（例如直径或半径标注），则使用 defpoint 和 text_midpoint/defpoint4 作为坐标兜底
                if math.hypot(dp2_tup[0], dp2_tup[1]) < 0.1 and math.hypot(dp3_tup[0], dp3_tup[1]) < 0.1:
                    if ent.dxf.hasattr("defpoint"):
                        dp2_tup = (ent.dxf.defpoint.x, ent.dxf.defpoint.y)
                    if ent.dxf.hasattr("text_midpoint"):
                        dp3_tup = (ent.dxf.text_midpoint.x, ent.dxf.text_midpoint.y)
                    elif ent.dxf.hasattr("defpoint4"):
                        dp3_tup = (ent.dxf.defpoint4.x, ent.dxf.defpoint4.y)
                        
                angle = float(ent.dxf.angle) % 180 if hasattr(ent.dxf, 'angle') else 0.0

                raw_data.dimension_data.append((meas, clean_text, dimtype, dp2_tup, dp3_tup, angle))
                extracted_dim_ents.append(ent)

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

    # 4. 后处理：建立尺寸标注与几何图元之关联 mapping
    for idx, dim_ent in enumerate(extracted_dim_ents):
        handles = get_dim_linked_handles(doc, dim_ent)
        if handles:
            raw_data.dimension_associations[idx] = handles

    return raw_data
