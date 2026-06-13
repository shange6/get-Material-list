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
    pattern = re.compile(r'[δtT]')
    return pattern.sub(target, text)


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
    return standard_dict


def get_material_name(item: dict) -> str:
    """
    根据规则获取单条记录的材料名称：
    """
    spec = item.get("spec", "") or ""
    material = item.get("material", "") or ""
    remark = item.get("remark", "") or ""
    
    # 1. 备注判定
    if "购" in remark:
        return "外购件"
        
    # 2. 名称特征判定
    if any(k in spec for k in ["焊", "组", "结", "装", "部", "合"]):
        return "组合件"
    if "方钢" in spec:
        return "方钢"
    if any(k in spec for k in ["方管", "方通"]):
        return "方管"
    if "矩" in spec:
        return "矩管"
    if "角" in spec:
        return "角钢"
    if "槽" in spec:
        return "槽钢"
    if "扁" in spec:
        return "扁钢"
    if "工" in spec:
        return "工字钢"
    if any(k in spec for k in ["套", "管"]):
        if "铜" in material or "铜" in spec:
            return "铜管"
        else:
            return "圆管"
    if any(k in spec for k in ["圆", "轴", "销", "柱"]):
        return "圆钢"
    if any(k in spec for k in ["板", "垫", "片", "盖", "座"]):
        return "钢板"
        
    return "未知"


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
        
    # Model1 (数字#)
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


def step5_extract_dimensions(standard_list: list[dict]) -> None:
    """
    步骤五：规格尺寸精准拆分
    功能描述：遍历标准化列表中的所有零件，从其 spec 字段中通过大规则优先、切除匹配的方法，精细拆分出零件对应的长、宽、厚、直径、型号、长度等属性。
    """
    print("[步骤五] 正在从规格型号中智能剥离各维度具体数值（diameter, thickness, length, etc.）...")
    for item in standard_list:
        extract_dimensions_from_spec(item)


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
    return standard_list


# ==========================================
# 执行主入口
# ==========================================
if __name__ == "__main__":
    dwg_file = r"明细表.dwg"   # 替换为实际 DWG 文件路径
    if os.path.exists(dwg_file):
        # 执行完整的 6 步提取和合并管道：
        # 步骤 1 & 步骤 2 发生在 extract_drawing_data_and_structure
        data = extract_drawing_data_and_structure(dwg_file)
        if data:
            # 步骤 3 & 步骤 4 & 步骤 5 发生在 get_standard_list
            standard_list = get_standard_list(data)
            # 步骤 6：编码去重与加总合并
            dedup_list = step6_merge_items_by_code(standard_list)
            
            # 打印无图零件信息验证
            print("\n=== [验证输出] 无图备注对应的零件尺寸字段 ===")
            for i in dedup_list:
                print(i)
                # if "无图" in (i.get("remark") or ""):                    
                #     print(f"规格: {i['spec']:<20} | 长: {str(i['long_side']):<5} | 宽: {str(i['short_side']):<5} | 厚: {str(i['thickness']):<5} | 直径: {str(i['diameter']):<5} | 型号: {str(i['model']):<5} | 长度: {str(i['length']):<5}")