# 旅行视频剪辑统一 Skill · 第一版实施方案

**目标**　用户给出实拍素材和自然语言要求，Agent 在 Windows 上交付可预览的 MP4、可继续剪辑的 Premiere 工程和工程用到的媒体。公司 Mac 可以独立完成选片、动效和交接包开发。两台机器可以在不同时间工作。

## 1. 只维护一份 Skill

`SKILL.md` 定义两个可独立执行的阶段，分别叫“准备素材”和“组装工程”。用户直接要求成片时，在已配置的 Windows 上连续执行两阶段。下面是拟建目录，本次交付的是实施方案。

~~~text
.agents/skills/vlog-edit/
├── SKILL.md                  # name、description、两阶段操作顺序、失败处理和验收条件
├── scripts/
│   └── prepare.py            # 原片时间换算、剪辑清单校验、写 SRT、调用 ffprobe 预检
└── assets/motion/            # 复用官方 Remotion 起步工程，含入口、依赖及锁文件
    └── src/Title.tsx         # 唯一自写动效组件，片头、章节、角标共用

jobs/<片名>/                  # 每次任务一个目录，可以整体换盘、换机
├── brief.txt                 # 用户的成片要求
├── media/                    # 原始实拍和本次选用的音乐，保留子目录
├── analysis/shots.json       # OpenStoryline 的整理结果，方便复核选片
├── edit.json                 # 时间轴的唯一依据
├── motion-src/               # 本片的 Remotion 源码、锁文件和使用的字体等素材
├── motion/                   # 已渲染的透明 MOV，每个包装一份
├── captions.srt              # 从 edit.json 派生
└── out/                      # Windows 写入 .prproj 和 .mp4
~~~

自写代码集中在 `prepare.py` 和 `Title.tsx` 两处。Python 使用标准库，媒体探测调用已有的 `ffprobe`。Codex 和 Cursor 共用同一份 `SKILL.md`，由 Agent 调用三个上游。脚本只设两个入口，`prepare.py finalize <任务目录>` 写派生数据，`prepare.py check <任务目录>` 在动效渲染后只读预检。Premiere 端直接使用现有 MCP 工具。本地依赖、模型缓存和 API 密钥留在各自机器。

## 2. 三个模块如何交接

| 环节 | 读取 | 写出与职责 |
| --- | --- | --- |
| OpenStoryline 理解和选片 | `brief.txt`、实拍文件、可用曲库 | 用上游会话运行 `load_media → split_shots → understand_clips`、`local_asr`、`filter_clips` 和 `group_clips`。Agent 从节点结果整理 `analysis/shots.json`，按提示词确定入选镜头和顺序。每个候选镜头保留原片标识、原片区间、画面描述、质量观察、人声区间和取舍理由。 |
| 准备阶段定稿 | 选片结果、上游节拍、成片要求 | Agent 将源文件、剪切点、包装文案及风格写入 `edit.json`。`prepare.py` 按顺序计算序列落点，把入选原声转换成成片时间，写回派生字段并生成 `captions.srt`。这一步结束后，两个下游只读这份清单。 |
| Remotion 生成包装 | `edit.json` 的 `sequence` 和 `graphics`、`brief.txt` | 用官方 Agent Skills 指导编写本片的 `motion-src/`。同一个 Composition 按条目传入文案、风格和帧数，渲染到清单指定的 `motion/*.mov`。片头可以覆盖首镜头，章节或角标可复用同一组件。 |
| hetpatel MCP 组装和交付 | `edit.json`、原片、MOV、SRT、音乐 | Windows Agent 导入媒体、按清单铺轨、加转场、设置音乐关键帧，保存工程并通过 Adobe Media Encoder 导出。Windows 组装已有任务包时，可以直接从这一步开始。 |

