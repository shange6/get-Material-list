import sys
import re
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")

from cad_analyzer import get_profile_specification

class MockData:
    def __init__(self, part_name, filename, rich_texts_for_spec, geom_entities, dimension_data):
        self.part_name = part_name
        self.filename_lower = filename.lower()
        self.rich_texts_for_spec = rich_texts_for_spec
        self.geom_entities = geom_entities
        self.dimension_data = dimension_data

def test_profile_specification_fallback():
    print("Running test_profile_specification_fallback...")

    # Mock entity 1: A closed square at (0, 0) to (50, 50)
    # Area: 50 * 50 = 2500
    ent1 = {
        "bbox": (0.0, 0.0, 50.0, 50.0),
        "closed": True,
        "segments": [
            ((0.0, 0.0), (50.0, 0.0)),
            ((50.0, 0.0), (50.0, 50.0)),
            ((50.0, 50.0), (0.0, 50.0)),
            ((0.0, 50.0), (0.0, 0.0))
        ],
        "vertices": [(0.0, 0.0), (50.0, 0.0), (50.0, 50.0), (0.0, 50.0)]
    }

    # Mock dimension data associated with ent1
    # 2 dimensions: 50.0 (inside bbox) and 5.0 (inside bbox)
    # Plus some ignored annotations to verify filtering: R10, 45°, ∮20
    mock_dims = [
        (50.0, "50", 0, (25.0, 25.0), (50.0, 50.0), 0.0),
        (5.0, "5", 0, (10.0, 10.0), (20.0, 20.0), 0.0),
        (10.0, "R10", 0, (1.0, 1.0), (2.0, 2.0), 0.0),      # ignored
        (45.0, "45°", 0, (1.0, 1.0), (2.0, 2.0), 0.0),      # ignored
        (20.0, "∮20", 0, (1.0, 1.0), (2.0, 2.0), 0.0),      # ignored
    ]

    data = MockData(
        part_name="角钢",
        filename="test_angle.dwg",
        rich_texts_for_spec=[],  # empty to trigger fallback
        geom_entities=[ent1],
        dimension_data=mock_dims
    )

    # Call the specification generator
    spec = get_profile_specification(data, length=200.0, thickness=0.0)
    print(f"Generated spec: {spec}")

    # Expected spec: "50x5，L=200" (50 and 5 sorted from largest to smallest, joined with 'x')
    assert spec == "50x5，L=200", f"Expected '50x5，L=200', got {repr(spec)}"
    print("[SUCCESS] Fallback spec extraction unit test passed!")

if __name__ == "__main__":
    test_profile_specification_fallback()
