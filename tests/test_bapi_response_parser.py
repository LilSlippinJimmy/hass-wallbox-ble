import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COMPONENT = os.path.join(HERE, "..", "custom_components", "wallbox_ble")
sys.path.insert(0, COMPONENT)

import bapi  # noqa: E402


def main() -> int:
    failures = []

    def check(name, cond):
        if not cond:
            failures.append(name)

    strict = bapi.ResponseParser.parse('{"id":7,"r":{"x":1}}')
    check("strict object", strict == {"id": 7, "r": {"x": 1}})

    overlapped = '{"id":5,"r":"006{"id":5,"r":"00657252"}57252"}'
    recovered = bapi.ResponseParser.parse(overlapped)
    check("overlapped response recovered", recovered == {"id": 5, "r": "00657252"})

    unrelated = bapi.ResponseParser.parse('garbage{"no_id":true}')
    check("object without id rejected", unrelated is None)

    garbage = bapi.ResponseParser.parse('not json at all')
    check("garbage rejected", garbage is None)

    parser = bapi.ResponseParser()
    first = parser.feed(b'{"id":9,"r":"abc')
    second = parser.feed(b'def"}')
    check("fragmented feed incomplete first", first is None)
    check("fragmented feed complete second", second == '{"id":9,"r":"abcdef"}')
    check("fragmented parse", bapi.ResponseParser.parse(second) == {"id": 9, "r": "abcdef"})

    if failures:
        print("FAIL")
        for failure in failures:
            print("-", failure)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