上游素材会话使用项目自带的启动方式和 bridge。按 `clip_id → split_shots.source_ref.media_id → load_media 原片` 回查，并映射到任务包内原文件。复用上游预览，缺少可复核画面时用 FFmpeg 按原片时间抽取代表帧。候选镜头记录代表帧的原片时间，用它确认主体、构图和曝光，再看相邻帧或短预览判断抖动。上游美学分只作辅助。音乐优先使用用户指定曲目，否则从已配置曲库选择，并用所选曲目的 `beats` 安排重点剪切，保留完整对白。 [OpenStoryline 工作流](https://github.com/FireRedTeam/FireRed-OpenStoryline/blob/main/.storyline/skills/default_editing_workflow_skill/SKILL.md) · [会话接入](https://github.com/FireRedTeam/FireRed-OpenStoryline/blob/main/.claude/skills/openstoryline-use/SKILL.md) · [镜头原片定位](https://github.com/FireRedTeam/FireRed-OpenStoryline/blob/main/src/open_storyline/nodes/core_nodes/split_shots.py) · [音乐节拍](https://github.com/FireRedTeam/FireRed-OpenStoryline/blob/main/src/open_storyline/nodes/core_nodes/select_bgm.py)

### 一份可以贯穿联调的 edit.json

下面的成片长 8 秒。首镜头有一句现场对白，片头叠在实拍上，第 4 秒随音乐切到夜景。1920×1080、25 fps 和音量值是样片参数，正式任务由提示词和素材决定。

~~~json
{
  "version": 1,
  "sequence": {"name": "入夜", "width": 1920, "height": 1080, "fps": [25, 1]},
  "shots": [
    {"clip_id": "c01", "file": "media/街头.mp4", "in_ms": 2000, "out_ms": 6000, "at_f": 0},
    {"clip_id": "c03", "file": "media/夜景.mp4", "in_ms": 1000, "out_ms": 5000, "at_f": 100,
     "transition_in": {"type": "cross_dissolve", "frames": 6}}
  ],
  "graphics": [
    {"kind": "intro", "text": "入夜", "style": "暖白细字，随街灯逐字亮起",
     "at_f": 0, "len_f": 50, "file": "motion/intro.mov"}
  ],
  "speech": [
    {"start_f": 25, "end_f": 55, "text": "看，灯亮了。"}
  ],
  "music": {"file": "media/配乐.wav", "base_db": -16, "duck_db": -26}
}
~~~

**路径**　文件路径均相对 `edit.json` 所在目录，统一用 `/`。将分析阶段的媒体标识映射到原片相对路径，同名文件保留各自子目录。Windows 导入时才解析成本机绝对路径，再记录 Premiere 返回的 `projectItemId`。

**时间**　`in_ms/out_ms` 是相对原片开头的毫秒，`at_f/start_f/end_f/len_f` 用目标序列的整数帧。区间包含起点、排除终点，`fps` 是“分子、分母”。第一版实拍按原速连续排列，用累计时长一次换算各切点并就近取整，避免逐段舍入积累误差。上游 ASR 的片段内时间先加回该片段在原片中的起点，再与入选区间求交并平移到序列。同一句原声若在原片 `3000–4200 ms`、选段从 `2000 ms` 起，落到样片即为 `25–55` 帧，SRT 显示 `1.000–2.200` 秒。`speech` 同时驱动字幕和对白时的音乐压低。没有对白时保留空数组，组装阶段跳过字幕建轨和音乐避让。 [上游 ASR 实现](https://github.com/FireRedTeam/FireRed-OpenStoryline/blob/main/src/open_storyline/nodes/core_nodes/asr_node.py)

**轨道与动效**　V1 放原片、A1 留同期声、V2 放包装、A2 放音乐，字幕单独建原生字幕轨。首版音乐从曲首和序列零点开始，截到成片末尾，选曲时检查长度。包装使用带透明通道、无音轨的 ProRes 4444 MOV。用户可在 PR 移动或隐藏包装，改包装内部文案、字体或动画时修改随包的 `motion-src/` 再渲染。 [Remotion 官方 Skills](https://github.com/remotion-dev/skills) · [透明视频渲染参数](https://www.remotion.dev/docs/transparent-videos)

## 3. 公司 Mac 开发，做到可直接带回家

1. **建立真实样片。** 取三条短素材，其中一条有一句清楚的中文原声，一条夜景可用，一条明显失焦或抖动。再选一段足够长、在第 4 秒附近有明显节拍的音乐。两条入选原片在剪点前后都留出叠化所需的余量。写下 8 秒旅行短片的要求。
2. **跑通准备阶段。** 在 Mac 配置 OpenStoryline 的 Python 环境、LLM/VLM、ASR 和 FFmpeg，按上述节点跑通一次。检查两个入选镜头都能定位到原片，被排除镜头有理由。根据代表帧和提示词在 Remotion 起步工程中生成本片设计。渲染片头，在实拍底图上检查透明边缘、中文字体和动效时长。
3. **预检后冻结交接包。** `prepare.py` 核对路径可解析、源出入点在媒体时长内、V1 连续、字幕和包装在序列范围内。通过 `ffprobe` 核对 MOV 为 50 帧、含 Alpha、无音轨，再核对 SRT 首句。把任务包复制到另一个本地根目录，在新位置再做一次只读预检，随后带走 Skill 和整个 `jobs/<片名>/`。Mac 上到此即可收工。

## 4. 家中 Windows 联调，分两次证明

1. **首次配置真机。** 在同一 Windows 用户桌面准备 Premiere Pro、Adobe Media Encoder、Node.js 20+ 和 `ffprobe`。首轮固定 `adobe-premiere-pro-mcp@1.2.11`。按上游执行 `premiere-pro-mcp --install-cep`，重启 PR，打开并启动 `Window > Extensions > MCP Bridge (CEP)`，核对 bridge 目录。执行 `premiere-pro-mcp --doctor`，让 Agent 调 `verify_premiere_connection` 并读到实际序列。准备匹配样片的 `.sqpreset` 和 H.264 `.epr`，预览片需显示字幕时在导出预设启用烧录。预设路径只在 Windows 本机解析。 [MCP 安装说明](https://github.com/hetpatel-11/Adobe_Premiere_Pro_MCP/tree/v1.2.11#install) · [建序列接口](https://github.com/hetpatel-11/Adobe_Premiere_Pro_MCP/blob/v1.2.11/src/tools/domains/sequence.ts)
2. **先用 Mac 冻结包测 Premiere。** 只执行“组装工程”。创建新的工程和匹配帧率的序列，回读分辨率和帧率后，按完整路径导入媒体。用 `add_to_timeline_batch` 把 `at_f × fps分母 / fps分子` 传给 `time`，把原片 `in_ms/1000` 和 `out_ms/1000` 同时传给 `sourceInPoint/sourceOutPoint`。分批放原片、无声包装和音乐，检查每条返回值。在第二个视频片段的起点调 `add_transition_to_clip`，传入本机可用的叠化名称和 `6/25` 秒时长，用导入的 SRT 调 `create_caption_track`，用 `setup_ducking` 在 A2 写关键帧。该接口取音乐源时间，按本版零点约定可直接用对白的序列秒数。保存 `out/入夜.prproj`，再调用 `export_sequence`。 [时间轴工具](https://github.com/hetpatel-11/Adobe_Premiere_Pro_MCP/blob/v1.2.11/src/tools/domains/timeline.ts) · [转场工具](https://github.com/hetpatel-11/Adobe_Premiere_Pro_MCP/blob/v1.2.11/src/tools/domains/effects.ts) · [音频工具](https://github.com/hetpatel-11/Adobe_Premiere_Pro_MCP/blob/v1.2.11/src/tools/domains/audio.ts) · [导出工具](https://github.com/hetpatel-11/Adobe_Premiere_Pro_MCP/blob/v1.2.11/src/tools/domains/export.ts)
3. **验收工程和成片。** 等 AME 完成，用 `ffprobe` 确认 MP4 有画面和声音，视频长度为 200 帧、容差 1 帧。播放检查前 2 秒片头透明、约第 4 秒有 6 帧叠化、对白清晰且音乐在对白后恢复、中文字幕同步可见。关闭并重新打开工程，确认无离线媒体、实拍剪点可向外延长、字幕可改字、V2 可移动、A2 有音量关键帧。转场若只返回 `accepted_unverified`，以时间轴与导出画面核实。导出返回 `queued` 时继续等成片。
4. **再证明 Windows 能独立从原片出片。** Premiere 通路通过后，在 Windows 补齐 OpenStoryline 和 Remotion 的上游依赖。在新的任务目录中仅放同一份原始素材、音乐和 `brief.txt`，让 Agent 连续执行两个阶段。将实际时间轴与本轮生成的 `edit.json` 比对，按同样的时长、内容和可编辑性要求验收。记录通过时的 PR、AME、MCP、OpenStoryline 和 Remotion 版本。此轮通过后，Mac 就只是开发机。

**分机排错**　素材、字幕时间或包装有误，在 Mac 修准备阶段并重发相应文件。导入、轨道、转场或导出有误，保留同一份 `edit.json` 在 Windows 复现，记录失败工具、输入和宿主返回。批量写入部分成功时先回读轨道。需要重建时用新序列和新输出名，保留已人工调整的版本。最终交付整个任务包，工程重开时才能继续引用原片、音乐和包装。
