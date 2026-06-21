# -*- coding: utf-8 -*-
"""
用于测试 WGWF36DH.3.12-1.dwg 和 WGWF36DH.3.14-5.dwg 的规格型号提取中间步骤的脚本。
直接使用 ODAFileConverter 读取 DWG，不预先转换为 DXF 文件。
"""

import os
import sys
import re

# 确保能正确导入当前目录下的模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ezdxf
from ezdxf.addons import odafc
import cad_extractor
import cad_analyzer
import model_info
from cad_config import SPEC_IGNORED_KEYWORDS
from cad_analyzer import ANGLE_RE

# 配置 ODA File Converter
ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def test_file(filepath):
    filename = os.path.basename(filepath)
    print("=" * 80)
    print(f" 开始分析文件: {filename}")
    print("=" * 80)
    
    if not os.path.exists(filepath):
        print(f"错误: 文件 {filepath} 不存在!")
        return

    # 1. 提取图纸原始数据 (直接通过 ODA 转换并在内存读取，不保留临时 DXF 物理文件)
    print("[步骤 1] 正在直接读取并解析 DWG 图纸原始数据...")
    data = cad_extractor.extract_drawing_data(filepath, already_dxf=False)
    
    part_name = cad_analyzer.get_part_name(data)
    initial_thickness = cad_analyzer.extract_thickness(data)
    part_type = cad_analyzer.get_material_type(data, initial_thickness)
    profile_type = cad_analyzer.get_profile_type(data)
    length = cad_analyzer.get_length(data, initial_thickness)
    width = cad_analyzer.get_width(data, initial_thickness)
    
    print(f"  - 零件名称 (part_name): {part_name}")
    print(f"  - 显式提取的板厚/厚度 (initial_thickness): {initial_thickness}")
    print(f"  - 材质大类判定 (part_type): {part_type}")
    print(f"  - 型材细化类型 (profile_type): {profile_type}")
    print(f"  - 图纸测得长度 (length): {length}")
    print(f"  - 图纸测得宽度 (width): {width}")
    print(f"  - 是否检测到直径相关信息 (has_diameter_info): {data.has_diameter_info}")
    
    print("\n[步骤 2] 分析规格提取用图纸文本 (rich_texts_for_spec):")
    texts = [t for t in data.rich_texts_for_spec if not any(ign in t for ign in SPEC_IGNORED_KEYWORDS)]
    print(f"  - 过滤后的有效提取文本列表:")
    for t in texts:
        print(f"    * '{t}'")
        
    print("\n[步骤 3] 文本匹配逻辑模拟:")
    matched_by_text = False
    for txt in texts:
        n = txt.replace('×', 'x').replace('*', 'x')
        # 匹配 ∠A 或 L/l 开头格式，如 ∠63x6、L63x6
        m_angle = re.search(r'(?:∠|[lL])\s*(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)', n)
        if m_angle:
            side = float(m_angle.group(1))
            t = float(m_angle.group(2))
            print(f"  - 匹配到 ∠/L 2D 格式: '{txt}' -> side={side}, thickness={t} -> 规格: {side}x{side}x{t}")
            matched_by_text = True
            
        # 匹配 AxBxT 尺寸
        n_low = txt.lower().replace('×', 'x').replace('*', 'x')
        m3 = re.search(r'(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)', n_low)
        if m3:
            dims = [float(m3.group(1)), float(m3.group(2)), float(m3.group(3))]
            sorted_dims = sorted(dims, reverse=True)
            print(f"  - 匹配到 AxBxT 3D 格式: '{txt}' -> dims={dims} -> 规格: {sorted_dims[0]}x{sorted_dims[1]}x{sorted_dims[2]}")
            matched_by_text = True
            
        # 匹配 AxT 尺寸
        m2 = re.search(r'(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)', n_low)
        if m2:
            # 确认不属于3D格式匹配
            if not m3:
                dims = [float(m2.group(1)), float(m2.group(2))]
                big, small = max(dims), min(dims)
                print(f"  - 匹配到 AxT 2D 格式: '{txt}' -> dims={dims} -> 规格: {big}x{big}x{small}")
                matched_by_text = True
                
        # 匹配 # 号
        m_no = re.search(r'(\d+)\s*#', txt)
        if m_no:
            print(f"  - 匹配到型号编号格式: '{txt}' -> 规格: {m_no.group(1)}#")
            matched_by_text = True
            
    if not matched_by_text:
        print("  - 文本匹配均未命中。")

    print("\n[步骤 4] 几何特征提取与几何兜底逻辑模拟:")
    shapes_count, min_comp, active_components = cad_analyzer.get_shape_count_and_min_area_shape(
        data.geom_entities, data=data)
    print(f"  - 独立闭合几何图形数量 (shapes_count): {shapes_count}")
    print(f"  - 活跃封闭图形数量: {len(active_components)}")
    for idx, c in enumerate(active_components):
        cx1, cy1, cx2, cy2 = c['bbox']
        c_area = (cx2 - cx1) * (cy2 - cy1)
        print(f"    * 封闭图形[{idx}] 包围盒: ({cx1:.2f}, {cy1:.2f}) 到 ({cx2:.2f}, {cy2:.2f}), 面积: {c_area:.2f}, 实体数量: {len(c['entities'])}")
    if min_comp:
        x1, y1, x2, y2 = min_comp['bbox']
        area = (x2 - x1) * (y2 - y1)
        print(f"  - 最小闭合图形 (min_comp) 包围盒: ({x1:.2f}, {y1:.2f}) 到 ({x2:.2f}, {y2:.2f}), 面积: {area:.2f}")
        
        # 提取端点标注
        min_comp_dims = cad_analyzer.get_numeric_dimensions_by_endpoints(data, min_comp, tol=30.0)
        print(f"  - 通过端点匹配 (tol=30.0) 关联到的纯数字尺寸标注: {min_comp_dims}")
        if min_comp_dims:
            thickness = min(min_comp_dims)
            side_vals = sorted([v for v in min_comp_dims if v != thickness], reverse=True)
            if len(side_vals) >= 2:
                side1, side2 = side_vals[0], side_vals[1]
            elif len(side_vals) == 1:
                side1 = side2 = side_vals[0]
            else:
                side1 = side2 = thickness
            print(f"  - 几何兜底计算结果: side1={side1}, side2={side2}, thickness={thickness} -> 规格: {side1}x{side2}x{thickness}")
        else:
            print("  - 端点匹配未关联到任何纯数字尺寸标注。详细比对数据如下:")
            import math
            endpoints = cad_analyzer._get_component_endpoints(min_comp, tol=1.0)
            print(f"    * min_comp 的所有端点数量: {len(endpoints)}")
            print(f"      前 10 个端点: {endpoints[:10]}")
            print(f"    * 图纸中所有的尺寸标注数量: {len(data.dimension_data)}")
            print(f"      所有尺寸标注的文本和坐标 (clean_text, dp2, dp3) 以及到最近端点的距离:")
            for idx, (meas, clean_text, dimtype, dp2, dp3, angle) in enumerate(data.dimension_data):
                min_dist_dp2 = min([math.hypot(dp2[0]-ep[0], dp2[1]-ep[1]) for ep in endpoints]) if endpoints else 999999.0
                min_dist_dp3 = min([math.hypot(dp3[0]-ep[0], dp3[1]-ep[1]) for ep in endpoints]) if endpoints else 999999.0
                print(f"      [{idx}] 文本: '{clean_text}', dp2={dp2} (距端点最近 {min_dist_dp2:.2f} mm), dp3={dp3} (距端点最近 {min_dist_dp3:.2f} mm)")
    else:
        print("  - 未检测到任何封闭的几何截面图形 (min_comp)。")

    # 4. 获取 get_cad_model 的结果
    model = model_info.get_cad_model(data, part_type, length, initial_thickness)
    print(f"\n[步骤 5] 调用 model_info.get_cad_model() 提取结果:")
    print(f"  - 提取的规格型号 (model): '{model}'")

    # 5. 计算厚度 get_thickness
    thickness_val = cad_analyzer.get_thickness(data, part_type, model)
    print(f"\n[步骤 6] 厚度解析 (get_thickness) 逻辑模拟:")
    extracted_t = cad_analyzer.extract_thickness_from_spec(model)
    print(f"  - 从规格型号中提取的厚度 (extract_thickness_from_spec): {extracted_t}")
    print(f"  - 从图纸提取的厚度 (extract_thickness): {cad_analyzer.extract_thickness(data)}")
    print(f"  - 最终获取的厚度 (thickness_val): {thickness_val}")

    # 6. cad_info.py 中的后处理逻辑模拟
    print(f"\n[步骤 7] cad_info.py 中的后处理规格及备注计算:")
    status_str = ""
    extracted_thickness = cad_analyzer.extract_thickness_from_spec(model)
    if initial_thickness == 0.0 and extracted_thickness <= 0.0 and thickness_val > 0.0:
        status_str = "计算厚度"
    
    thickness_str = str(thickness_val) if thickness_val > 0.0 else ""
    if thickness_str:
        if model:
            final_model = model
            append_text = "δ" + thickness_str
            status_str = status_str + append_text if status_str else append_text
        else:
            final_model = thickness_str
    else:
        final_model = model

    print(f"  - 最终规格型号 (final_model): '{final_model}'")
    print(f"  - 最终备注 (status_str): '{status_str}'")
    print("\n" + "=" * 80 + "\n")

if __name__ == "__main__":
    dir_path = r"C:\Users\panzheng\Desktop\check_cad\1"
    files = [
        "WGWF36DH.3.12-1.dwg",
        "WGWF36DH.3.14-5.dwg"
    ]
    for f in files:
        path = os.path.join(dir_path, f)
        test_file(path)
