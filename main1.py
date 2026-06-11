


from ezdxf import document
from ezdxf.entities import RadialDimensionLarge
import io
import os
import math
import ezdxf
from ezdxf import bbox
from ezdxf import select
from ezdxf.math import OCS
from ezdxf.math import Vec3
from ezdxf.math import Matrix44
from ezdxf.addons import odafc
from ezdxf.addons import Importer
from print_live_table import print_live_table

def draw_flag(msp, x: float, y: float, size: int = 50, color: int = 1) -> None:
    """在指定位置画一个红色的三角形标记"""
    p1 = (x, y)          # 下顶点
    p2 = (x + size / 2 , y + size)   # 右上
    p3 = (x - size / 2, y + size)   # 左上

    poly = msp.add_lwpolyline([p1, p2, p3, p1], dxfattribs={
        "color": color,  
        "layer": "0"
    })
    poly.closed = True

def get_entity_region(entity, cache=None) -> dict:
    """
    计算entity实体自己的包围盒（区域）信息
    
    参数:
        entity: ezdxf的实体对象 (如 INSERT, LWPOLYLINE 等)
        cache: bbox.Cache() 实例 (传入以提升批量计算性能)
    返回:
        dict: 包含尺寸字符串、宽高、左下右上点及四个顶点的字典
    """
    extents = bbox.extents([entity], cache=cache)
    
    # 如果实体没有几何数据（比如空的块）
    if not extents.has_data:
        return {
            "region_str": "无法计算区域",
            "width": 0, "height": 0,
            "min_pt": None, "max_pt": None,
            "ratio": None,      # 边长之比
            "corners": []
        }
    
    min_x, min_y = extents.extmin.x, extents.extmin.y   # 提取坐标
    max_x, max_y = extents.extmax.x, extents.extmax.y   # 提取坐标

    width = max_x - min_x
    height = max_y - min_y

    return {
        "region_str": f"{width:.2f}x{height:.2f}",
        "width": width,
        "height": height,
        "min_pt": (min_x, min_y),
        "max_pt": (max_x, max_y),
        "ratio": round(width/height, 2),    # 计算边长比
        "corners": [
            (min_x, min_y), # 左下 p1
            (max_x, min_y), # 右下 p2
            (max_x, max_y), # 右上 p3
            (min_x, max_y)  # 左上 p4
        ]
    }

def _select_candidate_by_mode(candidates, mode="largest"):
    """
    根据模式从候选框中选择并返回 (min_x, min_y, max_x, max_y)
    """
    if not candidates:
        return None
        
    candidates.sort(key=lambda x: x[0])
    
    if mode == "largest":
        best_match = candidates[-1]
    elif mode == "second_largest":
        best_match = candidates[-2] if len(candidates) >= 2 else candidates[-1]
    else:
        best_match = candidates[0]
        
    return best_match[1:]


def _extract_and_classify_lines(msp, tol=1e-3):
    """
    提取模型空间中的所有 LINE 实体，并分类为水平线和垂直线
    """
    h_lines = []
    v_lines = []
    
    for line in msp.query("LINE"):
        x1, y1 = line.dxf.start.x, line.dxf.start.y
        x2, y2 = line.dxf.end.x, line.dxf.end.y
        
        if math.isclose(y1, y2, abs_tol=tol):
            h_lines.append((y1, min(x1, x2), max(x1, x2)))
        elif math.isclose(x1, x2, abs_tol=tol):
            v_lines.append((x1, min(y1, y2), max(y1, y2)))
            
    return h_lines, v_lines


