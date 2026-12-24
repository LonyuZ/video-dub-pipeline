# 视频搬运流水线：Google 表格 → 中文配音 + 中英双语字幕

读取 Google 表格里的视频链接，逐条下载 → 语音转写 → 翻成中文 → 合成中文配音 → 烧录中英双语硬字幕，输出 1080p mp4。

## 流水线

```
pipeline/
  01_sheet.py      拉表格 CSV（失败回退 work/sheet.csv），生成 work/jobs.json
  02_download.py   yt-dlp 下载源视频 source.mp4（--http-chunk-size 10MB）
  03_asr.py        语音转写：macOS 走 mlx-whisper，Linux 走 faster-whisper，词级时间戳
  04_translate.py  整句翻译：本地 Qwen3-4B（mlx）或 DeepSeek API（OpenAI 兼容）
  05_dub.py        edge-tts 中文配音，按句对齐时间轴，输出 dub.wav
  06_render.py     ffmpeg 烧字幕 + 混配音，输出 out/<编号>_<标题>.mp4
  run.py           串起 6 步，支持 --all / --idx
```

每条视频的中间产物在 `work/<编号>_<视频ID>/`：`source.mp4`、`asr.json`、`zh.json`（双语字幕与时间轴）、`tts/seg_*.mp3`、`dub.wav`、`timing.json`、`subs.ass`、`subs_zh_en.srt`、`subs_zh.srt`、`subs_en.srt`。每步检测已有产物，可断点续跑。

## 语言规则

- 英语源：转写 → 整句译中 → 中文配音 + 中英字幕
- 西语/葡语源：先译英再译中，字幕英文列为英文译文
- 中文源（Bilibili）：保留原声，只生成中英字幕

## 本机（macOS Apple Silicon）

```bash
python3 -m venv .venv
./.venv/bin/pip install yt-dlp edge-tts mlx-whisper mlx-lm
# ffmpeg 需要带 libass 的完整版
export DEEPSEEK_API_KEY=sk-xxx      # 可选，设 TRANS_BACKEND=api 时才用
bash run_muse.sh --idx 2            # 单条
bash run_muse.sh --all              # 全量
```

## Muse 云电脑 / Linux 服务器

```bash
git clone https://github.com/LonyuZ/video-dub-pipeline.git 视频搬运
cd 视频搬运
bash setup_muse.sh                  # 装 ffmpeg、venv、yt-dlp、edge-tts、faster-whisper、Noto CJK 字体
export DEEPSEEK_API_KEY=sk-xxx
bash run_muse.sh --idx 2            # 先单条验证
bash run_muse.sh --all              # 九条全量
```

`run_muse.sh` 按 `uname -s` 自动切换两套参数：

| 项 | macOS | Linux |
|---|---|---|
| ASR | mlx-whisper `large-v3-turbo` | faster-whisper `large-v3-turbo` int8 |
| 翻译 | 本地 Qwen3-4B-4bit（`TRANS_BACKEND=mlx`） | DeepSeek API（`TRANS_BACKEND=api`） |
| 视频编码 | `h264_videotoolbox` | `libx264 -preset veryfast -crf 20` |
| 中文字体 | PingFang SC | Noto Sans CJK SC |

完整任务书见 [MUSE_TASK.md](MUSE_TASK.md)。

## 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` / `TRANS_API_KEY` | — | 翻译 API key，Linux 必填 |
| `TRANS_API_BASE` | `https://api.deepseek.com/v1` | 任意 OpenAI 兼容网关 |
| `TRANS_API_MODEL` | `deepseek-chat` | 可换 `deepseek-reasoner` |
| `TRANS_BACKEND` | 脚本按系统设 | `api` / `mlx` |
| `ASR_BACKEND` | 脚本按系统设 | `mlx` / `faster` |
| `ASR_DEVICE` / `ASR_COMPUTE` | `auto` / `int8` | 有 N 卡设 `cuda` / `float16` |
| `TTS_VOICE` | `zh-CN-YunxiNeural` | edge-tts 中文音色 |
| `VIDEO_ENCODER` | 脚本按系统设 | `libx264` / `h264_videotoolbox` / `h264_nvenc` |
| `HTTPS_PROXY` | — | YouTube 403 时走代理 |

## 已跑通的样片

`out/02_Viral AI Movies With Code Only.mp4`（154MB，1080p，442.6s，h264+aac，硬字幕）未入库，保留在本机。抽帧与配音回识别的验收记录见 `work/02_hksHwVQVc1o/check/`（同样不入库）。

## 已知问题

- 本机直连 YouTube 403 间歇出现：先 `./.venv/bin/pip install -U yt-dlp`，再换 `--extractor-args "youtube:player_client=web_safari,ios,tv"` 或走代理 / cookies。
- 源片自带黄色大字的位置会与新字幕重叠（第 2 条约 12s、80s 处）。
