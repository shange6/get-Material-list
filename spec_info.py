# -*- coding: utf-8 -*-
"""
@File        : specification_info.py
@Description : DWG/DXF 块引用属性提取器，支持天正等中文字符编码修复
"""

import os
import re
import math
import binascii
import traceback
import ezdxf
from ezdxf.addons import odafc
from typing import Optional
import material_info
from model_info import unify_diameter_symbol, unify_thickness_symbol, extract_dimensions_from_spec, step5_extract_dimensions

# 标准BOM字段(8列基础模板)
bom_keys = [
        "seq",          # 序号
        "code",         # 物料编码
        "spec",         # 物料名称
        "count",        # 数量
        "material",     # 材料
        "unit_mass",    # 单重
        "total_mass",   # 总重
        "remark",       # 备注
        "x",            # x坐标
        "y"             # y坐标
    ]
# ==========================================
# CAD 文本清洗的正则表达式模式
# ==========================================
# 用于剥离 AutoCAD 内联格式标记的模式（如字体样式、括号包围、换行等）
_PATTERN_FORMAT = re.compile(r"\\[fFhHwWkK].*?;|[{}]|\\P")
_PATTERN_CONTROL = re.compile(r"\\[nrtb];|\\c.+?;")
_PATTERN_FAI = re.compile(r"%%[cC]")
_PATTERN_SURROGATE = re.compile(r"[\ud800-\udfff]")

# 天正双字节（GBK）与 AutoCAD Unicode（\U+）编码的解码模式
_PATTERN_M5 = re.compile(r"\\[Mm]\+5([0-9A-Fa-f]{4})")
_PATTERN_UNICODE = re.compile(r"\\U\+([0-9A-Fa-f]{4})", re.IGNORECASE)


# ==========================================
# 辅助工具函数：解码、清洗、符号统一
# ==========================================
def _replace_hex(match: re.Match) -> str:
    r"""
    辅助函数：解码自定义的十六进制字符表示。
    支持天正 \M+5 (GBK 编码) 和 AutoCAD \U+ (Unicode 编码) 格式。
    """
    try:
        hex_str = match.group(1)
        raw_bytes = binascii.unhexlify(hex_str)
        if match.group(0).lower().startswith("\\m+5"):
            return raw_bytes.decode("gbk", errors="replace")
        else:
            return chr(int(hex_str, 16))
    except Exception:
        return match.group(0)





def _clean_text(text: str) -> str:
    """
    清洗 CAD 控制字符、格式标记、代理对乱码，并规范化直径与厚度符号。
    """
    if not text or not isinstance(text, str):
        return ""
    
    # 1. 清除高低位代理乱码，防止编码抛出异常
    text = _PATTERN_SURROGATE.sub("", text)
    
    # 2. 解码特殊的 Unicode 以及 GBK/天正十六进制字符
    text = _PATTERN_UNICODE.sub(_replace_hex, text)
    text = _PATTERN_M5.sub(_replace_hex, text)
    
    # 3. 移除格式标记和控制符
    text = _PATTERN_FORMAT.sub("", text)
    text = _PATTERN_CONTROL.sub("", text)
    
    # 4. 统一直径与厚度符号
    text = unify_diameter_symbol(text, "φ")
    text = unify_thickness_symbol(text, "δ")
    
    # 5. 统一乘号为 ×
    text = text.replace('*', '×').replace('x', '×').replace('X', '×')
    
    return text.strip()


def setup_odafc() -> None:
    """
    配置 ODAFileConverter 的可执行文件路径。
    """
    ezdxf.options.set(
        "odafc-addon",
        "win_exec_path",
        r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe"
    )


def robust_open_cad(filepath: str) -> ezdxf.document.Drawing | None:
    """
    安全打开 DWG 或 DXF 图纸，返回 ezdxf Drawing 对象。
    在 Windows 上使用 ODA File Converter 插件进行 DWG 格式转换。
    """
    if not os.path.exists(filepath):
        print(f"文件不存在: {filepath}")
        return None

    # 直接处理 DXF 文件
    if filepath.lower().endswith('.dxf'):
        try:
            doc = ezdxf.readfile(filepath)
            auditor = doc.audit()
            if auditor.has_errors:
                print("DXF 文件中包含轻微错误；已尝试审计修复。")
            return doc
        except Exception as e:
            print(f"直接读取 DXF 失败: {e}")

    # 处理 DWG 文件（通过 ODA 进行转换）
    setup_odafc()
    try:
        doc = odafc.readfile(filepath)
        return doc
    except Exception as e:
        print(f"ODA 转换读取 DWG 失败: {e}")
        traceback.print_exc()
        return None


