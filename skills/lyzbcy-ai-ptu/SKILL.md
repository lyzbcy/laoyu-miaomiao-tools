---
name: lyzbcy-ai-ptu
description: 本地处理单人近景照片和竖屏口播视频。用于 AI P图、修肤提亮、轻微小头瘦脸、平滑下颌、导出人像蒙版和检查背景直线。适合自然修饰，不处理换脸、多人精修或全身塑形。
metadata:
  version: 0.1.0
  source: https://raw.githubusercontent.com/lyzbcy/laoyu-miaomiao-tools/main/skills/lyzbcy-ai-ptu/SKILL.md
---

# lyzbcy-ai p图

先看用户点名的原片，确认要改的部位和要保留的特征。仅调肤质时保持脸型，明确要求小头、瘦脸或修下颌才开 `--shape`。仅改轮廓时把 `--strength` 设为 0。灯光、发色、背景替换和局部去物超出本工具能力。不要为展示而上传素材。

## 本机准备

在此目录运行。推荐 Python 3.12 和 curl。复用合适环境或在技能目录外建虚拟环境。首次取模型约 15 MB，脚本核验 SHA-256，缓存目录默认为 `~/.cache/lyzbcy-ai-ptu`，可用 `LYZBCY_PTU_MODELS` 指定。已有两份校验通过的权重即可离线处理。模型分开下载，使用和分发前查阅 [RVM](https://github.com/PeterL1n/RobustVideoMatting) 与 [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) 的许可。

```sh
python -m pip install -r requirements.txt
python scripts/models.py
python -m unittest discover -s tests
```

## 单张照片

用单人近景的 8 位 SDR sRGB JPEG 或 RGB PNG。检查原片是否含 HDR 增益图、透明或多帧，遇到这些格式保留原件，先明确是否接受 SDR 副本。下例中的路径替换为用户工作目录中的实际路径。输出使用新文件名。

```sh
python scripts/photo.py input.jpg clean.png --strength 0.5 --compare pair.png
python scripts/photo.py input.jpg contour.png --strength 0 --shape 0.35 --compare contour-pair.png
```

两个参数独立，取值 0 到 1。默认修肤 0.55、改形 0。按 EXIF 方向转正，等比适配计算画布，把修正量映射回原尺寸，另存不带原始元数据的 PNG。对照左原图、右修后，仅作预览。未检出单张完整近脸时停止，不交空结果。若 changed_pixels 为 0，说明没有产生可见修改。

## 单镜头口播

先按[视频接入](video.md)核对像素格式和色彩。用原镜头，在叠字幕前处理。每个镜头重开进程，时间轴和音频交给剪辑工程。视频识别失败时保留原帧。支持单独输出人像蒙版。

## 检查和交付

- 放大看眼角、鼻翼、嘴角和皮肤纹理，再回全图看耳机、发丝、下颌、肩线和门框。看不出修饰就如实说明。原片有畸变时先说明局限。
- 观察转头、低头、张嘴和手挡下巴。核对 stderr 的帧数与检出数。漏检可能造成跳变。若脸旁直线弯曲，从原件降低或关闭改形，别在失真的版本上再次修。
- 脚本检查修饰蒙版外样本。误分的人像边缘及二次编码需另验。交付新文件、对照、实际参数和未验证项。保留原件，不自动投稿。
