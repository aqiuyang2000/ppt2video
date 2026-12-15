# test_tts_ui.py
"""
测试TTS设置界面
"""

import tkinter as tk
from tkinter import ttk

def test_tts_settings():
    """测试TTS设置界面"""
    try:
        from tts_settings_ui import TTSSettingsUI
        
        # 创建主窗口
        root = tk.Tk()
        root.title("测试主窗口")
        root.geometry("400x300")
        
        # 添加测试按钮
        def open_settings():
            settings = TTSSettingsUI(parent=root)
            root.wait_window(settings.root)
            print("TTS设置窗口已关闭")
            print("用户配置:", settings.config_data)
        
        btn = ttk.Button(root, text="⚙️ 打开TTS设置", command=open_settings)
        btn.pack(pady=50)
        
        ttk.Label(root, text="点击按钮测试TTS设置界面", 
                 font=('Arial', 12)).pack(pady=20)
        
        root.mainloop()
        
    except Exception as e:
        print(f"测试失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_tts_settings()