def get_parent_code(code: str) -> Optional[str]:
    """
    获取零件编码的父级部件编码。
    """
    if not code:
        return None
    match = re.search(r'[.\-/]\d+$', code)
    if match:
        return code[:match.start()]
    return None


def get_all_parent_codes(code: str) -> list[str]:
    """
    递归获取零件编码的所有父级编码。
    """
    parents = []
    current = get_parent_code(code)
    while current:
        parents.append(current)
        current = get_parent_code(current)
    return parents


def get_all_parent_counts(codes: list[str], standard_list: list[dict]) -> list[int]:
    """
    通过父级编码列表，获取每个父级所代表的装配数量（最后一个节点固定为 1）。
    """
    if not codes:
        return [1]
        
    code_to_count = {}
    for item in standard_list:
        c = item.get("code")
        if c:
            count_val = item.get("count", "1")
            if not count_val:
                count_val = "1"
            try:
                code_to_count[c] = int(float(count_val))
            except (ValueError, TypeError):
                code_to_count[c] = 1
                
    counts = []
    for i, code in enumerate(codes):
        if i == len(codes) - 1:
            counts.append(1)
        else:
            counts.append(code_to_count.get(code, 1))
            
    return counts


def get_standard_dict(item: dict) -> dict:
    """
    将提取的原始属性字典转换为标准格式字典（对齐标准 BOM 的 8 列及坐标键）。
    """
    standard_dict = {}
    i = 1
    for key in bom_keys:
        standard_dict[key] = item["attribs"].get(str(i), "")
        i += 1
    standard_dict["parent_code"] = get_parent_code(standard_dict["code"])
    standard_dict["all_parent_codes"] = get_all_parent_codes(standard_dict["code"])
    standard_dict["x"] = item["attribs"].get("x", "")
    standard_dict["y"] = item["attribs"].get("y", "")
    
    # 若单重为空，通过总重除以数量计算得出单重
    um_str = standard_dict.get("unit_mass", "").strip()
    if not um_str or um_str in ("-", "None", "null"):
        tm_str = standard_dict.get("total_mass", "").strip()
        cnt_str = standard_dict.get("count", "").strip()
        if tm_str and cnt_str:
            try:
                tm = float(tm_str)
                cnt = float(cnt_str)
                if cnt > 0:
                    val = tm / cnt
                    if val.is_integer():
                        standard_dict["unit_mass"] = str(int(val))
                    else:
                        standard_dict["unit_mass"] = f"{val:.3f}".rstrip('0').rstrip('.')
            except ValueError:
                pass
                
    return standard_dict


def get_material_name(item: dict) -> str:
    """
    根据规则获取单条记录的材料名称：
    """
    return material_info.get_material(item, material_info.MATERIAL_RULES_CONFIG)





def merge_by_code(standard_list: list[dict]) -> list[dict]:
    """
    实现 code 相同项的智能合并与去重。
    """
    processed_codes = set()
    result = []
    
    for item in standard_list:
        code = item.get("code")
        if not code:
            result.append(item.copy())
            continue
            
        if code in processed_codes:
            continue
            
        group = [x for x in standard_list if x.get("code") == code]
        processed_codes.add(code)
        
        if len(group) == 1:
            result.append(group[0].copy())
            continue
            
        # 1. 检测 spec 是否相等，如果不相等输出警告
        first_spec = group[0].get("spec", "")
        for x in group[1:]:
            if x.get("spec", "") != first_spec:
                print(f"警告：编码 {code} 对应的规格不一致：'{first_spec}' 与 '{x.get('spec', '')}'")
                
        # 2. 优先保留备注不带“借用”的 item
        non_borrowed = [x for x in group if "借用" not in (x.get("remark") or "")]
        if non_borrowed:
            retained = non_borrowed[0].copy()
        else:
            retained = group[0].copy()
            
        # 3. 数量加总：将相同编码记录的单项数量相加，以及实际数量相加（确保分别累加，不交叉相加）
        total_count = 0
        total_true_count = 0
        for x in group:
            try:
                total_count += int(float(x.get("count", 0) or 0))
            except (ValueError, TypeError):
                pass
            try:
                total_true_count += int(x.get("true_count", 0) or 0)
            except (ValueError, TypeError):
                pass
                
        retained["count"] = str(total_count)
        retained["true_count"] = total_true_count
        
        result.append(retained)
        
    return result


