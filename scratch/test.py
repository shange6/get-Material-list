import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'new'))

import spec_info

bom_path = r'C:\Users\panzheng\Desktop\check_cad\明细表.dwg'
data = spec_info.extract_drawing_data_and_structure(bom_path)
items = spec_info.get_standard_list(data)
target = [x for x in items if x.get('code') == 'WGWF36DH.3.15']

output_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'result.json')
with open(output_path, 'w', encoding='utf-8') as f:
    json.dump(target, f, ensure_ascii=False, indent=4)

print(f"SUCCESS: wrote to {output_path}")
