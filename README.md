# BiliVideoNode

把 B 站上**有讲解的视频**（网课、公开课、讲座、播客、录屏教程等）自动整理成带时间锚点和关键截图的 Markdown 复习笔记。不局限于 PPT，只要能听到讲解就能转。安装后的命令是 `videonote`。

## 功能特性

- 🎙️ **字幕优先，Whisper 兜底**：优先下载 UP 主 / CC / AI 字幕；没有字幕时用本地 Whisper 转写，输出带时间戳的文本
- 🖼️ **关键画面自动截取**：定时抽帧 + 感知哈希去重，PPT 翻页、白板推导、代码演示都能截到，用 `--frame-interval` / `--slide-threshold` 调节疏密
- 📝 **结构化复习笔记**：一句话主旨、知识地图、时间锚点正文、术语表、复习自测题，以及老师视角的本讲总结；长视频自动 map-reduce 分段总结
- 🧩 **多 P / 分集支持**：同系列不同 P 自动归档到 `notes/<系列标题>/P09 分集标题/`；用 `--p 1,3,5-8` 或 `--p all` 可一次批量处理多个 P
- ⚡ **全流程缓存**：转写稿、画面截图、分段笔记落盘，换模型重跑不用重新下载/转写
- 🔌 **模型自由**：任意 OpenAI 兼容接口，默认 DeepSeek，也可换 OpenAI、Kimi、通义、Claude 等
- 🎛️ **可控开关**：`--no-summary` 只转写、`--no-slides` 不截图、`--keep-video` 保留视频、`--out` 自定义输出目录
- 🖥️ **本地 Whisper 加速**：Apple Silicon 走 MLX，其它平台走 faster-whisper

## 适用场景

| 适合 | 不适合 |
|---|---|
| 网课 / 公开课 / 考研课 / 编程教程 | 无讲解、纯 BGM 的音乐视频 |
| 讲座、分享会、技术演讲 | 主要靠画面、没有语音说明的视频 |
| 访谈、播客（视频版） | 需要逐帧精读画面的视频（本工具只做去重截图） |
| 录屏教程、代码演示、软件操作 | |
| 会议 / 课程回放 | |

## 工作流程

```
B站视频 ──┬── 有字幕 → 直接下载（跳过转写）
          └── 无字幕 → 下载音频 → Whisper 转写
                     ↓
        下载视频(≤720p) → 定时抽帧 → 感知哈希去重 → 关键画面截图
                     ↓
        大模型总结（短材料单次 / 长材料 map-reduce）
                     ↓
        notes/<视频标题>/          # 多 P 视频为 notes/<系列标题>/P09 分集标题/
          ├── note.md         # 结构化笔记（时间锚点、知识地图、术语表、复习题、老师视角总结）
          ├── transcript.txt  # 带时间戳的完整转写稿
          └── slides/         # 去重后的关键画面（PPT/白板/演示画面）
```

## 安装

要求：Python ≥ 3.10、ffmpeg。

```bash
# ffmpeg：macOS
brew install ffmpeg
# ffmpeg：Debian / Ubuntu
sudo apt install ffmpeg
# ffmpeg：Windows（或到 https://ffmpeg.org 下载后加入 PATH）
winget install Gyan.FFmpeg
```

从源码安装（可编辑模式，推荐）：

```bash
git clone https://github.com/shijingxing/BiliVideoNode.git
cd BiliVideoNode
python3 -m venv .venv
source .venv/bin/activate        # Windows 用 .venv\Scripts\activate
pip install -e .
```

Apple Silicon 会自动安装 `mlx-whisper`（转写走 GPU 加速），其它平台安装 `faster-whisper`。

## 配置

```bash
cp .env.example .env
```

编辑 `.env`，填入一个 OpenAI 兼容接口的 Key（默认 DeepSeek）：

| 变量 | 说明 |
|---|---|
| `OPENAI_API_KEY` | API Key（DeepSeek 在 https://platform.deepseek.com 申请） |
| `OPENAI_BASE_URL` | 接口地址，默认 `https://api.deepseek.com/v1` |
| `VIDEONOTE_MODEL` | 模型名，默认 `deepseek-chat` |
| `VIDEONOTE_MAX_TOKENS` | 单次输出上限，默认 8192 |
| `VIDEONOTE_CHUNK_CHARS` | 长视频分段字数，默认 15000 |

其它兼容服务示例：OpenAI（`https://api.openai.com/v1` + `gpt-4o-mini`）、Kimi、通义千问、
Claude（OpenAI 兼容端点 `https://api.anthropic.com/v1/`）。

## 使用