def find_outer_rectangle_by_point(msp, target_x, target_y, cache, tol=1e-3, mode="largest"):
    """
    根据给定的 (x, y) 坐标，寻找包裹该坐标点的外部大矩形
    
    参数:
        msp: modelspace
        target_x, target_y: 你获取到的标记点/插入点坐标
        cache: bbox.Cache() 实例，用于加速计算
        tol: 容差，防止点刚好压在边框上时被漏判
        mode: 
            - "largest": 寻找包含该点的最大框 (全局最外层排版边框)
            - "second_largest": 寻找包含该点的第2大框 (通常是单张图纸边框)
            - "smallest": 寻找包含该点的最小框 (最紧贴着该点的局部元件框)
    返回:
        (外框左下角X, 外框左下角Y, 外框右上角X, 外框右上角Y) 或 None
    """
    candidates = []
    
    for entity in msp.query("LWPOLYLINE INSERT"):
        # 过滤掉非矩形的零碎线条
        if entity.dxftype() == 'LWPOLYLINE' and len(entity) < 4:
            continue
            
        out_extents = bbox.extents([entity], cache=cache)
        if not out_extents.has_data:
            continue
            
        out_min_x, out_min_y = out_extents.extmin.x, out_extents.extmin.y
        out_max_x, out_max_y = out_extents.extmax.x, out_extents.extmax.y
        
        # 🌟 核心判断变更：只要这一个坐标点 (target_x, target_y) 落在包围盒范围内即可！
        is_inside = (
            (out_min_x - tol) <= target_x <= (out_max_x + tol) and
            (out_min_y - tol) <= target_y <= (out_max_y + tol)
        )
        
        # 过滤掉那些面积过小的点/线，防止被误认为是框
        width = out_max_x - out_min_x
        height = out_max_y - out_min_y
        if width <= tol or height <= tol:
            continue
            
        if is_inside:
            area = width * height
            candidates.append((area, out_min_x, out_min_y, out_max_x, out_max_y))
            
    return _select_candidate_by_mode(candidates, mode)


def find_exploded_line_frame_by_point(msp, target_x, target_y, tol=1e-3, mode="largest"):
    """
    使用“角点闭合校验”寻找由独立 LINE 组成的矩形外框，完美过滤相邻图纸的干扰。
    """
    h_lines, v_lines = _extract_and_classify_lines(msp, tol)

    # 2. 射线初筛：找出在目标点 X/Y 轴投影范围内，且能挡住目标点的所有候选线
    tops = [l for l in h_lines if l[0] > target_y and (l[1] - tol) <= target_x <= (l[2] + tol)]
    bottoms = [l for l in h_lines if l[0] < target_y and (l[1] - tol) <= target_x <= (l[2] + tol)]
    rights = [l for l in v_lines if l[0] > target_x and (l[1] - tol) <= target_y <= (l[2] + tol)]
    lefts = [l for l in v_lines if l[0] < target_x and (l[1] - tol) <= target_y <= (l[2] + tol)]

    # 如果某个方向连一根挡路的线都没有，直接排除
    if not (tops and bottoms and lefts and rights):
        return None

    valid_frames = []

    # 3. 核心魔法：全组合“角点闭合验证”
    for t_y, t_minx, t_maxx in tops:
        for b_y, b_minx, b_maxx in bottoms:
            for l_x, l_miny, l_maxy in lefts:
                for r_x, r_miny, r_maxy in rights:
                    # 验证 4 个角是否都有线条覆盖（允许存在 tol 误差的悬空或交叉）
                    if (t_minx <= l_x + tol and t_maxx >= r_x - tol and
                        b_minx <= l_x + tol and b_maxx >= r_x - tol and
                        l_miny <= b_y + tol and l_maxy >= t_y - tol and
                        r_miny <= b_y + tol and r_maxy >= t_y - tol):
                        
                        area = (r_x - l_x) * (t_y - b_y)
                        valid_frames.append((area, l_x, b_y, r_x, t_y))

    return _select_candidate_by_mode(valid_frames, mode)


def find_frame_by_point(msp, target_x, target_y, cache, tol=1e-3, mode="largest"):
    """
    根据给定的 (x, y) 坐标，寻找包裹该坐标点的外部大矩形框。
    优先寻找由独立 LINE 组成的闭合外框，如果没有找到，再寻找闭合多段线（LWPOLYLINE）或图块（INSERT）的包围盒。
    """
    # 1. 优先尝试从独立直线组成的图框中寻找
    outer_rect = find_exploded_line_frame_by_point(msp, target_x, target_y, tol=tol, mode=mode)
    if outer_rect:
        return outer_rect
        
    # 2. 退而求其次，从多段线或图块包围盒寻找
    return find_outer_rectangle_by_point(msp, target_x, target_y, cache=cache, tol=tol, mode=mode)

