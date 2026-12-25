import hashlib
import os
import subprocess
import tempfile
from pathlib import Path


def model(name):
    urls = {
        "rvm.onnx": (
            "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx",
            "88d4531297118f595bf2fd60f6f566aec2e559393802d1f436c380f0cbbd2828",
        ),
        "face.onnx": (
            "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
            "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        ),
    }
    base = Path(
        os.environ.get("LYZBCY_PTU_MODELS", Path.home() / ".cache" / "lyzbcy-ai-ptu")
    )
    base.mkdir(exist_ok=True, parents=True)
    url, want = urls[name]
    dest = base / name

    def verify(p):
        if hashlib.sha256(p.read_bytes()).hexdigest() != want:
            raise ValueError("Model checksum mismatch: " + str(p))

    if dest.exists():
        verify(dest)
    else:
        with tempfile.TemporaryDirectory(dir=base) as folder:
            tmp = Path(folder) / name
            subprocess.run(
                ["curl", "-fsSL", "--max-time", "120", "--retry", "2", url, "-o", tmp],
                check=True,
            )
            verify(tmp)
            os.replace(tmp, dest)
    return dest


if __name__ == "__main__":
    for n in ("rvm.onnx", "face.onnx"):
        print(model(n))
