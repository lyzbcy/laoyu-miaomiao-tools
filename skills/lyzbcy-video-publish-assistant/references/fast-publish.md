# 多平台批次准备

新任务优先看[批次调度](batch-pipeline.md)。本页兼容已有的一次性 worker，没有独立的持久化尝试记录，必须由 worker 自己维护。

在 scripts 所在的 Python 路径使用下面的调用。每行代表一条视频在一个平台的投递任务，包含 platform、video_sha256、session、upload_attempted 与 submission_attempted。两项 attempted 必须从已落盘回执合并读取。批次开始前查本地登记与原生作品，已核实完成的行无需入队。

```python
from fast_publish import platform_queues
report = platform_queues(rows, verified_platform_worker, workers=3)
```

verified_platform_worker 是调用者已有的单平台适配函数，使用一个任务会话并给每行传入 work_id 和 tab_id，同站保持同一标签，异站不能共用标签，执行原有身份、授权、素材、封面、合集、公开范围和回执门禁。仅在已验收时返回 True。队列本身不授权、不操作网页。缺少显式标签绑定时会拒绝共用一个会话，重复的同片同平台也会被拒绝；一处待确认会挂起该平台的后续行，其他平台继续。提交前落盘，一旦提交结果不明只做原生回查。

抖音管理页跳转可能带旧列表。先用作品标题、正文、时长锁定候选，回读作品 ID 字符串、合集、公开状态后才记录链接。数字型 ID 可能丢精度。不要把旧列表里的一条相似记录或上传进度当作发布成功。

本期验证了四个平台的原生合集控件。微信视频号有两个近名合集，优先使用完全匹配项。快手的合集名后可能附带作品数，按第一行匹配。快手提交控件当前是带主按钮样式的 div，先校验唯一可见、可用，再写提交记录并点击。小红书上传后优先检查新缩略图，旧裁剪器保留原流程。YouTube 用频道 ID 避免昵称变化导致的等待。缩略图只能在平台支持的入口设置。

运行 python -B -m unittest discover -s tests 验证队列、身份、合集绑定、单次点击与历史门禁。
