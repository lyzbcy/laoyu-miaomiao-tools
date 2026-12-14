# 选定平台的准备与回读

使用 scripts/channel_routes.py，Python 标准库。只处理作者选中的平台，不自动点击发布。沿用已有投稿授权、账本、AI 声明和关闭规则。一个 WebBridge 会话写操作串行。使用当前会话的 tabId，禁用其他会话并发换页。

- 知乎从 https://www.zhihu.com/creator 核对身份，从 https://www.zhihu.com/creator/manage/creation/zvideo 查历史，从 https://www.zhihu.com/upload-video 选片。已上传后核对标题（文件名可能超长）、正文、画面、领域。合成图像或动效按实际选择「添加来源」中的 AI 项并确认。宣传自己的工具时视频标记选「内容含营销信息」。实测标记可能重置，提交后的单选弹窗仍要选择并回读，确认前写尝试。列表中发布于和审核中可以同时出现，不能把成功弹窗当作完全公开。
- TikTok 从 https://www.tiktok.com/tiktokstudio 核对账号、/tiktokstudio/content 核对历史、/tiktokstudio/upload 选片。按内容决定是否标 AI。宣传自有产品时披露作品内容并选「你的品牌」。非第三方赞助勿误选「品牌内容」。核对封面、音乐使用范围、观众、时间、账号。列表最初可能显示审查中、仅自己，等候后按同一个 ID 查隐私，切勿再提交。
- 网易号 https://mp.163.com/#/video-publish 检查入驻、配额、画幅与时长。审核和 0/0 挂起。仅提供预检，不自动上传。
- 掘金 https://juejin.cn/creator/home 及文章管理页按文章处理。仅提供预检，转技术文章需与任务范围一致。
- Product Hunt 只检查已存在的 /posts/.../edit 页，处理一个产品一次发布。未经选定具体产品、权益和发布日期，不创建重复草稿、代写公开承诺或启动发布。进入 /posts/new 有新建草稿副作用。

- CSDN 仅技术内容。先读[视频上传规范](https://blogdev.blog.csdn.net/article/details/105991555)，拒绝广告、销售及软件推广稿。https://mp.csdn.net/mp_others/creation/videoUpload 选片后会进入 videoEditorial。标题上限 30、简介上限 150、标签最多 3 个，切换焦点复核校验信息。实测无单独 AI 选项，简介明示。管理页 https://mp.csdn.net/mp_others/manage/video 按标题和时间读取，审核状态不能当公开。只读命令使用 csdn，禁止调用程序化投稿步骤。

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