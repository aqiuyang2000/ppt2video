# 多功能PPT视频生成工具 (ppt2video)

一个将 PPT 转换为视频的工具，支持 TTS 语音合成（MiniMax / edge-tts）、逐字字幕生成、音视频合成等。

## 依赖说明

以下大文件未随仓库提交，请自行下载并放置到对应位置：

- **FFmpeg**：将 `ffmpeg.exe`、`ffprobe.exe` 放到 `assets/ffmpeg/` 目录。
- **VLC**：将 `libvlc.dll`、`libvlccore.dll` 放到项目根目录（或 `assets/vlc/`）。
- **字体**：将中文字体（如 `simhei.ttf`）放到 `assets/fonts/` 目录。

## 使用

1. 创建虚拟环境并安装依赖（`edge-tts`、`requests`、`moviepy` 等）。
2. 配置 MiniMax API Key：在各 TTS 脚本中将 `your_api_key_here` 替换为你的真实 Key。
3. 运行 `python main.py`。
