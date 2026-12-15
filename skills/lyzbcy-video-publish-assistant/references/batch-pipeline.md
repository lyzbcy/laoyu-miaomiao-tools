# 批次调度与回执

## 先判断能不能在目标内完成

从成片锁定、取得本批授权并开始发布准备起计时。预检、登录、上传、编辑、平台阻塞、提交和原生回读均算入经过时间。定时凭据齐全即可结束定时投递计时。未来到点公开、平台后续审核和多档转码分开跟踪。任何选中站点仍受限、待查或缺回执，都要列在结果中。

在 skill 根目录选择一个离线入口。命令不操作浏览器。

```shell
python scripts/series_fast.py "/path/to/batch" --reserve 120 --mbps 150
python scripts/batch_pipeline.py "/path/to/plan.json" --mbps 150
```

- 系列入口读取 `发布清单-已授权.json`、可选的 `扩展视频-已授权.json`、各 day 目录下的 `manifest.json` 和 `视频授权指纹.json`。X 的派生片还要与本批 `X-1080p-授权.json` 和目录中的唯一同哈希 MP4 一致。运行时不要删除或换掉原账本。
- 系列入口的 `recorded` 代表找到相符的旧记录，`candidate` 代表还需检查原生历史。需要阻止未授权改规格或受限站点时可在该批次保存 `发布限制.json`，形如 `{"scope":"hold_only","rows":[{"day":1,"platform":"zhihu","reason":"只接受较低分辨率"}]}`。此文件只有缩小范围的作用。已尝试的站点用原回执状态，不能用限制表掩盖。
- 常规入口传入列表。每行形如 `{"manifest":"episode-1/manifest.json","authorization":"episode-1/approval.json","site":"youtube","account":"示例频道","episode":"1"}`。两个文件路径相对 plan 所在目录，媒体路径相对 manifest。经本批单独批准的 X 派生稿增加 `derivative`。表格不接受程序路径或外部命令。
- 清单包含 `video`、`video_sha256`、`covers` 及 `platforms`。平台项至少填 `title`、`description`、`expected_account_markers`（唯一账号）、`visibility`、`ai_disclosure`、`publication_mode` 和 `scheduled_at`。定时取 `schedule` 和带时区的 ISO 时间，即时公开取 `immediate` 和 null。X 派生稿在这一项绑定 `quality` 与 `derivative_sha256`。
- 只接受有出处的本次明确授权。授权记录为 `approved=true`、`kind=video`，每个 `platforms[site]` 记录 `mode`、`scheduled_at`、`visibility=public` 和审核时已锁定的 `review_fingerprint`。按 gates.py 的同一算法覆盖原片哈希、平台文案和全部封面哈希。视频号另验 `confirmed_this_video`。审核凭据随清单提供时也复核其文件指纹。不得据此自动生成作者同意。
- 目标默认 600 秒。必要净上行 Mbps 等于所有要发送的文件字节数之和乘 8，再除以可上传秒数和一百万。例如 6 GB 十进制，预留 120 秒，至少需要持续 100 Mbps。用实际应用层上行速度，不填宽带套餐标称值。一个平台的限速、审核或登录都可能单独拉长总时长。预算不足时照常保留授权的规格和时刻，明确风险。不得通过提前投稿、降清晰度、缩减站点或跳过核查达标。

## 在项目内接入

