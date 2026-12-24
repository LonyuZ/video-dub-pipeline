# Muse 任务：表格视频 → 中文配音 + 中英双语字幕

目标：读 Google 表格里的 9 条视频链接，逐条下载、转写、翻成中文、合成中文配音、烧中英字幕，输出 mp4 到 `out/`。

适用环境：Meta Muse 的 Secure VM（Ubuntu Linux x86_64，2 vCPU / ~7.7GB RAM / 100GB 磁盘）。Muse 没有 SSH 入口，所有操作在它自己的云电脑里通过对话完成；把下面「给 Muse 的开场指令」整段贴进 Muse 对话即可。

## 给 Muse 的开场指令

```
在你这台 Linux 云电脑里执行以下任务，全程不要问我要不要继续，遇到小错自己修，最后汇报每条视频的状态和 out/ 里的成品路径。
1. git clone https://github.com/LonyuZ/video-dub-pipeline.git 视频搬运 && cd 视频搬运
2. 翻译用 DeepSeek API，key 是我下面给你的（或我写进 .env）。把它 export DEEPSEEK_API_KEY=... 或写进项目根目录 .env（一行 DEEPSEEK_API_KEY=sk-...）。
3. bash setup_muse.sh
4. bash run_muse.sh --idx 2   （先单条验证，约 5 分钟）
5. 成功后 bash run_muse.sh --all   （9 条，约 1.5–2 小时；中途断了重跑同一命令会断点续跑）
6. 汇报：每条 out/*.mp4 的时长、大小；失败条目贴最后 30 行日志。
注意：这台机器只有 7.7GB 内存，不要并行跑多条，串行即可。
```

## 获取代码

项目在 GitHub：https://github.com/LonyuZ/video-dub-pipeline

```bash
git clone https://github.com/LonyuZ/video-dub-pipeline.git 视频搬运
cd 视频搬运
```

## 执行步骤

1. 执行初始化（一次即可）：
   ```bash
   bash setup_muse.sh
   ```
2. 设置翻译 API key（DeepSeek，OpenAI 兼容接口），二选一：
   ```bash
   export DEEPSEEK_API_KEY=sk-xxx
   # 或写进项目根目录 .env（已 gitignore）
   echo 'DEEPSEEK_API_KEY=sk-xxx' > .env
   ```
3. 先单条验证（第 2 条，已跑通过）：
   ```bash
   bash run_muse.sh --idx 2
   ```
4. 验证通过后跑全量：
   ```bash
   bash run_muse.sh --all
   ```

## 产物位置

- 成品：`out/<编号>_<标题>.mp4`（不入库，运行后生成）（1080p，h264 + aac，硬字幕）
- 单条中间产物：`work/<编号>_<视频ID>/`
  - `source.mp4` 源视频，`asr.json` 词级转写，`zh.json` 双语字幕与时间轴
  - `tts/seg_*.mp3` 配音分句，`dub.wav` 配音整轨，`timing.json` 对齐表
  - `subs.ass`、`subs_zh_en.srt`、`subs_zh.srt`、`subs_en.srt`

## 断点续跑

每一步都会检测已有产物并跳过：`source.mp4` 存在跳过下载，`asr.json` 存在跳过转写，`tts/seg_*.mp3` 存在跳过合成。中断后重跑同一条命令即可续上。

## 环境要求

- 系统：Linux x86_64，Debian/Ubuntu，有 sudo；Python 3.10+；ffmpeg 带 libass（`ffmpeg -filters | grep ass` 能看到 `ass` 滤镜）
- 内存：≥8GB（faster-whisper large-v3-turbo int8 约 2GB）
- 硬盘：≥15GB 可用
- 网络：能访问 docs.google.com、youtube.com、bilibili.com、speech.platform.bing.com、api.deepseek.com
- 有 GPU 时设 `ASR_DEVICE=cuda`、`ASR_COMPUTE=float16` 可提速 5–10 倍

## 语言处理规则

- 英语源：Whisper 转写 → LLM 整句译中 → 中文配音 + 中英字幕
- 西语/葡语源（第 7、8 条）：先译成英文，再译成中文，字幕英文显示英文译文
- 中文源（第 5、6 条 Bilibili）：保留原声，只生成中英字幕（中文原句 + LLM 译英）

## 已知故障与处理

- yt-dlp 报 `HTTP Error 403: Forbidden`：YouTube 对云机房 IP 或过期直链拒绝。处理顺序：
  1. 加 `--cookies-from-browser` 或导出 cookies.txt，在 `pipeline/02_download.py` 的 cmd 里追加 `--cookies cookies.txt`
  2. 换客户端：`--extractor-args "youtube:player_client=web_safari,ios,tv"`
  3. 走代理：`export HTTPS_PROXY=http://user:pass@host:port`
  4. 更新 yt-dlp：`./.venv/bin/pip install -U yt-dlp`
- edge-tts 合成失败：脚本内置 4 次重试；仍失败则检查能否访问 `speech.platform.bing.com`，或换音色 `export TTS_VOICE=zh-CN-XiaoxiaoNeural`
- 字幕字体缺失：`fc-list :lang=zh` 为空则重装 `fonts-noto-cjk`

## 预计耗时

- 单条 7–8 分钟视频：约 4–5 分钟（不含下载）
- 全量 9 条约 5.5 小时素材：约 1.5–2 小时，主要看下载速度和机器性能

## 交付给 Muse 的文件清单

| 文件 | 用途 |
|---|---|
| `setup_muse.sh` | 云电脑一次性装依赖（ffmpeg、Python venv、yt-dlp、edge-tts、faster-whisper、Noto CJK 字体） |
| `run_muse.sh` | 统一入口，自动设置 Linux 参数（libx264、Noto Sans CJK SC、faster-whisper） |
| `MUSE_TASK.md` | 本说明，直接作为 Muse 的任务书 |
| `pipeline/*.py` | 六步流水线，已同时支持 macOS(MLX) 与 Linux(CTranslate2) |
| `work/sheet.csv`、`work/jobs.json` | 表格快照与解析好的 9 条任务，拉取失败时自动用缓存 |

## 可选环境变量

- `TTS_VOICE`：中文音色，默认 `zh-CN-YunxiNeural`
- `ASR_DEVICE=cuda`、`ASR_COMPUTE=float16`：有 NVIDIA GPU 时开启
- `VIDEO_ENCODER=libx264`：默认；有 NVENC 可设 `h264_nvenc`
- `TRANS_API_MODEL=deepseek-chat`：可换 `deepseek-reasoner` 或任何 OpenAI 兼容模型
- `TRANS_API_BASE`：可指向自建网关或 OpenRouter
- `HTTPS_PROXY`：YouTube 403 时走代理
