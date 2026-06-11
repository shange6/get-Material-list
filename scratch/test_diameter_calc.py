import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")
from check_cad_info import _calculate_diameter

class MockData:
    def __init__(self, dimension_data):
        self.dimension_data = dimension_data

def run_tests():
    tests = [
        {
            "name": "Standard single diameter",
            "dims": [
                # (meas, clean_text, dimtype, dp2_tup, dp3_tup, angle)
                (20.0, "∮20", 0, (0,0), (0,0), 0.0),
                (15.0, "15", 0, (0,0), (0,0), 0.0), # Normal dimension, should be ignored
            ],
            "expected": 20.0
        },
        {
            "name": "Multiple diameters, select max",
            "dims": [
                (20.0, "∮20", 0, (0,0), (0,0), 0.0),
                (35.5, "∮35.5", 0, (0,0), (0,0), 0.0),
                (10.0, "∮10", 0, (0,0), (0,0), 0.0),
            ],
            "expected": 35.5
        },
        {
            "name": "Diameter with prefix count (e.g. 2-∮12)",
            "dims": [
                (12.0, "2-∮12", 0, (0,0), (0,0), 0.0),
            ],
            "expected": 12.0
        },
        {
            "name": "Diameter with prefix count larger than diameter (e.g. 12-∮6)",
            "dims": [
                (6.0, "12-∮6", 0, (0,0), (0,0), 0.0),
            ],
            "expected": 6.0
        },
        {
            "name": "Diameter with no text override but is DIMDIAMETER type",
            "dims": [
                (25.0, "25", 3, (0,0), (0,0), 0.0), # dimtype & 7 == 3 is diameter dimension
            ],
            "expected": 25.0
        },
        {
            "name": "Diameter dimension with empty text",
            "dims": [
                (40.0, "", 3, (0,0), (0,0), 0.0),
            ],
            "expected": 40.0
        },
        {
            "name": "Diameter dimension containing spacing/whitespace",
            "dims": [
                (50.0, "∮  50", 0, (0,0), (0,0), 0.0),
            ],
            "expected": 50.0
        },
        {
            "name": "Radius dimension (should be ignored)",
            "dims": [
                (15.0, "R15", 4, (0,0), (0,0), 0.0), # dimtype & 7 == 4 is radius dimension
            ],
            "expected": 0.0
        },
        {
            "name": "Mixed ignore and match",
            "dims": [
                (15.0, "R15", 4, (0,0), (0,0), 0.0),
                (8.0, "8-∮5", 0, (0,0), (0,0), 0.0),
                (12.0, "∮12", 0, (0,0), (0,0), 0.0),
            ],
            "expected": 12.0
        }
    ]
    
    passed_all = True
    for t in tests:
        data = MockData(t["dims"])
        res = _calculate_diameter(data)
        if abs(res - t["expected"]) < 1e-5:
            print(f"[PASS] {t['name']}: got {res}")
        else:
            print(f"[FAIL] {t['name']}: expected {t['expected']}, got {res}")
            passed_all = False
            
    if passed_all:
        print("\nAll diameter calculation tests passed!")
    else:
        print("\nSome tests failed.")

if __name__ == "__main__":
    run_tests()
