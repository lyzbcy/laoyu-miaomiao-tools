"""Offline regression with synthetic samples. No personal media or downloads."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import photo
import portrait
from models import model

FACE = np.array(
    [[100, 160, 120, 150, 138, 213, 182, 213, 160, 241, 146, 270, 174, 270, 0.98]],
    np.float32,
)
MASK = np.zeros((1024, 576), np.uint8)
MASK[270:600, 190:386] = 255
FRAME = np.zeros((2880, 1080), dtype="<u2")
FRAME[:1920] = 420 + np.arange(1080) % 47
FRAME[1920:2400] = 420
FRAME[2400:] = 610
DATA = FRAME.tobytes()


class TestPtu(unittest.TestCase):
    @patch("portrait.detector")
    def test_face_gate(self, det):
        for faces in [None, np.repeat(FACE, 2, axis=0), FACE * 0.1]:
            det().detect.return_value = (None, faces)
            self.assertEqual(portrait.retouch(DATA, None, MASK)[:2], (DATA, None))

    @patch("portrait.detector")
    def test_skin_and_shape(self, det):
        det().detect.return_value = (None, FACE)
        self.assertEqual(portrait.retouch(DATA, None, MASK, 0, 0)[0], DATA)
        self.assertEqual(portrait.retouch(DATA, None, MASK * 0, 1, 1)[0], DATA)
        with patch("portrait.cv.remap", side_effect=AssertionError("shape disabled")):
            skin = portrait.retouch(DATA, None, MASK, 0.7, 0)[0]
        shape = portrait.retouch(DATA, None, MASK, 0, 0.7)[0]
        self.assertEqual(len({skin, shape, DATA}), 3)
        for output in (skin, shape):
            y = np.frombuffer(output, dtype="<u2").reshape(2880, 1080)[:1920]
            self.assertTrue(np.array_equal(y[:, :300], FRAME[:1920, :300]))

    @patch("photo.Matte")
    @patch("portrait.detector")
    def test_png(self, det, matte):
        det().detect.return_value = (None, FACE)
        matte().return_value = MASK
        with tempfile.TemporaryDirectory() as folder:
            src, out, pair = [
                Path(folder) / n for n in ["in.png", "result.png", "pair.png"]
            ]
            image = Image.new("RGB", (721, 957), (195, 127, 82))
            image.save(src)
            original = src.read_bytes()
            with patch.object(
                sys, "argv", ["photo", str(src), str(out), "--compare", str(pair)]
            ):
                photo.main()
                with self.assertRaises(SystemExit):
                    photo.main()
            self.assertEqual(original, src.read_bytes())
            result = photo.load_photo(out)
            self.assertEqual(result.shape, (957, 721, 3))
            self.assertTrue(np.any(result != np.asarray(image)))
            self.assertTrue(np.array_equal(result[:, :100], np.asarray(image)[:, :100]))
            with Image.open(pair) as check:
                self.assertEqual(check.size, (1442, 957))
                self.assertNotIn("exif", check.info)

    def test_checksum(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict("os.environ", {"LYZBCY_PTU_MODELS": folder}),
        ):
            (Path(folder) / "face.onnx").write_bytes(b"bad")
            with self.assertRaises(ValueError):
                model("face.onnx")
