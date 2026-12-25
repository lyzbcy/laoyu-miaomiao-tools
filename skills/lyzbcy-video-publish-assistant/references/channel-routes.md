# 选定平台的准备与回读

使用 scripts/channel_routes.py，Python 标准库。只处理作者选中的平台，不自动点击发布。沿用已有投稿授权、账本、AI 声明和关闭规则。身份页和编辑页各绑一个当前任务标签 ID。单页写操作串行。不可借用用户标签或依赖浏览器的当前页指针。

- 知乎从 https://www.zhihu.com/creator 核对身份，从 https://www.zhihu.com/creator/manage/creation/zvideo 查历史，从 https://www.zhihu.com/upload-video 选片。已上传后核对标题（文件名可能超长）、正文、画面、领域。合成图像或动效按实际选择「添加来源」中的 AI 项并确认。宣传自己的工具时视频标记选「内容含营销信息」。实测标记可能重置，提交后的单选弹窗仍要选择并回读，确认前写尝试。列表中发布于和审核中可以同时出现，不能把成功弹窗当作完全公开。
- TikTok 从 https://www.tiktok.com/tiktokstudio 核对账号、/tiktokstudio/content 核对历史、/tiktokstudio/upload 选片。按内容决定是否标 AI。宣传自有产品时披露作品内容并选「你的品牌」。非第三方赞助勿误选「品牌内容」。核对封面、音乐使用范围、观众、时间、账号。列表最初可能显示审查中、仅自己，等候后按同一个 ID 查隐私，切勿再提交。
- 网易号 https://mp.163.com/#/video-publish 检查入驻、配额、画幅与时长。审核和 0/0 挂起。仅提供预检，不自动上传。
- 掘金 https://juejin.cn/creator/home 及文章管理页按文章处理。仅提供预检，转技术文章需与任务范围一致。
- Product Hunt 只检查已存在的 /posts/.../edit 页，处理一个产品一次发布。未经选定具体产品、权益和发布日期，不创建重复草稿、代写公开承诺或启动发布。进入 /posts/new 有新建草稿副作用。

