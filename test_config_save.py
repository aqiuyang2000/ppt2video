# test_config_save.py
"""
测试TTS配置保存功能
"""

import tkinter as tk
from tkinter import ttk

def test_config_persistence():
    """测试配置持久化功能"""
    
    # 模拟主应用类
    class MockApp:
        def __init__(self):
            self.tts_config = None
            
        def open_tts_settings(self):
            """打开TTS参数设置窗口"""
            try:
                from tts_settings_ui import TTSSettingsUI
                
                print(f"打开设置窗口，当前保存的配置: {self.tts_config}")
                
                # 创建设置窗口，传入当前保存的配置
                settings_window = TTSSettingsUI(parent=self.root, 
                                              initial_config=self.tts_config)
                
                # 等待窗口关闭
                self.root.wait_window(settings_window.root)
                
                # 保存用户的配置
                if hasattr(settings_window, 'config_data') and settings_window.config_data:
                    self.tts_config = settings_window.config_data.copy()
                    print(f"配置已保存: {self.tts_config}")
                else:
                    print("用户取消了设置")
                    
            except Exception as e:
                print(f"错误: {e}")
                import traceback
                traceback.print_exc()
    
    # 创建测试界面
    root = tk.Tk()
    root.title("配置保存测试")
    root.geometry("400x200")
    
    app = MockApp()
    app.root = root
    
    # 添加测试按钮
    btn = ttk.Button(root, text="⚙️ 打开TTS设置", command=app.open_tts_settings)
    btn.pack(pady=30)
    
    ttk.Label(root, text="测试配置保存功能：", font=('Arial', 12)).pack(pady=10)
    ttk.Label(root, text="1. 点击按钮打开设置", font=('Arial', 10)).pack()
    ttk.Label(root, text="2. 修改一些参数并点击'应用'", font=('Arial', 10)).pack()
    ttk.Label(root, text="3. 再次打开设置，检查参数是否保留", font=('Arial', 10)).pack()
    
    root.mainloop()

if __name__ == "__main__":
    test_config_persistence()