def safe_save_cad_file(doc, output_dir: str, output_filename: str, output_suffix: str, dwg_version: str = "R2010"):
    """
    安全保存 CAD 文档，自动组装目录、文件名和后缀，并捕获写保护冲突。
    
    参数:
        doc: ezdxf 的 Drawing 文档对象（或克隆体）
        output_dir: 目标文件夹路径 (例如: "output/results")
        output_filename: 文件主名称，外部已确保不包含后缀 (例如: "part_01")
        output_suffix: 强制指定的导出格式 (例如: ".dwg" 或 "dxf")
        dwg_version: 保存为 DWG 时的 CAD 版本，默认为 "R2010"
    """
    # 1. 自动创建目标文件夹
    if output_dir and not os.path.exists(output_dir):
        try:
            os.makedirs(output_dir, exist_ok=True)
        except Exception as e:
            print(f"[Error] 无法创建文件夹 '{output_dir}': {e}")
            return False

    # 2. 规范化后缀名 (自动剔除空格、转小写，并确保以 '.' 开头)
    ext = output_suffix.strip().lower()
    if not ext.startswith('.'):
        ext = '.' + ext

    # 3. 🌟 直接拼接：完全信任外部传入的 output_filename 不带后缀
    final_filename = f"{output_filename}{ext}"
    output_path = os.path.join(output_dir, final_filename)

    # 4. 分流保存逻辑
    try:
        if ext == '.dwg':
            # 检查 ODA 转换器是否就绪
            if not odafc.is_installed():
                print("[Error] 未检测到 ODA File Converter，无法保存为 DWG 格式！")
                return False
            
            # 调用 ODA 插件导出二进制 DWG
            odafc.export_dwg(doc, output_path, version=dwg_version)
            
        elif ext == '.dxf':
            # 使用原生方法保存文本 DXF
            doc.saveas(output_path)
            
        else:
            print(f"[Error] 不支持的后缀名类型: '{ext}'，仅支持 .dwg 或 .dxf")
            return False
            
        return True

    except PermissionError:
        # 捕获文件占用冲突
        print(f"\n[Warning] 权限被拒绝: 文件 '{final_filename}' 当前正被打开。已跳过本次保存。")
        return False
    except Exception as e:
        print(f"\n[Error] 保存文件 '{final_filename}' 时发生未知错误: {e}")
        return False

def extract_region_to_new_file(
    source_doc,         # 从外部传入的原始 doc 对象 (只读，不修改)
    output_dir: str,    # 保存路径
    output_filename: str,    # 保存的新文件名
    output_suffix: str,    # 保存的格式后缀
    x1: float, 
    y1: float, 
    x2: float, 
    y2: float, 
    target_origin: tuple = None
) -> tuple:
    """
    通过“内存克隆 + 副本裁剪法”截取图纸局部，完美隔离外部源对象。
    """
    # 1. 🌟 核心魔法：使用内存流(StringIO)完美克隆整个 DXF 文档 🌟
    stream = io.StringIO()
    source_doc.write(stream)    # 将原图纸瞬间写入内存缓存区
    stream.seek(0)              # 将内存游标重置到头部
    
    doc_clone = ezdxf.read(stream)       # 从内存中读取出一个全新的独立对象
    msp_clone = doc_clone.modelspace()   # 获取克隆体的模型空间，接下来的破坏性操作都在这里进行！
    
    # 2. 筛选出我们要【保留】的实体
    window = select.Window((x1, y1), (x2, y2))
    cache = bbox.Cache() 
    
    # 注意：一定要从 msp_clone 里查找
    entities_to_keep = set(select.bbox_inside(window, msp_clone, cache=cache))
    
    # 3. 💥 暴力拆迁：逆向删除不在选区内的所有其他东西
    deleted_count = 0
    to_delete = [entity for entity in msp_clone if entity not in entities_to_keep]
    for entity in to_delete:
        entity.destroy()
        deleted_count += 1
            
    # 4. 平移剩下的实体 (可选)
    if target_origin is not None:
        target_x, target_y = target_origin
        dx = target_x - x1
        dy = target_y - y1
        transform_matrix = Matrix44.translate(dx, dy, 0)
        
        for entity in msp_clone:
            entity.transform(transform_matrix)
            
    # 5. 🌟 自动缩放视口 (Zoom Extents) 并更新边界，使打开 DXF 时不为空白 🌟
    try:
        from ezdxf import zoom, appsettings
        appsettings.update_extents(doc_clone)
        zoom.objects(msp_clone, list(msp_clone))
    except Exception as e:
        print(f"Warning: Failed to update viewport zoom extents: {e}")

    # 6. 另存为新文件 (只保存克隆体，并捕获写保护冲突)
    success = safe_save_cad_file(
        doc=doc_clone, 
        output_dir=output_dir, 
        output_filename=output_filename,
        output_suffix=output_suffix,
        dwg_version="R2010"  # 或者是你需要的其他 CAD 版本
    )
    
    # 释放内存流
    stream.close()
    
    return len(entities_to_keep), deleted_count

