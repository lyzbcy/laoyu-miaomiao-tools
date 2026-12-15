# YouTube Studio 分阶段预约

适用于简体中文桌面界面、北京时间、已审 4K 横版、已存在的播放列表。当前驱动只处理已确认含 AI、非儿童向、无付费宣传的情况。超出这些条件走已核实的其他入口，不能改声明来适配工具。

## 接入前确认

- 先按[批次调度](batch-pipeline.md)核对当期授权和文件。平台字段还需准确的 channel_id、series、ai_disclosure 和账号。封面包含已审 16:9。核对实际编码来源、授权、目标时间、账号、活动与权利状态。项目需要自行提供三项能力，下方说明其返回值。
- 任务页面在本人频道的 Studio 后台，使用当前任务专属标签。浏览器与服务端显示均需核实。不要复用上一批的 session 或登录记录。
- 该接口不创建播放列表、不购买权限、不修改旧稿、不处理 Shorts、不自动离开私享稿。它不读取账号凭证，不接受配置文件传入的脚本。本版本验证来自合成页面与原有凭据回放。真实后台有差异先停止该站。

## 项目接入

以下片段用于项目内。必须把占位函数换成项目里已核验的实现，不能直接返回常量。命令行预检保持离线。

```python
from browser import Browser
from studio_native import StudioDriver
from series_fast import dispatch

binding = (session, work_id, tab_id)
page = Browser(session, timeout=15).pin_owned(tab_id, work_id)
with page.task_view():
    youtube = StudioDriver(page, binding, probe_existing=lookup_in_studio,
                           review=review_original, save_receipt=write_and_verify,
                           category=approved_category, language=approved_language)
    report = dispatch(batch_dir, drivers={**other_verified_drivers, 'youtube': youtube},
                      state_dir=local_state, execute=current_batch_permission_verified)
```

| 函数 | 每次拿什么证据 |
| --- | --- |
| probe_existing(job) | 本人频道及原生历史、旧稿、旧上传和配额。账号按 account 返回，只有完全核实无操作的稿件才可给 status 为 clear 和 no_attempt 为真。已有稿给 existing 及 native_id。看不到不能推断没有。 |
| review(job, stage, record) | 每个阶段从原始证据单独取值，返回字典。缺任一准入项或返回非布尔真值就停止。保存审核依据到本机并防止跨批或跨账号使用。 |
| save_receipt(job, result, evidence) | 保存项目回执并核实内容与来源，一致才返回 True。同一作品的重复查询不能覆盖原证据或创建第二条稿件。回执之前不要触碰关闭按钮。 |

审核函数的三个阶段如下。

1. source 需要 source_ok、account_ok、no_submission、authorization_ok、not_for_kids 和 no_paid_promotion。核对实物和本期用途，不能靠默认值。分类、语言和播放列表来自审核结果。
2. rights 需要 rights_ok。如后台提示已声明版权，核对该条标题与版权详情、覆盖面和频道影响，明确得到允许接受该项主张后才可给 allow_unrestricted_claim。即使平台暂时没有限制观看，也可能影响收益。这些提示无法证明已获得音乐授权。
3. final 需要 account_ok、quality_ok、copy_ok、cover_ok、ai_ok、collection_ok、activity_ok、rights_ok、no_submission、authorization_ok。已经有主张时仍需 allow_unrestricted_claim。读回相同频道、同一上传、封面预览、实际文字、声明与当次授权。不得将本地清单写成平台回执。

## 等待与恢复

- 选片和就绪分开。第一次确认工作页视频 ID 后就落盘。原生进度仍在上传时占用上传名额。即使看到“已保存为私享视频”，也要等这个窗口明确显示“上传完毕”后才能让其他站使用带宽。页面可能仍在处理或检查版权。
- 调度器轮询只读状态。检查完成后在最终提交锁之外核对版权并填日期和时刻。再读一次日期、时区、时间、是否首映、处理状态与同一作品链接。一个帐号的下一集仍按顺序处理，不能并排操作两个草稿。最终按钮被挡住、状态不明或出现重复时不会试点别的按钮。
- 记录断连和操作意图。重启时只查原 ID。当前对话框还在就核对“已安排好视频发布时间”的独立回执。对话框消失时从原生管理页或经授权的只读接口找回原对象，禁止新建。字幕按同一视频 ID 复核，保留已有语言轨。
- 运行 `python -m unittest discover -s tests -p test_studio_native.py` 和 `python -m unittest discover -s tests -p test_native_binding.py` 可在本地测试。页面脚本语法检查需 Node。合成测试、历史回放和实投计时必须分开。
