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

## 微博列表截断

仅用于已提交、等待回读的即时视频。列表首行完整、后文截断时保留原尝试。不要用短前缀替换批准文案。

1. 复核本次账号、母版摘要和原文。读取同账号本人作品列表，按完整首行唯一匹配，打开其规范详情地址。首行也被截断、匹配多条或缺少视频 ID 时保持待查。
2. 从详情页这条作者正文单独取值，排除评论、推荐和视频链接装饰。独立读取作者 UID、帖子 ID、视频 ID、公开范围、类型与秒数。无法独立读取的字段留待核实，不从列表复制来通过比对。
3. 在技能 scripts 目录导入 `from weibo_detail import verify_detail`。调用 `post = verify_detail(receipt, candidates, detail, uid=uid, duration=seconds)`。candidates 为 weibo_video.posts 原始返回值，detail 含 url、uid、id、media、text、visibility（公开为整数 0）、type（video）、duration。原列表摘录须为完整正文的严格前缀，详情正文须逐字一致。时长容差沿用原工具的 1.5 秒。
4. 核对成功后保存本机详情证据，复核作品时间及待查回执仍属于同一稿件，再使用原有 record_verified。校验函数仅读取传入字段，无网络、写盘或提交动作。异常时保持待查，不重新发送。合成用例仅验证字段逻辑。
