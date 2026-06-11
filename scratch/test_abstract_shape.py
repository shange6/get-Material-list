import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")

from cad_analyzer import get_shape_count_and_min_area_shape, get_dimensions_on_component

class MockData:
    def __init__(self, dimension_data):
        self.dimension_data = dimension_data

def test_shape_count_and_min_area_shape():
    print("Running test_shape_count_and_min_area_shape...")

    # Mock entity 1: A closed square at (0, 0) to (10, 10)
    # Area: 10 * 10 = 100
    ent1 = {
        "bbox": (0.0, 0.0, 10.0, 10.0),
        "closed": True,
        "segments": [
            ((0.0, 0.0), (10.0, 0.0)),
            ((10.0, 0.0), (10.0, 10.0)),
            ((10.0, 10.0), (0.0, 10.0)),
            ((0.0, 10.0), (0.0, 0.0))
        ],
        "vertices": [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    }

    # Mock entity 2: A closed small square at (20, 20) to (22, 22)
    # Area: 2 * 2 = 4
    ent2 = {
        "bbox": (20.0, 20.0, 22.0, 22.0),
        "closed": True,
        "segments": [
            ((20.0, 20.0), (22.0, 20.0)),
            ((22.0, 20.0), (22.0, 22.0)),
            ((22.0, 22.0), (20.0, 22.0)),
            ((20.0, 22.0), (20.0, 20.0))
        ],
        "vertices": [(20.0, 20.0), (22.0, 20.0), (22.0, 22.0), (20.0, 22.0)]
    }

    entities = [ent1, ent2]
    shapes_count, min_comp, active_components = get_shape_count_and_min_area_shape(entities)

    print(f"Shapes count: {shapes_count}")
    print(f"Min area component bbox: {min_comp['bbox'] if min_comp else None}")
    print(f"Active components count: {len(active_components)}")

    assert shapes_count == 2, f"Expected 2 shapes, got {shapes_count}"
    assert min_comp is not None, "Expected min_comp to not be None"
    # min_comp should be ent2 because it has area 4 vs ent1's 100
    assert min_comp["bbox"] == (20.0, 20.0, 22.0, 22.0), f"Expected min_comp to be ent2, got bbox: {min_comp['bbox']}"
    assert len(active_components) == 2, f"Expected 2 active components, got {len(active_components)}"

    # Test get_dimensions_on_component
    # dp2 is (21.0, 21.0) which is inside ent2's bbox (20, 20, 22, 22)
    # dp3 is (50.0, 50.0) which is outside
    mock_dims = [
        (10.0, "10", 0, (21.0, 21.0), (50.0, 50.0), 0.0), # inside
        (5.0, "5", 0, (50.0, 50.0), (60.0, 60.0), 0.0)    # outside
    ]
    data = MockData(mock_dims)
    associated_dims = get_dimensions_on_component(data, min_comp, tol=5.0)
    print(f"Associated dimensions: {associated_dims}")
    assert associated_dims == ["10"], f"Expected ['10'], got {associated_dims}"

    print("[SUCCESS] Unit test test_shape_count_and_min_area_shape passed!")

if __name__ == "__main__":
    test_shape_count_and_min_area_shape()
