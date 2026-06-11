import ezdxf
from ezdxf.addons import odafc
import traceback
import os

# 配置 ODA 转换器路径（在主入口已配置，这里可重复设置作为保险）
def setup_odafc():
    ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def robust_open_cad(filepath: str, max_retries=2):
    """
    安全打开 DWG/DXF 文件，返回 ezdxf.Drawing 对象，失败返回 None。
    支持：直接读取 DXF → ODA 转换 DWG → 尝试修复。
    """
    if not os.path.exists(filepath):
        print(f"文件不存在: {filepath}")
        return None

    # 1. 若已经是 DXF，尝试直接读取
    if filepath.lower().endswith('.dxf'):
        try:
            doc = ezdxf.readfile(filepath)
            # 尝试 audit 修复小问题
            auditor = doc.audit()
            if auditor.has_errors:
                print(f"DXF 存在错误，已尝试修复")
            return doc
        except Exception as e:
            print(f"直接读取 DXF 失败: {e}")

    # 2. 使用 ODA 转换读取 DWG（会自动生成临时 DXF）
    setup_odafc()
    try:
        # odafc.readfile 内部调用转换器并返回 Drawing 对象
        doc = odafc.readfile(filepath)
        # 可选：保存转换后的临时文件用于调试
        # print(f"临时 DXF 保存在: {doc._tempfile}")  # 内部属性，谨慎使用
        return doc
    except Exception as e:
        print(f"ODA 转换读取失败: {e}")
        traceback.print_exc()
        return None

def extract_drawing_data(filepath):
    """
    提取 DWG/DXF 文件中所有块定义的内容，不提取模型空间实体。
    返回结构：
    {
        "filename": "xxx.dwg",
        "blocks": [
            {
                "name": "块名",
                "entities": [
                    {"type": "LINE", "layer": "0"},
                    ...
                ]
            },
            ...
        ]
    }
    """
    doc = robust_open_cad(filepath)
    if not doc:
        return None

    data = {
        "filename": os.path.basename(filepath),
        "blocks": []
    }

    # 遍历所有块定义（包括模型空间本身，但模型空间也是一个特殊的块，我们通常排除它）
    for block in doc.blocks:
        # 跳过模型空间块（名称 "*Model_Space"）和图纸空间块（"*Paper_Space"）
        if block.name.startswith('*'):
            continue

        block_info = {
            "name": block.name,
            "entities": []
        }

        # 遍历当前块中的所有实体
        for entity in block:
            try:
                # 提取基本属性，可根据需要增加
                block_info["entities"].append({
                    "text": entity.dxf.text,
                    # "type": entity.dxftype(),
                    # "layer": entity.dxf.layer,
                    # 可选：提取更多属性，如颜色、线型等
                    # "color": entity.dxf.color,
                })
            except Exception as e:
                print(f"跳过块 {block.name} 中无法读取的实体: {e}")
                continue

        data["blocks"].append(block_info)

    return data


    # 使用示例
if __name__ == "__main__":
    dwg_file = r"明细表.dwg"   # 替换为实际 DWG 文件路径
    print(extract_drawing_data(dwg_file))