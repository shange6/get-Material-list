# CAD/BOM 数据抽取与合并核算工具集

本项目是一套用于自动化提取 AutoCAD 图纸（DWG/DXF）关键信息、解析并分割物料清单（BOM规格尺寸）、核对设计差异以及折算采购总量（长度与面积）的 Python 工具集。
输入为一个cad图纸文件，内部有很多零件部件图和物料清单。
输出为一个表格，记录着图纸内所有材料的型号和所需质量或长度和面积。



## 🛠️ 环境准备与配置

1. **依赖库安装**：
   项目依赖 `ezdxf`、`pandas`、`openpyxl` 等库。可直接使用 pip 安装：
   ```powershell
   pip install ezdxf pandas openpyxl
   ```
2. **ODA File Converter 配置**：
   对于 `.dwg` 格式的直接读取与导出，需要本地安装 [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) 并配置其可执行文件路径（项目中默认配置为 `C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe`）。


## 🔄 核心执行流程与顺序

1、把一张复杂的图纸中的图纸集分成2个文件，一个文件里面只有图纸的零件图（不能有大框），另一个文件只有图纸的BOM清单。
2、把一张图纸的零件图集拆分成小文件，一张图纸一个文件。
3、获取图纸的零件图中的详细数据，包括材料名称，零件名称，单重，材质分类，型号，边长，边宽，长度，重量，图形元素个数，厚度。
4、获取BOM清单中的详细数据，包括材料名称，零件名称，单重，材质分类，型号，长度，厚度。
5、把零件图中的详细数据和BOM清单中的详细数据进行比对，找出不一致的地方。
6、把不一致的地方进行修正。
7、把修正后的数据进行汇总，包括采购长度和采购面积。

1、手工完成  
2、用uv run cad_info.py 文件名

```
1. 提取 BOM 列表 (spec_info.py) --------┐
                                        ├─> 2. 比对与差异高亮 (merge1_info.py) ──> 3. 折算与精简汇总 (merge2_info.py)
1. 提取图纸元数据 (cad_info.py) --------┘

★ 独立辅助：图纸局部切割 (cad_split.py)
```

---

## 📄 各脚本详细说明与使用示例

### 阶段一：数据提取

#### 1. [spec_info.py](file:///c:/Users/panzheng/Desktop/new/spec_info.py) - BOM清单维度解构
* **功能描述**：
  安全读取总装配图纸（如 `明细表.dwg`）中的明细表图块属性，进行清洗纠错（如统一换行符和符号）。接着根据零件规格（如 `方管40x40x3 L=400`）拆解出其**边长、边宽、直径、厚度、型号、长度**等关键尺寸，最后剔除借用件后输出至 Excel 表格。
* **执行示例**：
  ```powershell
  python spec_info.py C:\Users\panzheng\Desktop\check_cad\明细表.dwg C:\Users\panzheng\Desktop\check_cad\spec_info_result.xlsx
  ```
  *(不输入第二个参数时，默认在 DWG 同目录下输出 `spec_info_result.xlsx`)*

#### 2. [cad_info.py](file:///c:/Users/panzheng/Desktop/new/cad_info.py) - 单图数据特征批量提取
* **功能描述**：
  遍历指定的零件图纸文件夹，通过并行转换 DXF 结合串行解析的方式，提取每张图纸中的零件名称、物料大类、理论单重、图形元素个数，并反查截面标准库计算出精确尺寸。
* **执行示例**：
  ```powershell
  python cad_info.py C:\Users\panzheng\Desktop\check_cad\1 C:\Users\panzheng\Desktop\check_cad\cad_info_result.xlsx
  ```
  *(不输入参数时，默认扫描 `C:\Users\panzheng\Desktop\check_cad\1` 文件夹并在其父级目录输出 `cad_info_result.xlsx`)*

---

### 阶段二：差异审计与核对

#### 3. [merge1_info.py](file:///c:/Users/panzheng/Desktop/new/merge1_info.py) - 双源数据核对与差异高亮
* **功能描述**：
  读取第一阶段生成的 `spec_info_result.xlsx` (图纸BOM清单) 与 `cad_info_result.xlsx` (各单图实体特征)，以归一化后的零件编码为主键进行合并。
  若核对发现两端填写的 **物料名称、单重、材质分类、型号、边长、边宽** 存在不一致，将使用 **红字** 在 Excel 中进行高亮标记，便于设计审计。
* **执行示例**：
  ```powershell
  python merge1_info.py
  ```
  *(执行后默认读取 `C:\Users\panzheng\Desktop\check_cad\` 下的 spec 和 cad 结果文件，并输出至同目录下的 `merge1_info_result.xlsx`)*

---

### 阶段三：汇总与物理折算

#### 4. [merge2_info.py](file:///c:/Users/panzheng/Desktop/new/merge2_info.py) - 采购量物理换算与汇总
* **功能描述**：
  读取 `merge1_info_result.xlsx`，按“材质分类”与“型号”进行去重汇总，累加所有部件的总重。随后调用后台公式库，将总重折算为板材所需的 **采购面积（㎡）** 以及型材所需的 **采购总长度（m）**。
* **执行示例**：
  ```powershell
  python merge2_info.py
  ```
  *(执行后将读取 `merge1_info_result.xlsx` 并输出 `merge2_info_result.xlsx`，自动追加 `计算面积(㎡)` 与 `计算长度(m)` 列)*

---

### 🌟 独立辅助工具：图纸自动局部切割

#### 5. [cad_split.py](file:///c:/Users/panzheng/Desktop/new/cad_split.py) - 图号区域克隆与切割
* **功能描述**：
  在拼接有多张零件图的复杂 DXF/DWG 图纸中，通过指定的图号关键字定位到图面坐标。采用“角点闭合验证”等算法锁定包含该子图的外围大图框，并在内存中克隆原图后，将框外元素全部清空，自动平移至原点对焦并独立保存为单个图纸文件。
* **执行示例**：
  打开文件并在主函数中指定输入图纸和关键字后运行：
  ```powershell
  python cad_split.py
  ```

---

## 🧱 核心配置与工具包底层支持

除了运行脚本，项目还包含以下用于数据支撑的公共模块：
- **[cad_config.py](file:///c:/Users/panzheng/Desktop/new/cad_config.py)**：型材数据库（包含槽钢 `CHANNEL_STEEL`、H型钢 `H_BEAM`、工字钢 `I_BEAM`、钢轨 `RAIL_STEEL`、方管 `SQUARE_TUBE` 等规格尺寸与单米重量）以及各项面积/长度物理折算函数。
- **[cad_analyzer.py](file:///c:/Users/panzheng/Desktop/new/cad_analyzer.py)**：处理实体几何特征的核心库，包含零件名识别、零件重量估计、截面与外形特征匹配等底层逻辑。
- **[cad_extractor.py](file:///c:/Users/panzheng/Desktop/new/cad_extractor.py)**：图纸文件底层数据提取，包含 DWG 并行转换为临时 DXF 的线程池管理器。
- **[model_info.py](file:///c:/Users/panzheng/Desktop/new/model_info.py)**：规格文字清理、型号匹配与常规尺寸解析的公共函数库。
- **[material_info.py](file:///c:/Users/panzheng/Desktop/new/material_info.py)**：基于关键字级联匹配的物料大类划分逻辑（支持自动区分外购件、组合件及型钢分类）。
