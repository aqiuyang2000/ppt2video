# utils.py
"""
通用辅助函数模块，提供不依赖于应用状态的工具函数。
"""
import os
import sys
import shutil
import traceback
from pathlib import Path

# 导入配置模块
import config

def emu_to_pixels(emu: int) -> int:
    """将EMU（英制公制单位）转换为像素值。"""
    if emu is None:
        return 0
    return int((emu / config.EMU_PER_INCH) * config.PIXELS_PER_INCH)

def format_time_srt(seconds: float) -> str:
    """将秒数格式化为SRT字幕文件的时间格式 (HH:MM:SS,ms)。"""
    if seconds < 0:
        seconds = 0
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

def format_time_hhmmss(ms_total: int) -> str:
    """将毫秒数格式化为标准的HH:MM:SS格式。"""
    if ms_total is None or ms_total < 0:
        return "00:00:00"
    seconds_total = ms_total // 1000
    hours = seconds_total // 3600
    minutes = (seconds_total % 3600) // 60
    secs = seconds_total % 60
    return f"{int(hours):02d}:{int(minutes):02d}:{int(secs):02d}"

def find_subtitle_font() -> str | None:
    """
    查找可用的字幕字体文件路径。
    优先级: 1. 打包路径 -> 2. 系统常见路径 -> 3. Pillow默认查找。
    """
    # 1. 检查配置文件中指定的打包字体路径
    bundled_font_path = Path(config.DEFAULT_SUBTITLE_FONT_PATH)
    if bundled_font_path.is_file():
        print(f"信息: 使用打包的字幕字体 '{bundled_font_path}'")
        return str(bundled_font_path)

    # 2. 检查系统常见路径作为备选
    if os.name == 'nt':
        fallback_font = Path(r"C:\Windows\Fonts\simhei.ttf")
        if fallback_font.is_file():
            print(f"警告: 打包字体 '{config.DEFAULT_SUBTITLE_FONT_FILENAME}' 未找到。使用系统备选字体 '{fallback_font}'。")
            return str(fallback_font)
    else:  # for Linux/macOS
        fallback_font_linux = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
        if Path(fallback_font_linux).is_file():
            print(f"警告: 打包字体 '{config.DEFAULT_SUBTITLE_FONT_FILENAME}' 未找到。使用系统备选字体 '{fallback_font_linux}'。")
            return fallback_font_linux
    
    # 3. 尝试让Pillow通过字体名称自己寻找（最后的手段）
    try:
        from PIL import ImageFont
        ImageFont.truetype(config.DEFAULT_SUBTITLE_FONT_FILENAME, 12)
        print(f"警告: 未在指定路径找到字体，但Pillow可按名称 '{config.DEFAULT_SUBTITLE_FONT_FILENAME}' 找到它。")
        return config.DEFAULT_SUBTITLE_FONT_FILENAME
    except IOError:
        print(f"严重警告: 默认及常见备选字幕字体均未找到。字幕功能可能无法正常工作。")
        return None

def check_dependencies() -> dict[str, bool]:
    """
    检查所有外部和核心库依赖项，返回一个状态字典。
    """
    dependencies = {}
    print("--- 正在检查依赖项 ---")

    # 检查 FFMPEG
    # 将 FFMPEG_DIR 添加到 PATH 环境变量中，以便 shutil.which 可以找到它
    os.environ['PATH'] = str(config.FFMPEG_DIR) + os.pathsep + os.environ.get('PATH', '')
    try:
        if shutil.which("ffmpeg") and shutil.which("ffprobe"):
            dependencies['ffmpeg'] = True
            print("✅ FFmpeg & FFprobe: 已找到。")
        else:
            dependencies['ffmpeg'] = False
            print("❌ FFmpeg / FFprobe: 未在路径中找到。视频相关功能将不可用。")
    except Exception as e:
        dependencies['ffmpeg'] = False
        print(f"❌ 检查ffmpeg时出错: {e}")

    # 检查 PyWin32 (仅限Windows)
    if os.name == 'nt':
        try:
            import win32com.client
            import pythoncom
            dependencies['win32com'] = True
            print("✅ PyWin32 (win32com): 已安装。")
        except ImportError:
            dependencies['win32com'] = False
            print("❌ PyWin32 (win32com): 未安装。PPT转PNG功能将不可用。")
    else:
        dependencies['win32com'] = False # 在非Windows平台，此功能不可用
        print("ℹ️ PyWin32 (win32com): 非Windows平台，跳过检查。")

    # 检查 PyMuPDF
    try:
        import fitz  # PyMuPDF
        dependencies['pymupdf'] = True
        print("✅ PyMuPDF (fitz): 已安装。")
    except ImportError:
        dependencies['pymupdf'] = False
        print("❌ PyMuPDF (fitz): 未安装。PDF转PNG功能将不可用。")

    # 检查 MoviePy (可选)
    try:
        import moviepy
        dependencies['moviepy'] = True
        print(f"✅ MoviePy: 已安装 (版本: {getattr(moviepy, '__version__', 'N/A')})。")
    except ImportError:
        dependencies['moviepy'] = False
        print("ℹ️ MoviePy: 未安装。逐字字幕功能将不可用，将回退到SRT烧录。")

    # 检查 Pillow 字体模块
    try:
        from PIL import ImageFont
        ImageFont.load_default()
        dependencies['pil_font'] = True
        print("✅ Pillow (字体模块): 正常。")
    except Exception as e:
        dependencies['pil_font'] = False
        print(f"❌ Pillow (字体模块): 存在问题 ({e})，逐字字幕功能可能受限。")
    
    print("--- 依赖项检查完成 ---\n")
    return dependencies