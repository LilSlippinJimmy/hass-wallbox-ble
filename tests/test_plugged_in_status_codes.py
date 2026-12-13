import ast
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BINARY_SENSOR = os.path.join(
    HERE, "..", "custom_components", "wallbox_ble", "binary_sensor.py"
)

EXPECTED = {1, 2, 3, 4, 5, 8, 10, 11, 12, 13, 15, 18, 19, 20, 21}


def main() -> int:
    with open(BINARY_SENSOR, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=BINARY_SENSOR)

    values = None
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "STATUS_CODES_CAR_CONNECTED" for t in node.targets):
            continue
        if isinstance(node.value, ast.Call) and node.value.args:
            values = ast.literal_eval(node.value.args[0])
        break

    if values is None:
        print("FAIL: STATUS_CODES_CAR_CONNECTED not found")
        return 1
    if set(values) != EXPECTED:
        print(f"FAIL: expected {sorted(EXPECTED)}, got {sorted(values)}")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
