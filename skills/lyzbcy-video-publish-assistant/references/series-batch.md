# 连续期发布

新批次先执行 `python scripts/series_fast.py 批次目录`。这条命令核对两份清单、一次性处理重复文件、读恢复锁并估算带宽。正式调用使用 [批次调度](batch-pipeline.md) 的 dispatch 入口。下方是旧版八平台模板的兼容操作，仅配套原项目脚本使用，不与新批次调度并用。

```powershell
python scripts/series_batch.py status --project "<项目根目录>" --run "work/publish/<批次>"
python scripts/series_batch.py run --project "<项目根目录>" --run "work/publish/<批次>"
```

单平台使用 `--platform weibo` 等平台键。只读模式输出各状态的数量和待处理项，无需加载长回执。运行模式按平台连续处理集数，跳过已受理和结果待查的条目，输出剩余项。项目提供对应平台的上传适配器和账号配置，发布助手提供查重与接口模块。

| 环节 | 运行方式和证据 |
| --- | --- |
| 微博 | 项目传入已核对账号、UID、4K母版指纹、时长与本期即时授权。weibo_video.py 经原生编辑器单次发送，用同源本人作品列表读回公开状态、正文、帖子ID、视频ID和时长。 |
| YouTube | 已有私享稿件通过 Studio 版权、合集和声明核查后，有匹配频道的 OAuth 写权限时走 youtube_existing_schedule.py 的 videos.update，再用 videos.list 核对 publishAt。接口分支有离线回归；本系列正式回执来自 Studio。 |
| 抖音、小红书、快手 | 上传和定时使用已验证的创作者页适配器，原生列表核对本条作品、时间与受理状态。 |
| B站、视频号 | B站保留 BV 号，后续核查该稿的定时与 4K 转码。视频号在上传前规范短标题，保留原生受理回执。 |
| X | 读取本批画质授权，在当前编辑器核对媒体 Ready、日期和 AI 声明。提交后查 Scheduled 的唯一正文行、日期及时长。待查条目保持只读。 |

回流时记录具体步骤使用的通讯方式、身份条件、返回字段和失败后的行为。模拟用例与真实投稿回执分别标注。公开包只带通用代码，实际账号标识、文案、素材和发布凭据均留在本期项目。
