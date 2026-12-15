# config.py
"""
集中管理应用程序的所有配置和常量。
"""
import os
import sys
from pathlib import Path

# --- 基础路径配置 ---
# 兼容 PyInstaller 打包后的路径
BASE_DIR = Path(getattr(sys, '_MEIPASS', os.path.dirname(__file__))).resolve()
FFMPEG_DIR = BASE_DIR / 'assets' / 'ffmpeg'
VLC_PLUGIN_PATH = BASE_DIR / 'assets' / 'vlc' / 'plugins'
DEFAULT_FONT_DIR = BASE_DIR / 'assets' / 'fonts'

# --- 应用程序常量 ---
APP_TITLE = "多功能PPT视频生成工具"
APP_GEOMETRY = "1550x850"

# --- 单位和尺寸转换 ---
EMU_PER_INCH = 914400
PIXELS_PER_INCH = 96

# --- 文件扩展名定义 ---
AUDIO_EXTENSIONS = ['.mp3', '.wav', '.ogg', '.flac']
VIDEO_EXTENSIONS = ['.mp4', '.avi', 'mkv', '.mov', '.wmv', '.flv']

# --- 输出目录名称 ---
AUDIO_OUTPUT_SUBDIR = "audio_notes"
IMAGE_OUTPUT_SUBDIR = "image_slides"
VIDEO_OUTPUT_SUBDIR = "video_slides"
SUBTITLES_OUTPUT_SUBDIR = "subtitles"

# --- 临时文件名 ---
PDF_TEMP_FILENAME = "_temp_conversion.pdf"
FFMPEG_CONCAT_LIST_FILENAME = "_ffmpeg_concat_list.txt"

# --- 转换参数 ---
DPI_FOR_PNG = 200 # 从PPT转PNG时的分辨率
FFMPEG_TARGET_RES = (1920, 1080) # 视频分辨率
FFMPEG_CRF = 23 # 视频质量参数 (Constant Rate Factor)，越小质量越高
FFMPEG_AUDIO_BITRATE = "192k" # 音频比特率
FFMPEG_VIDEO_PRESET = "medium" # 视频编码预设

# --- 字幕默认样式配置 ---
# 默认字体文件，放置在 assets/fonts/ 目录下
DEFAULT_SUBTITLE_FONT_FILENAME = "simhei.ttf"
DEFAULT_SUBTITLE_FONT_PATH = DEFAULT_FONT_DIR / DEFAULT_SUBTITLE_FONT_FILENAME

# MoviePy 逐字字幕样式
DEFAULT_SUBTITLE_FONT_SIZE = 48 # 像素大小
DEFAULT_SUBTITLE_COLOR = "#FFFFFF" # 白色
DEFAULT_SUBTITLE_STROKE_COLOR = "#000000" # 黑色
DEFAULT_SUBTITLE_STROKE_WIDTH = 2
DEFAULT_SUBTITLE_MARGIN_BOTTOM_PERCENT = 0.015 # 占视频高度的百分比
DEFAULT_SUBTITLE_AREA_WIDTH_PERCENT = 0.90 # 占视频宽度的百分比
SUBTITLE_SCROLL_SPEED_FACTOR = 30 # 用于滚动字幕（暂未使用，保留）

# FFmpeg 烧录 SRT 字幕样式
FFMPEG_SUBTITLE_FONT_SIZE_PT = 12 # 磅值大小 (points)

# --- 默认并发数 ---
DEFAULT_TTS_CONCURRENCY = 2
DEFAULT_PNG_CONCURRENCY = 2
DEFAULT_VIDEO_CONCURRENCY = 1