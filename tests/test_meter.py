"""Standalone, HA-free unit tests for meter parsing and energy accounting.

Run directly: `python tests/test_meter.py` (no pytest, no HA).
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COMPONENT = os.path.join(HERE, "..", "custom_components", "wallbox_ble")
sys.path.insert(0, COMPONENT)

import meter  # noqa: E402


def close(got, want, tolerance=1e-9):
    return math.isclose(got, want, rel_tol=tolerance, abs_tol=tolerance)


def main() -> int:
    failures = []

    def check(name, cond):
        if not cond:
            failures.append(name)

    # Real observed import sample: single-phase, importing from the grid.
    imported = meter.parse_meter_response({
        "c1": 29, "c2": 0, "c3": 0, "e": 66700,
        "p1": 436, "p2": 0, "p3": 0, "v1": 238, "v2": 0, "v3": 0,
    })
    check("import sample parses", imported.ok)
    check("import net power", imported.sample.net_power_w == 436)
    check("import power positive", imported.sample.import_power_w == 436)
    check("import export zero", imported.sample.export_power_w == 0)
    check("import current scaling", close(imported.sample.currents_a[0], 2.9))
    check("import lifetime energy", imported.sample.lifetime_energy_wh == 66700)
    check("import active phase", imported.sample.active_phases == ("l1",))

    # Real observed export sample: negative means feeding power into the grid.
    exported = meter.parse_meter_response({
        "c1": -45, "c2": 0, "c3": 0, "e": 67700,
        "p1": -847, "p2": 0, "p3": 0, "v1": 239, "v2": 0, "v3": 0,
    })
    check("export net power", exported.sample.net_power_w == -847)
    check("export import zero", exported.sample.import_power_w == 0)
    check("export power positive", exported.sample.export_power_w == 847)
    check("export current scaling", close(exported.sample.currents_a[0], -4.5))

    # Malformed responses do not crash and are not proof the meter is absent.
    malformed = meter.parse_meter_response({"unexpected": []})
    check("malformed invalid", not malformed.ok)
    check("malformed not absent", not malformed.absent)

    absent = meter.parse_meter_response({
        "error": {"code": 4, "message": "No dispatch method found"}
    })
    check("code 4 absent", absent.absent)
    check("code 4 no sample", not absent.ok)

    # Constant +100 W for one hour is exactly 100 Wh imported.
    acc = meter.DirectionalEnergyAccumulator(max_gap_s=3700)
    acc.process(100, timestamp=0)
    acc.process(100, timestamp=3600)
    check("constant import", close(acc.import_wh, 100.0))
    check("constant import no export", close(acc.export_wh, 0.0))

    # Constant -100 W for one hour is exactly 100 Wh exported.
    acc = meter.DirectionalEnergyAccumulator(max_gap_s=3700)
    acc.process(-100, timestamp=0)
    acc.process(-100, timestamp=3600)
    check("constant export", close(acc.export_wh, 100.0))
    check("constant export no import", close(acc.import_wh, 0.0))

    # A symmetric -100 W -> +100 W crossing over one hour is 25 Wh exported
    # followed by 25 Wh imported (two triangles, half an hour each).
    acc = meter.DirectionalEnergyAccumulator(max_gap_s=3700)
    acc.process(-100, timestamp=0)
    acc.process(100, timestamp=3600)
    check("crossing export triangle", close(acc.export_wh, 25.0))
    check("crossing import triangle", close(acc.import_wh, 25.0))

    # A gap longer than the configured maximum is not integrated. The sample
    # after the gap becomes a new baseline; the next close interval integrates.
    acc = meter.DirectionalEnergyAccumulator(max_gap_s=60)
    acc.process(100, timestamp=0)
    acc.process(100, timestamp=61)
    check("gap discarded", close(acc.import_wh, 0.0))
    check("gap counted", acc.intervals_discarded == 1)
    acc.process(100, timestamp=62)
    check("post-gap interval integrates", close(acc.import_wh, 100.0 / 3600.0))

    # Restore accepts valid non-negative counters and rejects bad ones.
    acc = meter.DirectionalEnergyAccumulator()
    check("valid restore", acc.restore(123.0, 456.0))
    check("restored import", close(acc.import_wh, 123.0))
    check("restored export", close(acc.export_wh, 456.0))
    check("negative restore rejected", not acc.restore(-1.0, 456.0))

    if failures:
        print("FAILED:")
        for failure in failures:
            print("  -", failure)
        return 1
    print("OK: all meter parser/accumulator cases passed")
    return 0


def test_meter():
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