def get_real_point(input_dxf_file: str, spec: str):
    """在指定文件中寻找spec的位置，并返回包含区域的结果"""
    ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")
    # 获取文件后缀名并统一转为小写 (例如 '.dwg' 或 '.dxf')
    file_ext = os.path.splitext(input_dxf_file)[1].lower()
    if file_ext == '.dwg':
        # 如果是 DWG，调用 ODA 插件在后台隐式转换为 DXF 并读取
        print(f"正在通过 ODA 引擎读取 DWG 文件: {input_dxf_file} ...")
        doc = odafc.readfile(input_dxf_file)
    elif file_ext == '.dxf':
        # 如果已经是 DXF，直接极速读取
        print(f"正在读取 DXF 文件: {input_dxf_file} ...")
        doc = ezdxf.readfile(input_dxf_file)
    
    msp = doc.modelspace()
    ignore_blk_names = ["明细表"]
    find_cnt = 0

    # 💡 核心优化：初始化包围盒缓存
    cache = bbox.Cache()

    for ins in msp.query("INSERT"):
        blk_name = ins.dxf.name
        if blk_name in ignore_blk_names: 
            continue   
            
        for attr in ins.attribs:                    
            attr_tag = attr.dxf.tag.strip()
            attr_val = attr.dxf.text.strip()            
            
            # 👇 核心修复：所有的数据提取、画图、外框计算、yield，都必须严格包含在这个 if 内部！
            if spec in attr_val:
                find_cnt += 1
                
                # 1. 计算坐标
                halign = attr.dxf.halign if attr.dxf.hasattr('halign') else 0
                valign = attr.dxf.valign if attr.dxf.hasattr('valign') else 0
                
                if (halign != 0 or valign != 0) and attr.dxf.hasattr('align_point'):
                    real_x, real_y, _ = attr.dxf.align_point
                else:
                    real_x, real_y, _ = attr.dxf.insert

                outer_rect = find_frame_by_point(msp, real_x, real_y, cache, mode="largest")
                if not outer_rect:
                    print(f"Warning: Could not find any bounding frame for spec attribute: {attr_val}")
                    continue                
                width = (outer_rect[2] - outer_rect[0])
                height = (outer_rect[3] - outer_rect[1])
                ratio = width / height
                yield (
                    str(find_cnt), 
                    blk_name,                           # 块名
                    attr_tag,                           # 属性的标签名
                    attr_val,                           # 属性值文本
                    # "None",     # coord_str, 
                    str(width),                         # 边长1
                    str(height),                        # 边长2
                    str(ratio),                         # 边长比，必须符合真实图纸的比例
                    # "None",     # outer_rect
                )
                extract_region_to_new_file(
                    doc, 
                    input_dxf_file.rsplit(".", 1)[0],   # 取文件名中最后一个点左侧的全部字符串
                    attr_val.replace("/", "_"),         # 图号转换为文件名，去掉文件名不允许的字符
                    "dwg",                              # 强制保存为 dwg 格式，也可以选dxf
                    outer_rect[0],                      # 第1个点的x坐标
                    outer_rect[1],                      # 第1个点的y坐标
                    outer_rect[2],                      # 第2个点的x坐标
                    outer_rect[3],                      # 第2个点的y坐标
                    target_origin=(0,0)                 # 移动到原点
                )
                break

if __name__ == "__main__":
    # 运行函数
    print_live_table(get_real_point("1.dXF", "WGWF36DH"))
    # print_live_table(get_real_point("WQG20-50DH.28 吊钩机构.dwg", "WQG20"))