filepath = r"c:\Users\panzheng\Desktop\check_cad\get_t_l_w.py"
with open(filepath, "rb") as f:
    content = f.read()

# Let's find lines with "兜底" in UTF-8:
# "兜底" in UTF-8 bytes: b'\xe5\x85\x9c\xe5\xba\x95'
target = b'\xe5\x85\x9c\xe5\xba\x95'
lines = content.split(b'\n')
for idx, line in enumerate(lines, 1):
    if target in line:
        print(f"Line {idx} bytes: {line}")
        # decode as utf-8 and print repr
        try:
            print(f"Line {idx} utf-8 repr: {repr(line.decode('utf-8'))}")
        except Exception as e:
            print(f"Line {idx} utf-8 decode failed: {e}")