# ==========================================
# 主流程 6 大步骤核心函数
# ==========================================

def step1_read_cad_file(filepath: str) -> ezdxf.document.Drawing | None:
    """
    步骤一：图纸安全读取
    功能描述：安全地打开给定的 DWG/DXF 文件，在 Windows 上自动配置并使用 ODA File Converter 转换为临时 DXF 后读取，返回 Drawing 对象。
    """
    print(f"[步骤一] 开始安全读取 CAD 图纸文件: {os.path.basename(filepath)}")
    return robust_open_cad(filepath)


def step2_clean_bom_text(text: str) -> str:
    """
    步骤二：文本防乱码清洗
    功能描述：剥离图纸内联格式标记，识别并修复 GBK 与 Unicode 字节的乱码；统一直径符号为 'φ'，统一厚度符号为 'δ'。
    """
    return _clean_text(text)


def step3_structure_bom_data(drawing_data: dict) -> list[dict]:
    """
    步骤三：BOM 数据结构化与层级数量计算
    功能描述：解析模型空间块引用的清洗后属性，提取标准化字段。通过零件编码的尾缀递归求出其所有父级编码，并计算零件的实际装配总数量 (true_count)。
    """
    print("[步骤三] 开始过滤过滤非组件零件并标准化 BOM，递归计算零件实际装配数量...")
    component_code = None
    standard_list = []
    
    for i in drawing_data["inserts"]:
        # 验证该图纸组件编号唯一性
        if i["attribs"].get("N", ""):
            if component_code:
                if component_code != i["attribs"].get("N", ""):
                    raise ValueError("该图纸的组件编号不唯一，请检查")
            else:
                component_code = i["attribs"].get("N", "")

        code = i["attribs"].get("2", "")
        if component_code:
            # 只保留属于该组件的零件行
            if not code.startswith(component_code):
                continue
        else:
            continue

        spec = i["attribs"].get("3", "")
        if not spec:
            continue
            
        standard_list.append(get_standard_dict(i))

    # 层级零件总装数量乘积累加
    for item in standard_list:
        item["all_parent_counts"] = get_all_parent_counts(item["all_parent_codes"], standard_list)
        item["true_count"] = int(item["count"]) * math.prod(item["all_parent_counts"])
        
    return standard_list


def step4_classify_materials(standard_list: list[dict]) -> None:
    """
    步骤四：材料分类与判定
    功能描述：基于零件的规格名称、材质、备注等数据，按照级联匹配逻辑对每个零件计算物料分类，将分类结果保存到 true_material 字段。
    """
    print("[步骤四] 正在根据零件属性进行物料大类划分（true_material）...")
    for item in standard_list:
        item["true_material"] = get_material_name(item)





def step6_merge_items_by_code(standard_list: list[dict]) -> list[dict]:
    """
    步骤六：相同编码智能合并
    功能描述：将具有相同 code 的记录项进行合并。当规格 spec 不一致时抛出警告，合并时优先过滤清除备注带有“借用”的项，将各自项的 count 和 true_count 分别相加累加，使总数减少。
    """
    print("[步骤六] 正在根据物料编码合并去重，加总各自数量并排除借用件...")
    return merge_by_code(standard_list)


# ==========================================
# 顶层集成读取流程
# ==========================================
def extract_drawing_data_and_structure(filepath: str) -> dict | None:
    """
    图纸属性抽取顶层包装（内部调用步骤二清洗）
    """
    doc = step1_read_cad_file(filepath)
    if not doc:
        return None
        
    msp = doc.modelspace()
    data = {
        "inserts": []
    }

    for insert in msp.query("INSERT"):
        attribs = {}
        for attr in insert.attribs:
            tag = getattr(attr.dxf, 'tag', '')
            val = getattr(attr.dxf, 'text', '')
            if tag:
                # 调用步骤二：文本防乱码清洗
                attribs[tag] = step2_clean_bom_text(val)
                
        if hasattr(insert.dxf, 'insert'):
            attribs["x"] = round(insert.dxf.insert.x, 2)
            attribs["y"] = round(insert.dxf.insert.y, 2)
            
        if attribs:
            data["inserts"].append({
                "attribs": attribs,
            })

    return data


