---
name: lyzbcy-laoyu-video-production
description: 捞鱼风格视频制作与改版，适用于生活 vlog、真人口播、知识讲解、教学和产品/软件演示。用真实素材、视听节奏、动效、配音、封面与交付复盘形成可复用的视频流程；不替代软件开发或漫剧制作。
metadata:
  version: 0.14.29
  source: https://raw.githubusercontent.com/lyzbcy/laoyu-miaomiao-tools/main/skills/lyzbcy-laoyu-video-production/SKILL.md
---

# 捞鱼风格视频制作

面向捞鱼常用的各类视频内容，不限于软件宣传。根据题材选择实拍、口播、教学、产品演示等表达路径，以观众体验、真实素材和作者已认可的风格为准，不把软件镜头或某一期模板强套所有内容。

先读项目入口、采用版本和最新要求。局部改版只回到受影响阶段，复用已确认的表达和素材。

1. **建立证据。** 核实原素材能证明的事件，区分实录与示意。保留源文件和源时间映射，敏感画面按[隐私处理](docs/privacy.md)后再变换或输出。
2. **先验表达，再批量制作。** 确定观众为何看、能看到什么结果。方案未定时，用实际素材做一段能检验关键表达的有声样片，再锁定剪辑、字幕、动效和声音。完整新片走[制作流程与证据账本](docs/workflow.md)。
3. **验收最终产物。** 核对本次约定、事实、隐私和实际声画。需要封面时与成片分别验收。记录实际检查范围，用户采用后锁定对应版本。[导出与验收](docs/delivery.md)
4. **交付或续接投稿。** 交成片及必要重建资料。收到本次发布指令后，将已采用成片、封面、文案和同一项目账本交给 `lyzbcy-video-publish-assistant`。[交接与收尾](docs/run-summary.md)

## 按任务读取

- 改剪辑或同步字幕读[剪辑与时间映射](docs/editing.md)。配音、选曲或混音读[声音](docs/audio.md)，用户已选声音优先复用匹配缓存。普通中文旁白默认哈基米风格的曼波音色；`scripts/narrate.py` 是历史 Milora 适配，试用接口曾观察到下架并需月包，不代表当前可用，生成前先核实服务、音色和费用；下架或需付费即停，不自动购买、换声或部署本地模型。详见[默认中文配音](docs/audio.md#默认中文配音跨电脑)。用创作台画布/剪辑/打标或识别本机工具链版本时读[创作台](docs/creator-studio.md)，不复制旧画布副本进项目。
- 需要教学、系列回顾或高级动效时，再选[教学样片](docs/teaching-review.md)、[系列](docs/series.md)或[镜头案例](docs/advanced-cases.md)。研究玻璃材质、参考片动效或 MEP 时读[玻璃动效与代码式剪辑](docs/reference-motion.md)。
- 剪游戏高光、规则反转、手指互动，或 20–30 秒要卡鼓点的实况，读[游戏实况剪辑](docs/game-highlights.md)；固定 BGM 的卡点片直接套其中的按拍模板。一首歌匀速放到底、不剪歌、全片踩点的整段实况，读[整曲按拍剪辑](docs/song-grid.md)，直接套其中的整曲按拍模板。
- 找其他实现、案例或复盘方法时查[模块索引](docs/agent.md)。已有规则覆盖的问题修执行，单片参数留项目。
- 每天首次使用按[静默更新](references/update.md)后台查新。
