"""Compare a stable quota baseline with ordered readings. No network or writes."""
import argparse
import json
import math


def valid(value):
    return (type(value) in (float, int) and 0 <= value <= 100
            and math.isfinite(value))


def decide(previous, current, changed=False, stopped=False, minutes=None,
           resets=None, recheck=()):
    """Use fresh readings from one account, bucket and window duration only.

    resets is (baseline epoch, current epoch); recheck contains subsequent
    (remaining, epoch) pairs. Never combine evidence across a reversal.
    """
    if stopped:
        return {"action": "stop"}
    if changed or not valid(current) or (previous is not None and not valid(previous)):
        return {"action": "hold"}
    if resets is None:
        if recheck:
            return {"action": "hold"}
        if previous is not None and current > previous:
            return {"action": "verify"}
    else:
        old, new = resets
        if previous is None or type(old) is not int or old <= 0:
            return {"action": "hold"}
        samples = [(current, new), *recheck]
        if any(not valid(p) or type(t) is not int or t <= 0 for p, t in samples):
            return {"action": "hold"}
        current, latest = samples[-1]
        if latest < old:
            return {"action": "hold"}
        if latest > old:
            # A new epoch alone can be a correction; require a balance gain too.
            if (len(samples) >= 2 and samples[-2][1] == latest
                    and min(samples[-2][0], current) > previous):
                return {"action": "stop"}
            return {"action": "verify"}
        # Old epoch: a gain is ambiguous. After conflict, require two
        # consecutive returns to the old baseline before freeing dispatch.
        if current > previous or (len(samples) > 1 and
                                  (samples[-2][1] != old or samples[-2][0] > previous)):
            return {"action": "verify"}
    if current == 0:
        return {"action": "hold"}
    result = {"action": "baseline" if previous is None else "check"}
    if minutes is not None and math.isfinite(minutes) and minutes > 0:
        result["points_per_hour"] = round(current * 60 / minutes, 2)
    return result


def reading(value):
    return None if value == "?" else float(value)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("previous", "current"):
        parser.add_argument(key, type=reading)
    parser.add_argument("--changed", action="store_true", help="account/window mismatch")
    parser.add_argument("--stopped", action="store_true", help="stop already latched")
    parser.add_argument("--minutes", type=float, help="time left for useful work")
    parser.add_argument("--resets", type=int, nargs=2, metavar=("OLD", "NEW"),
                        help="baseline and current resetsAt (Unix seconds)")
    parser.add_argument("--recheck", action="append", nargs=2, default=[],
                        metavar=("REMAINING", "RESET"), help="repeat in time order")
    args = parser.parse_args()
    try:
        args.recheck = [(reading(p), int(t)) for p, t in args.recheck]
    except ValueError:
        parser.error("expected --recheck REMAINING RESET (percentage and Unix seconds)")
    print(json.dumps(decide(**vars(args))))