def refine_dimensions_by_material(item: dict) -> None:
    """
    根据材料分类名称，精细解构物料规格中的型号，分割为直径、边长、边宽、厚度、长度。
    """
    mat = item.get("true_material", "")
    spec = item.get("spec", "") or ""
    
    # 统一直径/厚度符号，统一乘号，以方便本地提取
    spec_clean = unify_diameter_symbol(spec, "φ")
    spec_clean = unify_thickness_symbol(spec_clean, "δ")
    spec_clean = spec_clean.replace('*', '×').replace('x', '×').replace('X', '×').strip()
    
    # 1. 方管
    if mat == "方管":
        if item.get("long_side") and not item.get("short_side"):
            item["short_side"] = item["long_side"]
            
    # 2. 角钢
    elif mat == "角钢":
        if item.get("long_side") and not item.get("short_side"):
            item["short_side"] = item["long_side"]
            
    # 3. 钢板 (钢板, 不锈钢板, 花纹板, 锰板)
    elif mat in ("钢板", "不锈钢板", "花纹板", "锰板"):
        if not item.get("thickness"):
            m = re.search(r'(\d+(?:\.[0-9]+)?)', spec_clean)
            if m:
                item["thickness"] = m.group(1)
                
    # 4. 圆钢
    elif mat == "圆钢":
        if not item.get("diameter"):
            m = re.search(r'(\d+(?:\.[0-9]+)?)', spec_clean)
            if m:
                item["diameter"] = m.group(1)
                
    # 5. 圆管 / 铜管 / 钢管
    elif mat in ("圆管", "铜管", "钢管"):
        item["long_side"] = None
        item["short_side"] = None
        
    # 6. 槽钢
    elif mat == "槽钢":
        model_str = item.get("model", "") or ""
        m = model_str.strip().lower()
        from cad_config import CHANNEL_STEEL
        h, b, d = None, None, None
        if m in CHANNEL_STEEL:
            h, b, d, _ = CHANNEL_STEEL[m]
        else:
            m_no_hash = m.replace('#', '')
            if m_no_hash in CHANNEL_STEEL:
                h, b, d, _ = CHANNEL_STEEL[m_no_hash]
            elif m_no_hash + "a" in CHANNEL_STEEL:
                h, b, d, _ = CHANNEL_STEEL[m_no_hash + "a"]
        if h is not None:
            item["long_side"] = str(h)
            item["short_side"] = str(b)
            item["thickness"] = str(d)
            
    # 7. H型钢 / H钢
    elif mat in ("H型钢", "H钢"):
        model_str = item.get("model", "") or ""
        m_key = model_str.strip().upper()
        from cad_config import H_BEAM
        if m_key in H_BEAM:
            h, b, t1, t2, _ = H_BEAM[m_key]
            item["long_side"] = str(h)
            item["short_side"] = str(b)
            item["thickness"] = str(t1)
        else:
            m = re.findall(r'(\d+(?:\.[0-9]+)?)', spec_clean)
            if len(m) >= 3:
                item["long_side"] = m[0]
                item["short_side"] = m[1]
                item["thickness"] = m[2]
                
    # 8. 工字钢
    elif mat == "工字钢":
        model_str = item.get("model", "") or ""
        m = model_str.strip().lower()
        m_key = m.replace('#', '')
        from cad_config import I_BEAM
        h, b, d = None, None, None
        if m_key in I_BEAM:
            h, b, d, _ = I_BEAM[m_key]
        elif m_key + "a" in I_BEAM:
            h, b, d, _ = I_BEAM[m_key + "a"]
        if h is not None:
            item["long_side"] = str(h)
            item["short_side"] = str(b)
            item["thickness"] = str(d)
        else:
            m = re.findall(r'(\d+(?:\.[0-9]+)?)', spec_clean)
            if len(m) >= 3:
                item["long_side"] = m[0]
                item["short_side"] = m[1]
                item["thickness"] = m[2]
                
    # 9. 矩管
    elif mat == "矩管":
        m = re.findall(r'(\d+(?:\.[0-9]+)?)', spec_clean)
        if len(m) >= 3:
            item["long_side"] = m[0]
            item["short_side"] = m[1]
            item["thickness"] = m[2]
            
    # 10. 轻轨 / 重轨
    elif mat in ("轻轨", "重轨"):
        item["long_side"] = None
        item["short_side"] = None
        item["thickness"] = None


