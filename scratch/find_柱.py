import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")

from check_cad_info import process_dwgs_generator

target_dir = r"C:\Users\panzheng\Desktop\check_cad\1"

print("Starting scan...")
for row in process_dwgs_generator(target_dir):
    filename = row[1]
    part_name = row[2]
    category = row[3]
    if "柱" in part_name:
        print(f"MATCH: {filename} | {part_name} | {category}")
print("Finished.")
