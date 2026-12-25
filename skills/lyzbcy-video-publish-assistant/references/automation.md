# 执行与断点

## 开始与续跑

每片固定 manifest 和 run-dir。同批只用一个任务 session，不同站固定各自的 tabId 与同一个 workId。已有运行先执行 `python scripts/run_status.py MANIFEST --run-dir RUN_DIR`。已核验成功的步骤跳过。提交已尝试的稿件只查回执。封面、文案或身份发生变化时重做对应核验，保留原尝试记录。

新稿先本地预检，再使用现有登录浏览器。桥接就绪只证明连接可用，仍需核对当前账号。浏览器写操作串行，始终绑定已登记的 tabId；关闭、移到别的域或用户接管时停止写入。

浏览器步骤依赖本机 Kimi WebBridge（Edge 扩展加本机服务，默认 `http://127.0.0.1:10086`，可用 `--endpoint` 改）；没有这个桥接时 `bridge_check.py` 之后的步骤都执行不了。

```powershell
python scripts/prepare_upload.py MANIFEST --output PREFLIGHT.json
python scripts/bridge_check.py --session SESSION
python scripts/publish.py MANIFEST --platform PLATFORM --session SESSION --run-dir RUN_DIR --step open
python scripts/publish.py MANIFEST --platform PLATFORM --session SESSION --run-dir RUN_DIR --step prepare
```

以下命令都用同一组参数，仅替换 `--step`。仅预检用 `dry-run`，它只读本地文件与指纹。准备顺序为视频、文案、声明、话题、设置、封面、保存、重开和核验。YouTube 另查版权与转码。

## Manifest

```json
{
  "video": "final.mp4",
  "video_sha256": "actual-sha256",
  "covers": {"4:3":"cover43.jpg","3:4":"cover34.jpg","16:9":"cover169.jpg"},
  "mode": "prepare",
  "platforms": {
    "bilibili": {
      "title":"标题","description":"简介","topics":["标签"],
      "visibility":"public"
    },
    "youtube": {
      "title":"标题","description":"说明","made_for_kids":false,
      "ai_disclosure":false,"category":"科学和技术","language":"zh-Hans","visibility":"public"
    }
  }
}
```

按当前 UI 与实际素材填写受众及 AI 声明。平台特有字段及封面比例查[平台适配](platforms.md)。本次文案有精确首句要求时设置 `required_description_prefix`。账号指定时填 `expected_account_markers`，从实际界面保存含 `platform`、`account_text`、`visibility`、`description` 的证据，运行 `check-context --evidence CONTEXT.json`。账号、tab、公开范围或文案变化，或证据超过一小时，重读当前界面。

## 门禁与提交

- **绿** 当前稿件的字段或完成标志匹配，写断点并继续。已采用且比例匹配的封面，上传后预览画面有变化即通过。脚本输出的 `visual_review: passed` 只代表这一步（`visually_reviewed: false`），保存重开后不回读封面。只有裁切异常、错图或用户要求时设 `cover_visual_required`，核对实际预览后执行 `review-covers --evidence PREVIEW`。
- **黄** 处理未完或结果待核验。有界等待或改做其他平台，沿用同一稿件。
- **红** 登录、稿件归属、控件或字段不明。保留一份局部诊断，修复后从该步恢复。用户接管时在 run-dir 的 `<platform>-state.json` 里手工标记 `human_takeover` 并只读。

核验绿灯后运行 `review-plan`。它只生成未批准模板。按本次已给的明确授权，绑定对应平台、当前视频、文案、封面和可见性指纹。素材或文案变化后重新绑定。

```json
{"approved":true,"platforms":{"youtube":{"review_fingerprint":"实际指纹","visibility":"public"}}}
```

用 `submit --authorization AUTH.json` 单次提交。实际点击前写入 `submission_attempted` 和时间。结果不明运行 `confirm`，按[无回执恢复](receipt-recovery.md)先查当前账号本期记录。小红书另有 `confirm_published`。同一分钟的列表候选需已绑定的回执 ID 才能自动通过，后台终态、公众可访问分别记录。

`run_status.py` 可追加 `--closeout-ledger LEDGER` 查看收尾待办。人工验证的终态可用 `terminal_review`（手工写入 run-dir 的 `<platform>-state.json`）记录状态、原生 ID、视频和文案指纹、证据绝对路径及哈希。证据变化时重新查验。

## 快速起传

仅用于同一台机器、已核验账号和同片同批首传。先查全局发布记录、后台同名作品和既有回执；有记录的站只回读。每批固定一个已有 run 目录，禁止换目录重试。同批只运行一个操作器。预先逐站打开空白投稿页并确认本次有上传授权。

以下是 plan.json 的结构。填入实际哈希、当前任务的 session 和 workId、每个任务标签的 ID 与该页单独一行显示的完整账号名。未涉及视频号时可省略 channels_title。

```json
{"video_sha256":"SHA256","channels_title":"换一道题还会吗？","tabs":{"douyin":{"id":11,"session":"one-task","work_id":"current-work","account":"账号甲"},"bilibili":{"id":12,"session":"one-task","work_id":"current-work","account":"账号乙"},"xiaohongshu":{"id":13,"session":"one-task","work_id":"current-work","account":"账号丙"}}}
```

```shell
python scripts/fastlane.py manifest.json run plan.json
python scripts/fastlane.py manifest.json run plan.json --stage
```

