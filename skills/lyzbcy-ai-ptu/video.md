# 在剪辑工程里处理单人近景

脚本只读写裸帧。输入与修图输出均为 1080 × 1920、有限范围、平面 yuv420p10le，每帧 6,220,800 字节。人像蒙版模式输出 576 × 1024、gray8，白色对应前景。先查源片的旋转、尺寸、帧率、位深、传递函数、色域、矩阵和范围。原片是 SDR 就按 SDR 交付。不要只改信号标记来制造 HDR。

下面是一个限定为 30 fps、方形像素、无旋转、视频与音频从零起、BT.2020 HLG 的单镜头示例。确认输入已经具备上述规格。使用支持管道失败检测的 Bash，示例用无损 FFV1 暂存短段，长片请按磁盘预算接入原工程编码器。先试两秒，核对后再处理整段。

```bash
set -o pipefail
ffmpeg -hide_banner -i shot.mov -map 0:v:0 -frames:v 1 -f null -
ffmpeg -v error -i shot.mov -map 0:v:0 -t 2 -fps_mode passthrough -pix_fmt yuv420p10le -f rawvideo - |
  python scripts/portrait.py --strength 0.5 --shape 0 |
  ffmpeg -v error -n -f rawvideo -pix_fmt yuv420p10le -video_size 1080x1920 -framerate 30 -i - -i shot.mov -map 0:v:0 -map '1:a:0?' -t 2 -vf setparams=range=limited:color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc -c:v ffv1 -color_primaries bt2020 -color_trc arib-std-b67 -colorspace bt2020nc -color_range tv -c:a copy -map_metadata -1 -map_chapters -1 preview.mkv
```

只要蒙版时，用 `python scripts/portrait.py --matte-only` 替换中间步骤，并将接收端的像素格式设为 gray、尺寸设为 576x1024，移除 setparams 滤镜、HLG 和音频参数。不要把 MP4 容器直接传给 Python。

每次切镜都重置蒙版时序与人脸跟踪。彩色检测和蒙版使用降采样代理，修饰回写到十位平面。参数从低强度试起，尤其检查侧脸下颌旁边的背景纹理。视频模式不自动裁切多人画面，避免用在合照、镜面双人或分屏上。交付前逐段核帧数、音画同步和最终编码文件的实际色彩标签。未用 HDR 屏检查时写明。
