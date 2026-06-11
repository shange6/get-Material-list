import os

filepath = r"c:\Users\panzheng\Desktop\check_cad\get_t_l_w.py"
try:
    with open(filepath, "r", encoding="gbk") as f:
        lines = f.readlines()
    print("Opened with GBK successfully!")
    for idx, line in enumerate(lines, 1):
        if "兜底" in line:
            print(f"Line {idx}: {repr(line.strip())}")
except Exception as e:
    print("Failed to open with GBK:", e)