第一行离线校验锁片、封面和文案；视频号短标题含逗号会给建议并停止，须确认改稿并同步原清单。第二行才在三个已绑定的任务页并行选文件，不等待转码。账号不可见、路由改变或旧状态均转人工核验；退出码 2 时逐项读结果，其他站可能已经起传。锁只覆盖同目录。processing_pending 只表示选过文件，非上传或发布成功。用原 publish.py、相同 session 与 run 目录 inspect，核对原片、时长、转码，再继续原流程。不得删除锁重传。

有时限的批次从成片、授权俱全并开始发布准备时计时。登录、预检、选片、转码等待、回读都计入经过时间。只有图文也明确在范围内时才处理图文。详见[调度和验收](batch-pipeline.md)。

## 按需从最终母版准备手机图文

先锁定最新版完整成片 SHA256。编写 UTF-8 图文 plan：caption、cards 数组，顶层可选 `kicker`（卡片左上角的小字，由使用者自己填；脚本不内置任何账号或主题）；首卡可指定 cover（已审批封面按 3:4 派生），其余卡依次指定 title、subtitle、frame（成片秒数）、crop（原像素裁切）、lines（大字重点）、sticker（真实精选表情路径，可选）、footer。使用真实母版帧，不用旧剪辑或生成替代证据。带用户原创精选表情；关键文字和头像不贴危险区边缘，避免露其他平台字样。不改变真实数据含义。

    python scripts/prepare_image_flow.py --video FINAL.mp4 --plan PLAN.json --out IMAGE_DIR --content-id CONTENT_ID --expected-sha256 FINAL_HASH
    python scripts/prepare_image_flow.py --video FINAL.mp4 --plan PLAN.json --out IMAGE_DIR --content-id CONTENT_ID --expected-sha256 FINAL_HASH --verify-only

依赖 Pillow、FFmpeg 与 Windows 系统中文字体。输出 1080×1440 顺序 JPG、manifest.json（源成片指纹、逐图指纹、来源时间点、候选平台与形态清单，均未授权）。核验逐图和母版指纹、实际手机尺寸及平台字样。母版更新后重新生成并重新审稿，不传用旧版本授权。脚本只做本地准备；图文实际提交沿用运行手册已核验路由，单独建立形态账本和 AI 声明。候选矩阵不是平台能力验证；平台入口、账号权限、上传数量和声明控件须实际确认。未支持的形态如实记录原因，不声称完成。图文和视频状态分别回读，只有对应已批准稿件才可提交。

## 本机暂停平台

在本机的 `~/.config/lyzbcy-video-publish-assistant/queue.json` 写入 `{"paused":["x","youtube"]}` 可暂停这两个平台。按实际需要填写平台键。默认没有配置，所有平台沿用原有审核和授权。删除某个键即可手动恢复，空列表表示不暂停。配置只放在个人设备上，勿随技能包提交。

- 单稿、快速起传、批量分发、续跑和扩展脚本在写入前检查配置。暂停不撤销已有的定时稿，也不自动补发。图文通用上传命令在有暂停项时需要计划明确提供 `platform`。项目自写的上传入口也应在操作前调用 `local_queue_policy.require_active(site)`。
- 批次预检将未开始的暂停项列为 `local_pause` 或排除出可用队列。已有回执继续按原稿核对。中途暂停不能撤回已发出的请求。操作有过尝试时先核旧稿，勿通过换目录重新执行。
- 文件存在但格式有误时，修正后再执行。平台键应与清单一致。可用 `xiaohongshu`、`xhs`、`rednote` 或「小红书」指同一平台。可额外保留设备自己的备注。

## 提交前离线比对

运行 `python scripts/final_readback.py readback.json`。将已审数据写入 `plan`，把同一份草稿的实际回读写入 `observed`。两边都需要账号、标题、可见性、AI 声明和封面 SHA-256。文案、授权、排期、版权和作品身份仍按原流程另核。

```json
{
  "plan": {
    "account": "example", "title": "样片", "visibility": "public", "ai": "yes",
    "cover_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "duration": 27.8, "bytes": 1000000, "tags": ["日常"]
  },
  "observed": {
    "account": "example", "title": "样片", "visibility": "public", "ai": "yes",
    "cover_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "preview_duration": 27, "ready": true, "attempted": false, "tags": ["日常"]
  }
}
```

示例数据只用于离线测试。封面填核实预览所对应的源图摘要。标签按顺序比较，时长允许界面取整相差至多 1 秒。若页面提供字节上限，填 `observed.max_bytes`。字段不符返回非零并列出差异。缺少明确的 `attempted: false` 时只查原回执。工具只比较输入，不发起浏览器操作或授权。

## 隐藏拍摄地点

- 作者要求隐藏地点时，先核对母版与封面的门头、贴纸、镜面、对白、字幕、地名标签、文案和定位元数据。明确区分片中拍摄地和向观众征集建议的地区。保留作者要求的泛地区描述，避免主动关联商户。
- 上传完成、草稿重开和提交前均回读具体稿件。视频号看是否预选城市，选择不显示位置。快手分别核地点和同城展示。抖音核有无地点或商户关联。YouTube 核自动显示地点。控件随账号和版本变化，未看到或未验明就记录未知。如果无法满足明确的隐私约束，先停该站，继续其他已获授权的站点。
- 用同一作品 ID 回读可见范围和地点状态。平台转码标识与真实终端 HDR 回放分开记录。提交状态不明时只查原稿，区分隐藏的重试控件和实际可见错误，不能凭页面里的重试文案重新提交。
