# -*- coding: utf-8 -*-
"""
@File        : dwg2dxf2list.py
@Author      : shange
@Time        : 2026-03-02 16:31
@Description : DWG->DXF 转换 + 编码修复 + DXF BOM解析
"""
import os
import re
import subprocess
import binascii
from typing import Dict, List, Any, Optional


def dwg2dxf(
        dwg_path: str,
        dxf_dir: str = None,
        fix_CODEPAGE: bool = False
) -> str:
    r"""
    WSL 环境调用 ODAFileConverter 实现 DWG 转 DXF，修复编码乱码
    :param dwg_path: 源DWG文件路径
    :param dxf_dir: DXF输出目录
    :param fix_CODEPAGE: 是否修复DXF CODEPAGE(解决韩/中文乱码)
    :return: 转换后DXF绝对路径
    """
    dwg_path = os.path.abspath(dwg_path)
    dwg_dir = os.path.dirname(dwg_path)
    dwg_file = os.path.basename(dwg_path)
    root, ext = os.path.splitext(dwg_file)

    # 后缀校验
    ext_lower = ext.lower()
    if ext_lower == ".dxf":
        return dwg_path
    if ext_lower != ".dwg":
        raise TypeError(f"[{dwg_path}] 不是合法 DWG 文件")
    if not os.path.isfile(dwg_path):
        raise FileNotFoundError(f"文件不存在: {dwg_path}")

    # 输出目录处理
    if not dxf_dir:
        dxf_dir = dwg_dir
    dxf_dir = os.path.abspath(dxf_dir)
    os.makedirs(dxf_dir, exist_ok=True)
    dxf_path = os.path.join(dxf_dir, f"{root}.dxf")

    # 构造UTF-8环境变量，解决编码乱码
    env = os.environ.copy()
    env["LANG"] = "zh_CN.UTF-8"
    env["LC_ALL"] = "zh_CN.UTF-8"

    # 完整命令: xvfb-run + ODA (WSL 必须 xvfb-run)
    cmd = [
        "xvfb-run", "-a",
        "ODAFileConverter",
        dwg_dir,
        dxf_dir,
        "ACAD2004", "DXF", "0", "1", dwg_file
    ]

    # 执行转换
    try:
        result = subprocess.run(
            cmd,
            env=env,
            check=True,
            capture_output=True,
            text=True
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"ODA 转换失败: {e.stderr}") from e

    # 修复 DXF CODEPAGE 编码
    if fix_CODEPAGE and os.path.exists(dxf_path):
        with open(dxf_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()

        # 替换 DWGCODEPAGE
        content = re.sub(
            r"(\$DWGCODEPAGE\s+3\s+)\w+",
            r"\1ANSI_936",
            content,
            flags=re.MULTILINE
        )
        # 替换/补充 SYSCODEPAGE
        if "$SYSCODEPAGE" in content:
            content = re.sub(
                r"(\$SYSCODEPAGE\s+3\s+)\w+",
                r"\1ANSI_936",
                content,
                flags=re.MULTILINE
            )
        else:
            content = re.sub(
                r"(\$DWGCODEPAGE\s+3\s+ANSI_936)",
                r"\1\n$SYSCODEPAGE\n3\nANSI_936",
                content,
                flags=re.MULTILINE
            )

        # 覆盖写入
        with open(dxf_path, "w", encoding="utf-8") as f:
            f.write(content)

    return dxf_path


class Dxf2List(object):
    """
    DXF 解析器：提取属性块BOM、MTEXT项目信息、清洗CAD特殊编码、兼容多字段属性块
    """
    _pattern_blank = re.compile(r"\s+")
    _pattern_format = re.compile(r"\\[fFhHwWkK].*?;|[{}]|\\P")
    _pattern_m5 = re.compile(r"\\[Mm]\+5([0-9A-Fa-f]{4})")
    _pattern_unicode = re.compile(r"\\U\+([0-9A-Fa-f]{4})", re.IGNORECASE)
    _pattern_contorl = re.compile(r"\\[nrtb];|\\c.+?;")
    _pattern_fai = re.compile(r"%%[cC]")
    # 清理Unicode代理字符 \udcxx 乱码
    _pattern_surrogate = re.compile(r"[\ud800-\udfff]")

    # 标准BOM字段(8列基础模板)
    bom_keys = [
        "seq",          # 序号
        "code",         # 物料编码
        "spec",         # 物料规格
        "count",        # 数量
        "material",     # 材质
        "unit_mass",    # 单重
        "total_mass",   # 总重
        "remark",       # 备注
        "x",            # x坐标
        "y"             # y坐标
    ]

    def __init__(self, dxf_path: str, encoding: str = None):
        self.dxf_path = dxf_path
        self.boms: List[Dict[str, Any]] = []
        self.log: List[Dict[str, str]] = []

        self.project_keys = {
            "项目代号": "project_code",
            "项目名称": "project_name",
            "合同号": "project_no",
        }
        self.project_code: Optional[str] = None
        self.project_name: Optional[str] = None
        self.project_no: Optional[str] = None
        self.file_count = 0

        # 自动尝试编码：优先传入编码 -> gbk -> gb2312 -> utf-8
        self.encoding = self._auto_detect_encoding(encoding)
        self.parse()

    def _auto_detect_encoding(self, user_enc: Optional[str]) -> str:
        """自动尝试兼容编码，解决CAD混合编码乱码"""
        if user_enc:
            return user_enc
        return "gbk"

    def log_add(self, msg: str, status: str = "错误"):
        self.log.append({"status": status, "msg": msg})

    def _replace_hex(self, match: re.Match) -> str:
        r"""解析天正 \M+5(GBK) 与 \U+(Unicode) 编码"""
        try:
            hex_str = match.group(1)
            raw_bytes = binascii.unhexlify(hex_str)
            if match.group(0).startswith("\\M+5"):
                return raw_bytes.decode("gbk")
            else:
                return chr(int(hex_str, 16))
        except Exception:
            return match.group(0)

    def _clean_text(self, text: str) -> str:
        """CAD 文本全清洗 + 清除代理乱码字符"""
        if not text or not isinstance(text, str):
            return ""
        # 清除高低位代理乱码
        text = self._pattern_surrogate.sub("", text)
        # 解码特殊编码
        text = self._pattern_unicode.sub(self._replace_hex, text)
        text = self._pattern_m5.sub(self._replace_hex, text)
        # 移除格式标记、控制符
        text = self._pattern_format.sub("", text)
        text = self._pattern_contorl.sub("", text)
        # 直径符号替换
        text = self._pattern_fai.sub("∅", text)
        return text.strip()

    def parse(self):
        """主解析入口，增加编码重试"""
        try:
            import ezdxf
            doc = ezdxf.readfile(self.dxf_path, encoding=self.encoding)
        except Exception:
            # gbk 失败则尝试 gb2312
            try:
                doc = ezdxf.readfile(self.dxf_path, encoding="gb2312")
                self.encoding = "gb2312"
            except Exception:
                # 最后尝试 utf-8
                try:
                    doc = ezdxf.readfile(self.dxf_path, encoding="utf-8")
                    self.encoding = "utf-8"
                except Exception as e:
                    self.log_add(f"DXF 读取失败，所有编码尝试均异常: {str(e)}")
                    return

        msp = doc.modelspace()
        self._parse_table_data(msp)
        self._parse_project_info(msp)

    def _parse_table_data(self, msp):
        """解析属性块 INSERT 生成 BOM，兼容多字段、过滤干扰块"""
        for insert in msp.query("INSERT"):
            attr_texts = [self._clean_text(attr.dxf.text) for attr in insert.attribs]
            attr_len = len(attr_texts)

            # ========== 1. 纯单属性块(尺寸/标注)：直接跳过，不记错误 ==========
            if attr_len == 1:
                continue

            # 过滤全空行
            if not any(s.strip() for s in attr_texts):
                continue

            pos = insert.dxf.insert
            x = round(pos.x, 2)
            y = round(pos.y, 2)

            # ========== 2. 原5字段：分页/页码行 ==========
            if attr_len == 5:
                self.file_count += 1
                continue

            # ========== 3. 标准8字段 BOM 明细行（原有逻辑） ==========
            if attr_len == 8:
                attr_texts.extend([x, y])
                bom_item = dict(zip(self.bom_keys, attr_texts))
                self.boms.append(bom_item)
                continue

            # ========== 4. 10 / 17 字段 扩展BOM行：截取前8个有效字段做兼容 ==========
            if attr_len in (10, 17):
                # 截取前8列作为标准BOM字段，后面多余字段舍弃
                cut_attr = attr_texts[:8]
                cut_attr.extend([x, y])
                bom_item = dict(zip(self.bom_keys, cut_attr))
                self.boms.append(bom_item)
                continue

            # ========== 5. 真正未知字段数：仅此处记录异常 ==========
            self.log_add(f"未知属性字段数量: {attr_len} -> {attr_texts}")

        # 按坐标排序
        if self.boms:
            self.boms.sort(key=lambda item: (item["x"], -item["y"]))

    def _parse_project_info(self, msp):
        """解析 MTEXT 项目信息"""
        for mtext in msp.query("MTEXT"):
            clean_txt = self._clean_text(mtext.dxf.text)
            if not clean_txt:
                continue
            # 按冒号分割，提升准确率
            for label, attr_name in self.project_keys.items():
                if label in clean_txt:
                    parts = re.split(r"[:：]", clean_txt, maxsplit=1)
                    if len(parts) < 2:
                        continue
                    val = parts[1].strip()
                    if not val:
                        continue
                    old_val = getattr(self, attr_name)
                    if old_val is None:
                        setattr(self, attr_name, val)
                    else:
                        if old_val != val:
                            self.log_add(f"{label} 前后不一致: {old_val} vs {val}")


if __name__ == "__main__":
    # ========== 1. DWG 转 DXF 示例（WSL 路径 / Windows 路径都支持） ==========
    # dwg_file = r"C:\Users\panzheng\Desktop\1\横向移动车.dwg"
    # out_dxf = dwg2dxf(dwg_file, dxf_dir=r"C:\Users\panzheng\Desktop\1", fix_CODEPAGE=True)
    # print("转换完成:", out_dxf)

    # ========== 2. 直接解析 DXF 示例 ==========
    dxf_path = r"1.dxf"
    dxf_data = Dxf2List(dxf_path)

    print("项目代号:", dxf_data.project_code)
    print("项目名称:", dxf_data.project_name)
    print("合同号:", dxf_data.project_no)
    print("分页数量:", dxf_data.file_count)
    print("解析日志:", dxf_data.log)
    print("BOM 列表:", dxf_data.boms)