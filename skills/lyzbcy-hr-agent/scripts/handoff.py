"""Offline restart handoff guard. No network, account, device or filesystem I/O."""
import argparse
import json


def decide(*, now, slot, end, boot, previous=None, eligible=False,
           warned=False, checkpoint=False, resumed=False, stopped=False):
    if stopped is not False or eligible is not True or resumed is not False:
        return "hold"
    if any(type(t) is not int or t <= 0 for t in (now, slot, end, boot)):
        return "hold"
    if end <= slot or now >= end or boot > now:
        return "hold"
    if slot - 300 <= now < slot and warned is False and previous is None:
        return "warn"
    if (type(previous) is int and 0 < previous < slot <= boot < slot + 300
            and warned is True and checkpoint is True):
        return "resume"
    return "hold"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", required=True)
    parser.parse_args()
    options = dict(slot=1000, end=1800, eligible=True)
    state = dict(previous=100, warned=True, checkpoint=True)
    print(json.dumps([decide(now=700, boot=100, **options),
                      decide(now=1050, boot=100, **state, **options),
                      decide(now=1050, boot=1030, **state, **options),
                      decide(now=1050, boot=1030, resumed=True, **state, **options)]))