```bash
# 最简：BV 号或完整链接都可以
videonote BV1xx411c7mD

# 会员 / 需要登录的视频，先从浏览器带 Cookie
videonote "https://www.bilibili.com/video/BV1xx411c7mD" --cookies-from-browser chrome

# 分 P 视频：链接带上 ?p=N
videonote "https://www.bilibili.com/video/BV1xx411c7mD?p=3" --cookies-from-browser chrome

# 只要转写稿，不调用大模型（不产生 API 费用）
videonote BV1xx411c7mD --no-summary

# 不截取画面，速度更快
videonote BV1xx411c7mD --no-slides

# 保留抽帧用的视频文件（默认抽帧后自动删除）
videonote BV1xx411c7mD --keep-video

# 忽略缓存，全部重做
videonote BV1xx411c7mD --force

# 一次处理多个 P（逗号分隔，支持范围）
videonote BV1Wv411h7kN --p 1,9-12

# 处理该系列全部 P
videonote BV1Wv411h7kN --p all
```

常用参数：

| 参数 | 说明 |
|---|---|
| `--out DIR` | 输出根目录，默认 `./notes` |
| `--p PAGES` | 多 P 视频要处理的 P，如 `1,3,5-8` 或 `all`；不指定时按链接 `?p=` 或第 1 P |
| `--cookies-from-browser BROWSER` | `chrome` / `safari` / `edge` / `firefox` |
| `--cookies FILE` | 使用导出的 `cookies.txt` 文件（与上一项二选一） |
| `--max-height N` | 截图用视频分辨率上限，默认 720 |
| `--frame-interval N` | 抽帧间隔秒数，默认 10 |
| `--slide-threshold N` | 去重敏感度，越小越容易保留（默认 10） |
| `--keep-video` | 保留下载的视频（`video.mp4`），默认抽帧后删除 |
| `--model NAME` | 临时覆盖总结模型 |
| `--lang zh\|auto` | 语音识别语言 |
| `--whisper-prompt "…"` | 转写提示语，帮助识别专业术语 |

## 输出结构

```
notes/
├── 单集视频标题/
│   ├── note.md          # 最终笔记
│   ├── transcript.txt   # [mm:ss] 带时间戳的转写稿
│   ├── transcript.srt   # SRT 字幕
│   ├── transcript.json  # 分段时间缓存（重跑时跳过转写）
│   ├── meta.json        # 视频元信息
│   ├── slides/          # 关键画面截图，文件名即时间点（00-12-30.jpg）
│   ├── video.mp4        # 仅 --keep-video 时保留的视频
│   └── work/            # 长视频 map-reduce 的分段笔记缓存
└── 多 P 系列标题/
    ├── P01 第一集标题/   # 每个 P 的结构同上
    └── P09 2021-Pytorch 教学 part 1/
```

所有中间结果都会缓存：换个模型重跑总结，不会重新下载/转写。
旧版本按视频全名建立的目录，在下次处理对应 P 时会自动迁移到系列目录下。

## 常见问题

- **会员 / 付费视频拿不到**：先在浏览器登录 B 站，再加 `--cookies-from-browser chrome`。
- **B 站字幕需要登录**：未登录时 B 站不返回字幕列表（包括 AI 字幕），工具会降级到 Whisper
  转写，慢很多。建议默认加 `--cookies-from-browser chrome`，有字幕时几乎秒级完成。
- **解析/下载报错**：B 站接口变动频繁，先升级 yt-dlp：`pip install -U yt-dlp`。
- **没有字幕怎么办**：自动下载音频调用 Whisper 转写。首次运行会下载 large-v3 模型
  （约 1.5~3 GB）。国内网络慢时设置 `HF_ENDPOINT=https://hf-mirror.com` 再运行。
- **截图太多 / 太少**：调大 `--slide-threshold` 保留更少，调小保留更多；
  `--frame-interval` 越小越不容易漏掉画面变化。
- **专业术语转写错**：用 `--whisper-prompt` 传一段包含课程术语的提示语。
- **公式显示成 `\(...\)` 原文**：Markdown 本身不渲染公式，取决于查看器。笔记统一使用
  `$...$` / `$$...$$`，用 Obsidian、Typora、VS Code 预览或 GitHub 打开即可正常渲染。
- **输出被截断**：调大 `VIDEONOTE_MAX_TOKENS`，或把 `VIDEONOTE_CHUNK_CHARS` 调小。
- **视频会占磁盘吗**：下载的视频/音频默认在抽帧或转写完成后自动删除；加 `--keep-video`
  会把视频保留到笔记目录（`video.mp4`），可与 `--no-slides` 组合只下视频不抽帧。

## 成本与耗时参考（1 小时视频）

| 步骤 | 耗时 |
|---|---|
| 有 AI 字幕 | 1~2 分钟（下载 + 总结） |
| 无字幕（Whisper 转写） | 10~20 分钟（Apple Silicon） |
| 截取画面 | 3~8 分钟（含 720p 视频下载） |

总结成本取决于模型：DeepSeek 一个 1 小时课程约几毛钱人民币；本地/免费额度另计。

## 说明

- 下载的内容仅供个人学习使用，版权归原作者所有。
- 笔记由大模型根据转写稿自动生成，可能存在错漏，复习时请对照原视频。
- 本项目与哔哩哔哩官方无关。

## 许可证

[MIT](LICENSE) © 2026 Jingxing