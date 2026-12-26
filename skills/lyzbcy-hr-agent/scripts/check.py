"""Compare two remaining-percentage readings from one quota window."""
import argparse
import json
import math


def decide(previous, current, changed=False, stopped=False, minutes=None):
    if stopped:
        return {"action": "stop"}
    def valid(value):
        return value is not None and math.isfinite(value) and 0 <= value <= 100
    if changed or not valid(current) or (previous is not None and not valid(previous)):
        return {"action": "hold"}
    if previous is not None and previous < 100 and current == 100:
        return {"action": "stop"}
    if previous is not None and current > previous:
        return {"action": "verify"}
    if current == 0:
        return {"action": "hold"}
    result = {"action": "baseline" if previous is None else "check"}
    if minutes is not None and math.isfinite(minutes) and minutes > 0:
        result["points_per_hour"] = round(current * 60 / minutes, 2)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("previous", "current"):
        parser.add_argument(key, type=lambda x: None if x == "?" else float(x))
    parser.add_argument("--changed", action="store_true")
    parser.add_argument("--stopped", action="store_true")
    parser.add_argument("--minutes", type=float)
    print(json.dumps(decide(**vars(parser.parse_args()))))
