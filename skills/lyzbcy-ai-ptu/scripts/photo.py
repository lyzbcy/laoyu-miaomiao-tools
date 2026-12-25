"""Non-destructive portrait adjustment for SDR sRGB photographs."""

import argparse
import io
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageCms, ImageOps
from portrait import Matte, retouch


def load_photo(path):
    with Image.open(path) as image:
        if (
            image.format not in ("JPEG", "PNG")
            or image.mode != "RGB"
            or getattr(image, "n_frames", 1) != 1
            or "transparency" in image.info
            or getattr(image, "mpinfo", None)
            or b"hdrgm:" in image.info.get("xmp", b"")
        ):
            raise ValueError(
                "Use a single SDR RGB JPEG/PNG without transparency or gain map"
            )
        if image.format == "PNG":
            with path.open("rb") as f:
                if f.read(25)[24] != 8 or "cICP" in image.info:
                    raise ValueError("Use an 8-bit SDR PNG")
        profile = image.info.get("icc_profile")
        if (
            profile
            and "srgb"
            not in ImageCms.getProfileName(
                ImageCms.ImageCmsProfile(io.BytesIO(profile))
            ).lower()
        ):
            raise ValueError("Convert a copy to sRGB first")
        return np.array(ImageOps.exif_transpose(image))


def edit(rgb, skin, shape):
    h, w = rgb.shape[:2]
    scale = min(1080 / w, 1920 / h)
    width, height = round(w * scale), round(h * scale)
    if min(width, height) < 64:
        raise ValueError("Unsupported aspect ratio")
    x, y = (1080 - width) // 2, (1920 - height) // 2
    region = np.s_[y : y + height, x : x + width]
    canvas = np.full((1920, 1080, 3), 127, np.uint8)
    canvas[region] = cv.resize(
        rgb,
        (width, height),
        interpolation=cv.INTER_AREA if scale < 1 else cv.INTER_LINEAR,
    )
    raw = (cv.cvtColor(canvas, cv.COLOR_RGB2YUV_I420).astype("<u2") << 2).tobytes()
    alpha = Matte()(raw)
    final, face, _ = retouch(raw, None, alpha, skin, shape)
    if face is None:
        raise ValueError("Expected one complete close-up face. No output written.")
    if raw == final:
        return rgb.copy()

    def decoded(data):
        samples = np.frombuffer(data, dtype="<u2").reshape(2880, 1080)
        return cv.cvtColor(
            ((samples.astype(np.uint32) + 2) >> 2).clip(0, 255).astype("uint8"),
            cv.COLOR_YUV2RGB_I420,
        )[region]

    # Transfer only the correction, avoiding a lossy round trip for the original.
    delta = cv.subtract(decoded(final), decoded(raw), dtype=cv.CV_16S)
    correction = cv.resize(delta, (w, h))
    allowed = (
        cv.resize(
            cv.resize(alpha, (1080, 1920))[region],
            (w, h),
            interpolation=cv.INTER_NEAREST,
        )
        > 3
    )
    correction[~allowed] = 0
    result = cv.add(rgb, correction, dtype=cv.CV_8U)
    if not np.array_equal(rgb[~allowed], result[~allowed]):
        raise RuntimeError("Background changed")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--compare", type=Path, help="Side-by-side preview, original on left"
    )
    parser.add_argument("--strength", type=float, default=0.55, help="Skin only, 0..1")
    parser.add_argument(
        "--shape", type=float, default=0, help="Head and jaw, opt in, 0..1"
    )
    args = parser.parse_args()
    if not (0 <= args.strength <= 1 and 0 <= args.shape <= 1):
        parser.error("strength and shape must be 0..1")
    targets = [args.output] + ([args.compare] if args.compare else [])
    if len({p.resolve() for p in targets}) != len(targets) or any(
        p.exists()
        or p.is_symlink()
        or not p.parent.is_dir()
        or p.suffix.lower() != ".png"
        for p in targets
    ):
        parser.error("Supply distinct new PNG paths in existing directories")
    try:
        rgb = load_photo(args.input)
        result = edit(rgb, args.strength, args.shape)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    with args.output.open("xb") as f:
        Image.fromarray(result).save(f, format="PNG")
    if args.compare:
        pair = []
        for arr in (rgb, result):
            thumb = Image.fromarray(arr)
            thumb.thumbnail((900, 1200))
            pair.append(np.asarray(thumb))
        with args.compare.open("xb") as f:
            Image.fromarray(np.hstack(pair)).save(f, format="PNG")
    print(
        f"changed_pixels={np.count_nonzero(np.any(rgb != result, axis=2))} size={rgb.shape[1]}x{rgb.shape[0]}"
    )


if __name__ == "__main__":
    main()