普通任务用离线清单、[快速起传](automation.md#快速起传)和已有单站工具就可以工作。需要一次协调多个站点时由项目传入已验证的适配器。批次工具不读取私有登录信息，不把任意清单当程序运行。

```python
# 在已授权项目入口调用，scripts 在模块搜索路径上。
from series_fast import dispatch

report = dispatch(run_dir, drivers=verified_drivers, state_dir=local_state,
                  max_uploads=3, execute=batch_authorization_verified)
```

`local_state` 为本机固定目录，保留整个系列的 attempts.db 和进程租约。不要在同步盘、网络挂载、临时目录或不同机器同时操作同批。使用稳定的集号。第二批仍要汇入已有回执和后台记录。普通清单可直接传入 `batch_pipeline.run(jobs, root=local_state, drivers=verified_drivers, execute=True, started=start)`，起点 `start` 在最早的预检前由 time.monotonic() 记录。重开进程要基于原始墙钟记录总耗时，保留中断等待。批次清单、发布限制或 X 派生授权在执行中发生变化时，先停相关操作，复核后只继续可执行项。

每个驱动提供 `site` 和 `binding=(session, work_id, tab_id)`。同批只有一个任务组，每站独占一个任务标签。用 `Browser(...).pin_owned(tab_id, work_id)` 核实任务、页面归属及实际连通性，浏览器操作全部带标签 ID。在 `with browser.task_view():` 内操作后台页。临时视口只修复 0×0 窗口，退出恢复。桥接不支持时退回逐页操作。最终提交串行，其他步骤按站轮转，先启动审核较慢的站点，默认最多三个在传文件和四个工作线程。以下是驱动接口。

| 调用 | 必须满足的条件 |
| --- | --- |
| probe(job) | 只读查账号、历史作品、限额、画质、定时及本地旧记录。返回 account 与 status。clear 另需 no_attempt 为真，existing 转只查回执，其他值停该站。 |
| before_upload(job) | 再查空编辑器、文件及画面规格、时间范围和唯一账号，全部通过才返回 True。 |
| upload(job)、prepare(job) | 框架先持久化上传意图。只选一次文件、只填一次可确定的字段。可在上传时准备文案。每次操作有超时，不把整段平台等待放在这里。 |
| poll(job, native_id) | 只读。None 或 processing 稍后再查。transferred 为真可释放带宽槽。ready 还须证明原对象与已传完。 |
| final_check(job, native_id) | 在提交锁内重新读取当前对象。返回 ready 和全部审核标志，见代码。封面、合集、活动、版权、文案、质量、AI、批次许可和先前提交逐项核对。平台没有某个功能时须按授权范围明确判定，不能默认通过。 |
| submit(job, native_id) | 框架先持久化提交意图，再按本条稿件执行一次最终操作。不要在此处等待转码、审批或重试。 |
| readback(job, native_id) | 只查询原生结果。暂时未出现返回 None。必须核实同一条记录中的精确内容和时刻，将证据保存到项目后返回 scheduled 或 public。 |

所有非空媒体证据绑定 site、account、fingerprint、media_sha256、one_match 及已有 native_id。1.4.1 起，upload 和 prepare 继续支持无返回值。若该阶段已经看到作品 ID，改为返回 status 为 bound 的完整证据。第一个经核实的 ID 会立刻写入本机数据库，后续非空证据不得换号或丢号。同站同账号的两集不能共用一个 ID。YouTube 最终提交与回执需要完整的 11 位视频 ID。排期和回执还要有 mode、when、visibility。回执需 native_readback 为真。字段来自可见状态或已授权官方接口，不能复制计划冒充回执。回调实例和完整合成用例见 `scripts/x_native.py`、`tests/test_batch_pipeline.py`。

上传结束后还需编辑一次时，poll 可以返回 edit_ready，要求 transferred 为真、有原生 ID、当前页仍属于这一条素材。调度器立即释放上传名额，在提交锁外调用一次 finish_prepare(job, native_id)。该方法只编辑原稿，返回 status 为 prepared 的同 ID 证据，禁止上传、提交或切走页面。之后再次调用 poll。没有这一步的驱动仍可直接返回 ready。finish_prepare_s 是传完到就绪这段中的编辑用时，不要重复加总。[YouTube 接入和复核](studio-schedule.md)给出了这一方式的完整例子。

只有 YouTube 已保存的私享稿具备唯一原生 ID、媒体已传完、可离开当前页，且能用独立通道查该 ID 时，才可由驱动返回 detached，让下一条先上传。默认最多在途两集。前一条处理未结束时，后一条不能抢先提交。没有独立查询能力就留在原编辑器。该分支经合成测试，实际账号若没有对应权限不能启用。

## 查错与恢复

- 系列目录有旧操作日志（每集的 `本轮操作.jsonl`，每行应有 site）而没有对应回执时，该站进入只读核验。开了其他目录也要复用同一台机器的操作数据库。
- 先查有效上传数和最长等待站点。任何意图已写但结果不明的条目，恢复时只调用 readback，保留当时文件和原因。同一平台后续稿件暂停，其他站继续。若旧稿需要修正，在原对象上核对新指纹与授权，禁止靠重命名绕过去重。
- 离线报告的 `planning` 按账号所在站点列出字节数和时间预算。单站每次只处理一集时，五集在 600 秒内做完，平均每集最多 120 秒，登录和首条准备也要算进去。先对照真实站点周期，再判断能否通过站间并行解决。
- 实际调度的 `elapsed_s` 只算本次进程，`batch_clock.wall_s` 按整批指纹从首次启动计时，中断后延续，完整回读通过时锁定第一次完成时间。全批包含未执行或有旧回执的项时，分批回读需另外对账，不能把子集的完成时间当全批结果。更早的人工准备也要计入总耗时。
- 每条记录依次给出开始到选片、选片到首次观察传完、传完到可提交、最终排队、提交前核验、提交到原生回执的秒数。首次观察可能晚于真实传完，不能据此宣称测出了链路带宽。缺少阶段证据时相应字段留空。最终提交队列一次只占一个工作线程，其余线程可继续查询上传状态。各平台时段可重叠，不能直接累加成总时长。
- 用户需要操作时只保留相关验证页，其他站继续。最后由一个协调者收尾。诊断里不记录凭证、地址栏签名参数、私信或无关稿件。禁止为了测速重复实投。
- `scripts/schedule_checks.py` 提供 X 与 TikTok 的列表读取和匹配。X 英语新版仅在首页唯一 textarea、上海时区、已审视频和 AI 选项相符时适用。传入已绑定的 XDriver 时还要由项目提供查重、两阶段审核与回执落盘回调。旧控件仍走 extension_steps.py。TikTok 预约需完整年份表单、同一行账号与 ID、正文、时刻、受众和视频时长。封面以实际预览框为准，跨语言标签有时会颠倒长宽。音乐检查结果仅代表平台当次检查。