def get_standard_list(data: dict) -> list[dict]:
    """
    顶层集成提取管道：集成步骤三、步骤四和步骤五
    """
    # 1. 调用步骤三：BOM 数据结构化
    standard_list = step3_structure_bom_data(data)
    # 2. 调用步骤四：材料大类分类判定
    step4_classify_materials(standard_list)
    # 3. 调用步骤五：规格尺寸拆解
    step5_extract_dimensions(standard_list)
    # 针对 true_material 进一步细化解析
    for item in standard_list:
        refine_dimensions_by_material(item)
    return standard_list


def save_result_to_excel(dedup_list: list[dict], output_excel_path: str):
    """
    将合并去重后的 BOM 项列表保存到 Excel 文件中。
    厚度列已合并进型号列：若型号有内容则追加 δ+厚度，否则直接用厚度值填入。
    """
    import pandas as pd
    
    # 建立字段映射
    field_mapping = {
        "seq": "序号",
        "code": "物料编码",
        "spec": "物料名称/规格",
        "count": "单数",
        "true_count": "总数",
        "material": "材料",
        "true_material": "材质分类",
        "unit_mass": "单重",
        "total_mass": "总重",
        "remark": "备注",
        "long_side": "边长",
        "short_side": "边宽",
        "diameter": "直径",
        "thickness": "厚度",
        "model": "型号",
        "length": "长度"
    }
    
    # 构造要输出的列表数据
    export_data = []
    for item in dedup_list:
        # 过滤掉材质分类为组合件和外购件的记录
        true_mat = item.get("true_material", "")
        if true_mat in ("组合件", "外购件"):
            continue

        row = {}
        for eng_key, chn_col in field_mapping.items():
            row[chn_col] = item.get(eng_key, "")

        # 处理型号列映射：
        # 如果初始型号为空（如钢管无#号等），则检测直径和厚度：
        # - 如果都有，写入 φ直径x厚度
        # - 如果只有直径，写入 φ直径
        # - 如果只有厚度，写入 厚度
        # - 如果都没有，为空 ""
        # 如果初始型号不为空，则若有厚度追加 δ+厚度
        existing_model = str(row.get("型号", "") or "").strip()
        if not existing_model:
            diameter_val = str(item.get("diameter", "") or "").strip()
            thickness_val = str(item.get("thickness", "") or "").strip()
            if diameter_val and thickness_val:
                row["型号"] = f"φ{diameter_val}×{thickness_val}"
            elif diameter_val:
                row["型号"] = f"φ{diameter_val}"
            elif thickness_val:
                row["型号"] = thickness_val
            else:
                row["型号"] = ""
        else:
            thickness_val = str(item.get("thickness", "") or "").strip()
            if thickness_val:
                row["型号"] = existing_model + "δ" + thickness_val

        export_data.append(row)
        
    if not export_data:
        # 如果过滤后没有任何数据，构造一个空DataFrame以避免 pandas 报错
        df = pd.DataFrame(columns=list(field_mapping.values()))
    else:
        df = pd.DataFrame(export_data)
        # 保持列序为映射定义的顺序
        df = df[list(field_mapping.values())]
        
    df.to_excel(output_excel_path, index=False)
    print(f"\n[BOM Excel 导出成功] 结果已保存至: {output_excel_path}")


# ==========================================
# 执行主入口
# ==========================================
if __name__ == "__main__":
    import sys
    # 强制标准输出与错误输出使用 UTF-8 编码，防止 Windows 终端下中文乱码
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
        
    dwg_file = r"C:\Users\panzheng\Desktop\check_cad\明细表.dwg"
    if len(sys.argv) > 1:
        dwg_file = sys.argv[1]
        
    output_excel = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(dwg_file), "spec_info_result.xlsx")
    
    if os.path.exists(dwg_file):
        # 执行完整的 6 步提取和合并管道：
        # 步骤 1 & 步骤 2 发生在 extract_drawing_data_and_structure
        data = extract_drawing_data_and_structure(dwg_file)
        if data:
            # 步骤 3 & 步骤 4 & 步骤 5 发生在 get_standard_list
            standard_list = get_standard_list(data)
            # 步骤 6：编码去重与加总合并
            dedup_list = step6_merge_items_by_code(standard_list)
            
            # 导出到 Excel
            save_result_to_excel(dedup_list, output_excel)
    else:
        print(f"错误：明细表 DWG 文件不存在：{dwg_file}")