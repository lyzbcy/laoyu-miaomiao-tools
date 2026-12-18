# 日报图片缓存：72 小时

正式运行的终稿与预览仅放在运行用户的 `~/.local/share/laoyu-group-ai-digest/outbox/`，目录必须本人所有、权限 0700；该目录只用于本任务自有产物。发布端和渲染端使用 `ai-digest-YYYYMMDD-{final|preview}[-qq|-douyin].{png|jpg|jpeg|webp}`。平台后缀可省略。专用目录中的合法名字属于任务私有命名空间，不要将用户文件重命名并放入其中。临时文件用 .part；最终写入前刷新并关闭临时文件，然后在同目录原子替换。更新现有同名文件必须与扫描器用同一 outbox 目录描述符申请 flock 排他锁；读取后需要保活到发送完成的消费者可在图片上持有共享 flock。回归样张应使用开发临时目录，结束后由回归流程回收。受控生产预览不得放任意临时目录。

`scripts/retain_images.py` 无参数仅预演；加 `--apply` 才删除。Linux 下以非 root 运行。锚定运行用户的真实家目录，逐段拒绝软链接，不递归，不接受 CLI 自定义路径；保留硬链接、异主、非法日期名、陌生格式、未来时间戳和加锁文件。满 72 小时（最近写完的 mtime，含等于 72h）才清；新图和刚重新生成的图不会因文件名日期旧而清除。日志仅含计数。共享锁/目录锁冲突留到下一轮。日志、回执、源码、模板、Logo、精选表情、群中已发副本、素材库不属于清理范围。

在 Linux 服务器上用专门的 systemd oneshot 与 timer，每分钟第 37 秒（Asia/Shanghai）检查一次；AccuracySec=1s，Persistent=true。离线、锁冲突或服务失败会延迟实际删除，因此不要向调用者承诺物理删除恰好在 72:00:00。离线恢复后立即补跑。定时器不调用模型，也不发送群消息。部署前跑 `python3 -B -m unittest discover -s tests -p test_retain_images.py -v`；让运行用户先执行无参数预演，核实只匹配已过期的生成图。按模板适配服务用户、脚本路径和唯一可写目录，再用 systemd-analyze verify 检查。启用后分别查 systemctl is-enabled/is-active、服务退出码、下次触发、日志的 eligible/deleted/kept/busy。不要将开发机样例或整个家目录作为可写清理根。

通用 unit 示意（替换 SERVICE_USER 与 /home/SERVICE_USER）：

```ini
[Unit]
Description=Expire finalized private AI digest images
[Service]
Type=oneshot
User=SERVICE_USER
Group=SERVICE_USER
ExecStart=/usr/bin/python3 -I -B /usr/local/lib/laoyu-group-ai-digest/retain_images.py --apply
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=/home/SERVICE_USER/.local/share/laoyu-group-ai-digest/outbox
UMask=0077
```
```ini
[Unit]
Description=Check finalized AI digest image TTL
[Timer]
OnCalendar=*-*-* *:*:37 Asia/Shanghai
AccuracySec=1s
Persistent=true
Unit=laoyu-group-ai-digest-image-retention.service
[Install]
WantedBy=timers.target
```

## 强制成品登记与待发保护（优先于上文）

生产渲染必须使用 `from retain_images import publish_finalized`，调用 `sha = publish_finalized(local_render_path, basename)`。该函数拿 outbox 目录排他锁，先落随机 .part、fsync，再以 link 原子提交、不覆盖既有文件；完整图的 inode、mtime、ctime、UID 约束和 SHA256 才登记到私有 SQLite。若崩溃留下未登记的同名文件，清理器不删。勿直接 cp 后自行填账本，也勿以文件名或日期推断归属。合成样张默认在 QA 管理范围，不属于生产图片。

仅 `preview` 是不用发布的最终预览，可立即进入“已释放”状态。任何可能入队的稿子必须用 `final`，初态 pending，哪怕满 72 小时也绝不删；发布器在全部目标回执已核或在明确放弃且以后不重试、无人再使用该图片时，才调用 `release_after_delivery(basename, sha, no_pending_consumers=True)`。该接口不代查队列；如果调度器没有对应的全部回执/取消证明，不得调用。该服务不改变原好友发送器。禁止已释放图片重新入队，确有需要以新一轮独立受管件入队。只有“来源已登记 + 已释放 + 身份/哈希未变 + 文件年龄 >=72h + 文件非忙”五项均真才删。来源不明、重复、排队中、在写、替换、丢库、无法核验均保留或报错；无保证不能硬删，务必在创建后 72h 前处理未决队列。
