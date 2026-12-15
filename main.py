# main.py
"""
应用程序的主入口点。
负责初始化环境、创建主窗口和应用实例，并启动主事件循环。
"""
import os
import sys
import tkinter as tk
from pathlib import Path

from ttkbootstrap import Window, Style
# 在导入我们自己的模块之前，先设置好环境
# 这确保了其他模块在导入时能获取到正确的配置
try:
    import config
    # 将ffmpeg的路径添加到环境变量中，以便所有子进程都能找到它
    os.environ['PATH'] = str(config.FFMPEG_DIR) + os.pathsep + os.environ.get('PATH', '')
except ImportError:
    print("错误: 无法导入 'config.py'。请确保该文件存在于项目根目录。")
    sys.exit(1)

# 现在可以安全地导入其他模块
try:
    from app import MultifunctionalApp
except ImportError as e:
    print(f"错误: 导入主应用 'app.py' 失败: {e}")
    print("请确保所有项目文件都已正确创建。")
    sys.exit(1)


def create_missing_dirs():
    """
    检查并创建一些必要的资源目录，如字体目录。
    这为用户提供了便利，特别是首次运行或从源码运行时。
    """
    font_dir = config.DEFAULT_FONT_DIR
    if not font_dir.exists():
        try:
            font_dir.mkdir(parents=True, exist_ok=True)
            print(f"提示: 已创建字体目录 '{font_dir}'。")
            print(f"如果需要自定义字体，请将字体文件（如 '{config.DEFAULT_SUBTITLE_FONT_FILENAME}'）放入此目录。")
        except Exception as e:
            print(f"警告: 无法创建字体目录 '{font_dir}': {e}")


if __name__ == "__main__":
    # 确保必要的目录存在
    create_missing_dirs()
    
    # 创建Tkinter主窗口
    # root = tk.Tk()
    root = Window(themename="flatly")
    
    # 实例化主应用程序类
    # MultifunctionalApp的__init__方法将构建整个UI并设置所有逻辑
    app_instance = MultifunctionalApp(root)
    
    # 启动Tkinter的事件循环
    # 程序将在此处运行，直到用户关闭窗口
    root.mainloop()