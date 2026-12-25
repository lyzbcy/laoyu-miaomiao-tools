"""Single-shot 1080x1920 video filter. Raw yuv420p10le, limited range."""

import argparse
import sys
from functools import lru_cache

import cv2 as cv
import numpy as np
import onnxruntime as ort
from models import model

cv.setNumThreads(2)
FRAME = 1080 * 1920 * 3


class Matte:
    def __init__(self):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        self.net = ort.InferenceSession(
            str(model("rvm.onnx")),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self.states = [np.zeros((1, 1, 1, 1), np.float32)] * 4

    def __call__(self, data):
        raw = np.frombuffer(data, dtype="<u2").reshape(2880, 1080)
        rgb = cv.cvtColor((raw >> 2).astype("uint8"), cv.COLOR_YUV2RGB_I420)
        x = cv.resize(rgb, (576, 1024), interpolation=cv.INTER_AREA)
        inp = {
            "src": x.transpose(2, 0, 1)[None].astype("f") / 255,
            "downsample_ratio": np.array([0.5], np.float32),
        }
        inp.update({f"r{j + 1}i": v for j, v in enumerate(self.states)})
        a, *self.states = self.net.run(["pha", "r1o", "r2o", "r3o", "r4o"], inp)
        return np.clip(a[0, 0] * 255, 0, 255).astype("uint8")


@lru_cache(maxsize=1)
def detector():
    return cv.FaceDetectorYN.create(str(model("face.onnx")), "", (320, 576), 0.55)


def retouch(data, prev, matte, strength=1.0, shape=0.0):
    pix = np.frombuffer(data, dtype=np.uint16).copy()
    Y = pix[:2073600].reshape(1920, 1080)
    U, V = pix[2073600:].reshape(2, 960, 540)
    bgr = cv.resize(
        cv.cvtColor(
            (pix.reshape(2880, 1080) >> 2).astype(np.uint8), cv.COLOR_YUV2BGR_I420
        ),
        (320, 576),
    )
    faces = detector().detect(bgr)[1]
    if faces is None or len(faces) != 1:
        return data, None, 3110400
    f = faces[0] * np.array([1080 / 320, 1920 / 576] * 7 + [1], np.float32)
    if (
        not np.isfinite(f).all()
        or f[0] < 0
        or f[1] < 0
        or f[0] + f[2] > 1080
        or f[1] + f[3] > 1920
    ):
        return data, None, 3110400
    if f[2] < 95 or f[3] < 105:
        return data, None, 3110400
    if prev is not None and np.linalg.norm(f[:2] - prev[:2]) < 0.45 * f[2]:
        f = 0.61 * f + 0.39 * prev
    x, y, w, h = f[:4]
    l = max(0, int(x - 0.2 * w) // 2 * 2)
    r = min(1080, int(x + 1.2 * w) // 2 * 2)
    t = max(0, int(y - 0.14 * h) // 2 * 2)
    b = min(1920, int(y + 1.12 * h) // 2 * 2)
    Y = Y[t:b, l:r]
    U = U[t // 2 : b // 2, l // 2 : r // 2]
    V = V[t // 2 : b // 2, l // 2 : r // 2]
    dy, dx = np.ogrid[t:b:2, l:r:2]
    dx = dx.astype("f")
    dy = dy.astype("f")

    def ell(cx, cy, rx, ry, scale=3):
        return np.clip(
            scale * (1 - ((dx - cx) / rx) ** 2 - ((dy - cy) / ry) ** 2), 0, 1
        )

    m = ell(x + 0.5 * w, y + 0.51 * h, 0.59 * w, 0.56 * h, 3.8)
    for i in [4, 6]:
        m *= 1 - ell(f[i], f[i + 1], w * 0.185, h * 0.083, 1.6)
    m *= 1 - ell(
        (f[10] + f[12]) * 0.5, (f[11] + f[13]) * 0.5, 0.242 * w, 0.11 * h, 1.45
    )
    m *= np.clip((V.astype("f") - 510) / 33, 0, 1) * np.clip(
        (520 - U.astype("f")) / 36, 0, 1
    )
    m = cv.GaussianBlur(m, (0, 0), max(1, w / 110))
    yr = Y.astype("f")
    mask = cv.resize(m, (r - l, b - t))
    mask *= np.clip((yr - 208) / 145, 0, 1) * np.clip((814 - yr) / 176, 0, 1)
    lo = cv.GaussianBlur(yr, (0, 0), max(1.1, w * 0.006))
    smooth = cv.GaussianBlur(
        cv.resize(yr, None, fx=0.5, fy=0.5), (0, 0), max(1, w * 0.011)
    )
    low = cv.resize(smooth, (r - l, b - t))
    diff = low - yr
    delta = np.clip(0.28 * (lo - yr) + 0.26 * diff, -21, 22) * np.clip(
        (85 - abs(diff)) / 55, 0, 1
    )
    gain = 19 + 8 * np.clip((540 - yr) / 124, 0, 1)
    Y[:] = np.rint(yr + strength * mask * (gain + delta)).astype("uint16")
    for ch in (U, V):
        z = ch.astype("f")
        soft = cv.GaussianBlur(z, (0, 0), max(1.4, w * 0.007))
        ch[:] = np.rint(
            z + strength * m * (0.093 * (512 - z) + 0.31 * (soft - z))
        ).astype("uint16")
    # Inverse map. Use one smooth displacement field for all three channels.
    # Head scale tapers to zero outside hair and chin. Protect eyes, nose and lips from contour shaping.
    cx = x + 0.5 * w
    cy = y + 0.35 * h
    u, v = np.meshgrid(
        np.arange(540, dtype="f") * 2 + 0.5, np.arange(960, dtype="f") * 2 + 0.5
    )
    nx = (u - cx) / w
    ny = (v - cy) / h
    roll = np.clip((f[7] - f[5]) / max(1, f[6] - f[4]), -0.42, 0.42)
    xr = nx + roll * ny * h / w
    yr = ny - roll * nx * w / h

    def taper(z):
        z = np.clip(z, 0, 1)
        return z * z * (3 - 2 * z)

    dist = np.sqrt((nx / 0.63) ** 2 + ((ny + 0.09) / 0.77) ** 2)
    scale = 0.026 * taper((1.42 - dist) / 0.69)
    cheek = (
        np.exp(-(((yr - 0.353) / 0.225) ** 2))
        * taper((abs(xr) - 0.11) / 0.245)
        * taper((0.94 - abs(xr)) / 0.39)
    )
    sx = (u - cx) * scale + 0.044 * xr * w * cheek
    sy = (
        (v - cy) * scale
        + 0.044 * roll * xr * w * cheek
        + (0.009 * h)
        * np.exp(-(((yr - 0.58) / 0.145) ** 2))
        * taper((0.53 - abs(xr)) / 0.29)
    )
    # Keep edges of the image fixed.
    bell = taper(np.minimum(u, 1080 - u) / 144) * taper(np.minimum(v, 1920 - v) / 155)
    sx *= bell * shape
    sy *= bell * shape
    # Keep the photographic background at its original coordinates. The RVM
    # mask is computed on the source frame, not the reshaped result.

    assert matte is not None
    alpha = cv.resize(matte, (540, 960), interpolation=cv.INTER_AREA).astype("f") / 255
    # Small closing fills gaps in earbuds and isolated foreground pixels.
    source_alpha = alpha.copy()
    alpha = cv.morphologyEx(
        alpha, cv.MORPH_CLOSE, cv.getStructuringElement(cv.MORPH_ELLIPSE, (5, 5))
    )
    support = taper((cv.GaussianBlur(alpha, (0, 0), 1.2) - 0.015) / 0.30)
    support[source_alpha <= 0.01] = 0
    # Lock the outline of the ears and wispy hair. A signed-distance
    # ramp lets the interior portrait scale without moving the outside edge.
    d = cv.distanceTransform((alpha > 0.5).astype("uint8"), cv.DIST_L2, 5) * 2
    d = cv.GaussianBlur(d, (0, 0), 4)
    inside = taper((d - 6) / 94)
    jaw = taper((yr - 0.30) / 0.154) * taper((0.685 - yr) / 0.17)
    # Keep the hand and wire from shifting when held near the chin.
    guard = taper((yr - 0.53) / 0.28)
    factor = inside + (1 - inside) * jaw
    sx *= factor * (1 - 0.7 * guard)
    sy *= factor * (1 - 0.8 * guard)
    sx = 16 * np.tanh(sx / 16)
    sy = 13 * np.tanh(sy / 13)
    # Local jaw-edge sampling slope from the original preset. Check on other backgrounds.
    along = taper((abs(xr) - 0.28) / 0.17) * taper((yr - 0.28) / 0.13)
    sy += along * (0.153 * sx - sy)
    tx = (u - 0.5 + sx) * 0.5
    ty = (v - 0.5 + sy) * 0.5
    out = np.frombuffer(data, dtype=np.uint16).copy()

    def blend(src, dst, full=False):
        if full:
            # Resampling coordinates are used only for foreground candidates.
            x1 = cv.resize(u + sx, (1080, 1920))
            y1 = cv.resize(v + sy, (1080, 1920))

            mask = cv.resize(support, (1080, 1920))
            mask[cv.resize(source_alpha, (1080, 1920)) < 0.01] = 0
        else:
            x1, y1, mask = tx, ty, support
        fg = (
            cv.remap(src, x1, y1, cv.INTER_CUBIC, borderMode=cv.BORDER_REPLICATE)
            if shape
            else src
        )
        warped = fg.astype("f")
        result = np.rint(dst + mask * (warped - dst)).clip(0, 1023).astype(np.uint16)
        if not np.array_equal(result[mask == 0], dst[mask == 0]):
            raise RuntimeError("Background changed")
        dst[:] = np.clip(result, 0, 1023)
        return np.count_nonzero(mask == 0)

    locked = blend(
        pix[:2073600].reshape(1920, 1080), out[:2073600].reshape(1920, 1080), True
    )
    for src, dst in zip(
        pix[2073600:].reshape(2, 960, 540), out[2073600:].reshape(2, 960, 540)
    ):
        locked += blend(src, dst)
    return out.tobytes(), f, locked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strength", type=float, default=0.55, help="Skin smoothing and light, 0..1"
    )
    parser.add_argument(
        "--shape",
        type=float,
        default=0.0,
        help="Head and jaw adjustment, 0..1 (opt in)",
    )
    parser.add_argument(
        "--matte-only", action="store_true", help="Output 576x1024 raw gray8 masks"
    )
    args = parser.parse_args()
    if not (0 <= args.strength <= 1 and 0 <= args.shape <= 1):
        parser.error("strength and shape must be 0..1")
    matte = Matte()
    face = None
    count = found = changed = protected = 0
    while True:
        data = sys.stdin.buffer.read(FRAME)
        if not data:
            break
        if len(data) != FRAME:
            raise ValueError("Incomplete 1080x1920 yuv420p10le frame")
        alpha = matte(data)
        if args.matte_only:
            output = alpha.tobytes()
        else:
            output, face, locked = retouch(data, face, alpha, args.strength, args.shape)
            protected += locked
            found += int(face is not None)
            changed += int(output != data)
        sys.stdout.buffer.write(output)
        count += 1
    if not count:
        raise ValueError("Missing input frames")
    print(
        f"frames={count} face={found} changed={changed} protected_samples={protected}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