- CSDN 仅技术内容。先读[视频上传规范](https://blogdev.blog.csdn.net/article/details/105991555)，拒绝广告、销售及软件推广稿。https://mp.csdn.net/mp_others/creation/videoUpload 选片后会进入 videoEditorial。标题上限 30、简介上限 150、标签最多 3 个，切换焦点复核校验信息。实测无单独 AI 选项，简介明示。管理页 https://mp.csdn.net/mp_others/manage/video 按标题和时间读取，审核状态不能当公开。只读命令使用 csdn，禁止调用程序化投稿步骤。

## 视频号多集核对

1. 先搜本期标题和草稿。平台已有同名近似合集时，结合旧集内容与次序确认。不能仅去掉标点就认定为同一合集。
2. 部分编辑页限制短标题 16 字。预检报告的 copy_advisories 只提示复核，混合字符以原生提示为准。优先保留集号与主题，把目录移入正文。改稿后另存清单，按原有授权范围重新核对指纹，保留旧回执。
3. 核实位置、定时、AI 标注和可见性。遇到主页与分享卡共用一个封面的编辑器，确认两个预览和主表单都已更新。独立裁切的编辑器仍需分别核对。
4. 刚返回列表时，临时条目和服务器记录可能短暂并存。只读等待列表稳定，按账号、原文、时间和作品标识核对。若仍有多条匹配则保留现场，不重投、不删稿。合集另外重开核实顺序。

## X 英文编辑器变化

原有脚本找不到编辑器时，先确认任务标签和空白发帖弹窗。部分页面用 textarea 和 Content Disclosures 菜单，选中 Made with AI 后应在弹窗中看到对应标签。隐藏的 Retry 按钮不能证明上传失败。按原始文件名、画面、时长、可见错误及提交按钮状态核对。旧选择器失效时禁止退回全页首个 Post。提交后只读核实原帖账号、全文、视频、声明及唯一链接。

## 上传前先判定

- [Dailymotion 的预约功能](https://faq.dailymotion.com/hc/en-us/articles/360001521008-Plan-your-video-publication-with-start-end-dates)与账号等级有关。先确认 Studio 显示预约所需的高级设置。页面要求升级 Creator 时先停，不能替用户签约或改成立即公开。
- Bluesky 先验邮箱和本人的编辑器。没有原生定时入口且任务要求定时就挂起。网易号未上线或配额为 0/0 也挂起。知乎页面若明确压缩到 1080p，要求 4K 的任务应停在本地。只有本批明确允许该站压缩时才可在该条准备计划中填 allow_1080 为真。
- TikTok 的 DraftJS 编辑器若预填文件名，只在焦点、选区和默认文件名都吻合时清除一次。输入后比对实际文本、内部可见文本片段和预览。不要把默认的自有品牌选项当作第三方商业合作。预约和回执示例见[批次接口](batch-pipeline.md)。
- 快手若下拉框遗漏目标合集，先去合集管理查完全同名的条目。未公开的空合集可能只允许添加已发表的视频。暂时不能关联时只登记待补，不重复建合集或改成立即发布。
- 视频号的个人主页与分享卡分别检查预览，确认实际裁切比例及定位。YouTube 上传后的内封字幕需要到 Studio 的字幕列表另验。有自动识别轨时先核对语言与文本，保留用户原轨。字幕授权明确时只在同一个视频 ID 上增加校验过的外置字幕，完成后复查排期。

## 选型顺序

优先核对官方允许的自动视频上传、发布权限和账号资格，其次核对活跃、维护及长期可用性，再看目标人群和同题竞争。MCP、网页可用、官方视频发布 API 是三种不同能力，未获官方许可的网页辅助不能宣称无人值守或保证免限流。

## 调用

只读检查已打开的页面，例如 `python scripts/channel_routes.py tiktok --tab TAB_ID --session SESSION`。输出 account_verified=false，需单独核实。列表仅提取当前屏幕已加载的链接；listed 是后台列出，everyone 是创作者页所有人。页码、账号、受众和独立访客访问分别判断。

知乎及 TikTok 在身份和历史查重完成后，可追加 `--identity-tab 账号首页ID --prepare plan.json --ledger 本机持久账本目录`。先查已有稿件与同步记录，禁止对已上传或已尝试稿件再次准备。在新打开的空白上传页运行，首次提交前核对草稿、选择封面、声明和账号。只处理本地授权文件中的单条视频，使用平台和视频指纹独占登记上传尝试，失败后人工查原对象。不要为重试新建账本。授权文件格式如下。

```json
{"platform":"zhihu","allow_prepare":true,"account":"实际昵称","identity_page":"https://www.zhihu.com/creator","source_receipt":"本人原作品编号","video":"绝对路径.mp4","sha256":"完整小写 SHA-256","title":"标题","caption":"单段正文"}
```

TikTok 的 platform 为 tiktok，identity_page 为 https://www.tiktok.com/tiktokstudio。只在独立空白上传页准备。不会修改账号默认设置。脚本不接收授权令牌，不自动发布。发布前沿用本期 manifest 与指纹授权并写入投稿账本，遇审核、已提交和状态未知只查回执。

## 验收

`python -m unittest discover -s tests`。2026-12-14 在已登录中文网页实测两平台上传、文案、声明、单次提交、回读的独立步骤。其余三个仅预检或核实实际页面，未验收正式提交。
## Bluesky 和 Dailymotion

使用前面的只读命令，平台名为 bluesky 或 dailymotion。账号名与当前控制权需分别核实。只处理当次选中的站点。不要提交验证码、浏览器登录态、个人队列和发布回执到公开仓库。

- Bluesky 从 https://bsky.app/ 打开自己的个人资料。点击新帖文后检查邮箱确认弹窗，出现则由账号本人完成。未验证前不上传。先读作者历史，检查当前账号时长、体积和配额，不截断原片。自有产品明确开发者身份，合成内容明示。官方自动发布参考 https://atproto.com/guides/bot-tutorial 与 https://atproto.com/guides/video-handling ，需要单独授权，勿提取浏览器凭证。不得刷屏。
- Dailymotion 从 https://www.dailymotion.com/partner 进入媒体 → 视频，等待账户路由加载。页面空白、公开接口为零均不能证明无草稿。检查上传历史和过去 24 小时的用量。用户及 Starter 参考 https://faq.dailymotion.com/hc/en-us/articles/115009030568-Upload-policies-technical-specifications ，界面多选上限和每日上限分开。原始文件选择即可能产生私密草稿。
- 单片操作先登记指纹。上传 100% 后等待媒体处理完成，列表暂时少一条时用独立管理页查原片名和时长。填写标题及说明，语言搜索 Chi 选 Chinese，核对儿童、敏感、付费合作和 AI 开关 stream_altered_with_ai。付费合作按实际报酬判定。核对可见度，记录尝试后仅点一次保存。核对「视频已发布」、管理页详情 ID，再用公开查询校验作者、标题、时长及状态。无回执只查，不重传。
- 公开查询不需要浏览器或密钥。使用 python scripts/public_video_check.py dailymotion 账号ID 或 python scripts/public_video_check.py bluesky 帐号域名 。仅最近一页，未列出时不推断删除或可重发。公开元数据不代表各地都能播放。
