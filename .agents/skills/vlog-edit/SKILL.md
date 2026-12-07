---
name: vlog-edit
description: 将实拍素材和中文成片要求整理为可移动的剪辑清单，渲染 Remotion 包装，并可在 Windows 上用 Premiere MCP 组装可编辑工程。
---

# 实拍粗剪

只要求准备素材时，在交接包预检通过后结束。收到已准备好的任务包时，直接从组装工程开始。完整成片依次执行两阶段。

## 准备素材

1. 以任务目录为根，在 `brief.txt` 保存本片要求，在 `media/` 保留原片和选中的音乐。仓库根的 `sh fetch-upstreams.sh` 可以恢复固定上游。已配置模型 API 的环境可按 `third_party/OpenStoryline/.claude/skills/openstoryline-use/SKILL.md` 启动会话。使用当前 Agent 模型时，执行下方的本机回调步骤。请求只运行素材节点，取同一会话的实际节点产物，不要把默认回退、演示输出或模型自述当成分析结果。
2. 执行 `load_media`、`split_shots`、`understand_clips`、`local_asr`、`filter_clips`、`group_clips`。按曲库实际条目运行 `select_bgm` 取得重拍，兼顾叙事顺序与对白完整性。通过 clip_id、source_ref.media_id 和原始媒体信息回查原片。按候选镜头保存代表帧的原片时间，通过相邻帧或短预览检查抖动。无可用语音与语音识别失败要分别记录。
3. 写 `analysis/shots.json`，顶层 `clips` 数组每项含 `clip_id,file,start_ms,end_ms,speech`，并保留 `media_id,frame_ms,description,quality,reason` 和会话或产物标识。源区间和代表帧均为原片毫秒。将 ASR 的句内区间加上该切片的原片起点一次，写成 `speech:[{start_ms,end_ms,text}]`，无对白写空数组。
4. 根据 brief 与选片结果写 `edit.json`。字段和样例见仓库根 `IMPLEMENTATION_PLAN.md`。首版原速、零点起乐。shots 按成片顺序，给叠化留足余量。路径相对任务目录，统一用正斜杠。运行 `python3 scripts/prepare.py finalize <任务目录>`（脚本路径相对本 Skill），脚本生成 at_f、speech 和 captions.srt。
5. 将 `assets/motion` 复制到任务的 `motion-src`。读取上游 `third_party/remotion-skills/skills/remotion-best-practices/SKILL.md`，根据本片 brief 和 graphic.style 修改 Title.tsx。以临时副本为渲染工作目录，运行 `npm ci`。逐条把 `{"sequence": edit.sequence, "graphic": g}` 写为临时 JSON，运行下列命令。用绝对路径传入该临时文件和本次 MOV 输出位置。字体随锁文件还原。更换字体时也将新字体及许可保留在项目中。

~~~sh
npx --no-install remotion render src/index.ts Title "$OUTPUT" --props="$PROPS" --codec=prores --prores-profile=4444 --pixel-format=yuva444p10le --image-format=png --muted
~~~

6. 在实拍上合成中间帧，检查中文笔画、透明边缘和可读性。执行 `python3 scripts/prepare.py check <任务目录>`，把任务包复制到另一根目录，再执行同一只读检查。将源码、锁文件、清单、SRT、原片、音乐和已渲染 MOV 一起交接。

## 直接使用当前 Agent 模型

OpenStoryline 的官方网页客户端会校验 LLM/VLM 的地址和 key。本 Skill 的 `scripts/analyze.py` 将上游 sampling 请求交给正在执行任务的 Agent。Agent 需要能读图片、写本地文件，并且能让子进程在工具调用之间继续运行。用户无需提供模型 API key。语音识别仍在本机运行，首次使用需下载模型。

- 以仓库根的 `third_party/OpenStoryline` 为当前目录，准备 Python 3.11 虚拟环境，按上游 requirements 安装依赖并下载官方 models、resource。此版本在 Mac 实测需将 `langgraph-prebuilt==1.0.7` 和 `torch==2.11.0` 与 requirements 一起安装。FFmpeg 和 ffprobe 应在 PATH 中。
- 使用该虚拟环境的 Python。让 PYTHONPATH 包含上游根目录及 src 目录（Mac 用冒号、Windows 用分号分隔）。启动 `python <Skill>/scripts/analyze.py serve`，默认使用上游配置的曲库。brief 指定配乐时追加 `--music <音频绝对路径>`。
- 第二个进程以相同工作目录执行 `python <Skill>/scripts/analyze.py run <任务目录> <新的临时运行目录>`。默认连接回环端口 8001，需要换端口时分别指定 serve 的 --port 和 run 的 --url。临时运行目录放在任务包外。
- 进程每次输出 request 目录，读取该目录的 prompt.txt 和其中列出的 JPEG，按当前 brief 作答。明确要求排除失焦或限制成片时长时，依 brief 从合适的镜头中选片。将答案写入同目录的 reply.json，文本答案编码为 JSON 字符串，结构化答案按节点所需 JSON 结构。写到临时文件再改名，以便监听进程一次读全。等待下一请求直至进程成功退出。
- 从运行目录读取 load_media、split_shots、understand_clips、filter_clips、group_clips、select_bgm、local_asr 的 JSON 和 session.txt，依上文整理到任务包。用原片流时长校正切片末端的封装舍入差。对白需要截短时，使用 ASR 逐字时间配合原声复核，仅保留实际听到的文字。首次下载 FunASR 权重遇到缓存锁超时时，等权重就绪后在原 run 命令追加 --retry-asr，沿用同一会话的切分结果。任务结束后关闭本次启动的本机服务。

## Windows 组装工程

1. 在已打开的 Premiere CEP Bridge 上运行 `verify_premiere_connection`，用本机 .sqpreset 创建新序列并回读分辨率和帧率。将任务内相对路径解析成本机绝对路径后导入，按完整路径与 projectItemId 对应。
2. 用 `add_to_timeline_batch` 按媒体类型分批铺 V1/A1 实拍同期声、V2 无声包装、A2 音乐。time 用 at_f / fps，源出入点用毫秒除以 1000，音轨和视频轨各自从 0 编号。将音乐截到序列末尾。按 transition_in 用 `add_transition_to_clip` 添加叠化。读取单条结果核对实际轨道，部分成功时在新序列重建或只补缺失项。
3. 有对白时导入 SRT 并调用 `create_caption_track`，按 speech 和 music 音量用 `setup_ducking` 设置关键帧。保存到 out 下的新工程文件，用本机 H.264 .epr 调 `export_sequence`。等待可解码的 MP4。核实字幕、叠化和同期声，重新打开工程检查素材在线、字幕可改、包装可移动及剪点可延长。
