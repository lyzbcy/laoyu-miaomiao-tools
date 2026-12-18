# 内部审稿底图与联网回执 · 兼容 v0.2.0

> 本页为旧版单图入口。日报默认使用[双版流程](pair.md)，本页的选题上限和固定受众只适用于旧版。

**该脚本生成两栏卡片或手机长图，仅适合内部审稿。** 群聊正式预览使用 [单题博赞式方图流程](compact-map.md)。两者共用下面来源和回执门禁。

这条链只排版。没有发送、排程、上传、浏览器和网络入口。先审稿再交给独立已授权的运营工具，不能把样图、清单或图片 SHA 当投递许可。

## 从热点到新闻

- 发现优先看 [抖音公开热榜](https://www.iesdouyin.com/share/billboard/?app=aweme&id=0)、微博站内搜索、[GitHub Trending](https://github.com/trending)、[Hugging Face Trending](https://huggingface.co/trending)。实时榜单另需留 public URL 或快照 SHA-256 作为 discovery.evidence_ref。热榜观察时间是榜单快照，不能代替事件首发时间。站内搜索和编辑精选不填榜单排名，也不能当全站排名。
- 每条沿线索打开官方发布、原库 Releases、作者更新或模型卡。可选一手发布入口：[DeepSeek 更新文档](https://api-docs.deepseek.com/zh-cn/updates)、[Google AI 官方博客](https://blog.google/innovation-and-ai/)、[火山方舟](https://www.volcengine.com/docs/82379/)。不拿点击量说效果，不拿论文或模型卡的结论说成个人实测；缺原文、原文未确认、不是近24小时变化就不出图。来源清单会保存发现方式/时点以及真实原文地址。
- 每条用 2–3 个短关键词、一个图标、一句事实，旁边给 OPC / AI 短视频博主 / AI 爱好者各一句。OPC 指单人公司。没有直接影响、证据不足，可以分别标 none/unknown；有影响也应标 inference，而非事实。不要做脱离新闻的最后总结。
- 图上区分官方新闻、站内搜索、榜单/实录排名和编辑精选。没有新闻直接空报；不要补昨天图片。广角分支图用于总览，手机图用于逐条看，文字太长会拒绝生成，不会偷偷截断。

## 跑离线样例

需要 Python 3.9+、Pillow 10+、合法可读的 CJK 字体（例如系统 Noto Sans CJK SC）。以下输入完全虚构，不联网、不调用模型，不可作为真实新闻。新输出目录必须不存在。

```sh
FONT="$(fc-match -f '%{file}' 'Noto Sans CJK SC')"
python3 scripts/render_radial.py --report examples/fictional-report.json --font "$FONT" --out /some/private/path/new-run
DIGEST_TEST_FONT="$FONT" python3 -B -m unittest discover -s tests -v
```

输出 preview.png（1440px 全览）、mobile.png（750px 手机长图）和 sources.json。图片在部署机器上由 Pillow 排版，不使用模型生成图像。图中真实来源/模型说明受下面门禁约束。水印可选：另建仓库外、仅本人可读的 visual.json，例如 `{"watermark":"示例工作室"}`。可加 `"sticker":"本地贴纸.png"`：必须和 private visual.json 同目录、为已获授权的 PNG；普通生成不读取账户或群配置。公开包绝不放入任何私人图片、名字或真实群。

## 实时受信输入

报告结构见示例。kind=live 会要求当日研究结果，且须提供由独立可信研究进程产出的回执和不对外的密钥。将模型网关实际响应的 model/provider/run ID 与完成时间记录到 research；不能写默认模型或根据期望推断。research.evidence 写 runtime-response。报告和回执必须来自本次已核对的公开网络运行，源码不负责搜网和签发回执；**未接真实研究回执则没有“已联网的真日报”**。

回执仅含 `schema=1, provider, model_id, run_id, completed_at, retrieval="public-web", report_sha256, hmac_sha256`。对完整报告的 canonical UTF-8 JSON（键排序、无空格、禁止 NaN）计算 SHA-256；再用独立签发方与渲染账户共享的 32 个随机字节对回执其余字段 canonical JSON 计算 HMAC-SHA256。保护密钥和签发入口的写权限；这证明报告与签发方绑定，不证明研究结论天然正确。签发入口仅接受实际运行结果，不能把手填模型/回执当真。回执从同一次运行保留在私有目录，密钥文件必须归渲染账号且 0600，不允许放 Git 或共享盘。CLI 加 `--research-receipt /trusted/private/run-receipt.json --research-auth-key /trusted/private/check.key`。缺回执/过期/哈希不符/前日图都不生成，不降级成冒充实时结果。一切清单仍是预览、无发送。
