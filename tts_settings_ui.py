# tts_settings_ui.py
"""
TTS参数设置界面
基于tkinter创建可视化的TTS参数配置界面
"""

import tkinter as tk
from tkinter import ttk, messagebox
import json
from pathlib import Path
from tts_ui_config import get_ui_config, get_layout_config, get_presets, validate_config, get_voices_by_filter
from tts_config_manager import load_tts_config, save_tts_config

class TTSSettingsUI:
    def __init__(self, parent=None, initial_config=None):
        self.parent = parent
        self.config_data = {}
        self.initial_config = initial_config or {}
        self.ui_config = get_ui_config()
        self.layout_config = get_layout_config()
        self.presets = get_presets()
        
        # 创建主窗口
        if parent is None:
            self.root = tk.Tk()
            self.root.title("TTS参数设置")
            self.root.geometry("800x700")
        else:
            self.root = tk.Toplevel(parent)
            self.root.title("TTS参数设置")
            self.root.geometry("800x700")
            self.root.transient(parent)
            self.root.grab_set()
        
        self.widgets = {}
        self.create_ui()
        self.load_default_config()
        
    def create_ui(self):
        """创建界面"""
        # 创建主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # 配置网格权重
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        
        # 创建预设选择区域
        self.create_preset_section(main_frame, 0)
        
        # 创建参数设置区域
        self.create_settings_sections(main_frame, 1)
        
        # 创建按钮区域
        self.create_button_section(main_frame, 2)
        
    def create_preset_section(self, parent, row):
        """创建预设选择区域"""
        preset_frame = ttk.LabelFrame(parent, text="预设配置", padding="5")
        preset_frame.grid(row=row, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))
        
        ttk.Label(preset_frame, text="选择预设:").grid(row=0, column=0, padx=(0, 5))
        
        preset_var = tk.StringVar()
        preset_combo = ttk.Combobox(preset_frame, textvariable=preset_var, 
                                   values=list(self.presets.keys()), state="readonly")
        preset_combo.grid(row=0, column=1, padx=(0, 10), sticky=(tk.W, tk.E))
        preset_combo.bind('<<ComboboxSelected>>', self.on_preset_selected)
        
        ttk.Button(preset_frame, text="应用预设", 
                  command=lambda: self.apply_preset(preset_var.get())).grid(row=0, column=2)
        
        preset_frame.columnconfigure(1, weight=1)
        self.widgets['preset_combo'] = preset_combo
        
    def create_settings_sections(self, parent, row):
        """创建参数设置区域"""
        # 创建滚动框架
        canvas = tk.Canvas(parent)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.grid(row=row, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=row, column=2, sticky=(tk.N, tk.S))
        
        parent.rowconfigure(row, weight=1)
        
        # 创建各个设置区域
        current_row = 0
        for section in self.layout_config["sections"]:
            section_frame = ttk.LabelFrame(scrollable_frame, text=section["title"], padding="10")
            section_frame.grid(row=current_row, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
            section_frame.columnconfigure(1, weight=1)
            
            field_row = 0
            for field_name in section["fields"]:
                if field_name in self.ui_config:
                    self.create_field_widget(section_frame, field_name, field_row)
                    field_row += 1
            
            current_row += 1
        
        scrollable_frame.columnconfigure(0, weight=1)
        
    def create_field_widget(self, parent, field_name, row):
        """创建单个参数控件"""
        config = self.ui_config[field_name]
        
        # 创建标签
        label_text = f"{config['label']}:"
        if 'unit' in config and config['unit']:
            label_text += f" ({config['unit']})"
        
        label = ttk.Label(parent, text=label_text)
        label.grid(row=row, column=0, sticky=tk.W, padx=(0, 10), pady=2)
        
        # 根据控件类型创建相应的控件
        if config["type"] == "slider":
            widget = self.create_slider_widget(parent, field_name, config)
        elif config["type"] == "dropdown":
            widget = self.create_dropdown_widget(parent, field_name, config)
        elif config["type"] == "voice_selector":
            widget = self.create_voice_selector_widget(parent, field_name, config)
        elif config["type"] == "toggle":
            widget = self.create_toggle_widget(parent, field_name, config)
        elif config["type"] == "switch":
            widget = self.create_switch_widget(parent, field_name, config)
        else:
            widget = ttk.Entry(parent)
        
        widget.grid(row=row, column=1, sticky=(tk.W, tk.E), pady=2)
        
        # 添加描述
        if 'description' in config:
            desc_label = ttk.Label(parent, text=config['description'], 
                                 font=('TkDefaultFont', 8), foreground='gray')
            desc_label.grid(row=row, column=2, sticky=tk.W, padx=(10, 0), pady=2)
        
        self.widgets[field_name] = widget
        
    def create_slider_widget(self, parent, field_name, config):
        """创建滑动条控件"""
        frame = ttk.Frame(parent)
        
        var = tk.DoubleVar(value=config['default'])
        
        scale = ttk.Scale(frame, from_=config['min'], to=config['max'], 
                         variable=var, orient=tk.HORIZONTAL)
        scale.grid(row=0, column=0, sticky=(tk.W, tk.E))
        
        # 数值显示标签
        value_label = ttk.Label(frame, text=str(config['default']))
        value_label.grid(row=0, column=1, padx=(10, 0))
        
        # 更新数值显示
        def update_label(*args):
            value = var.get()
            if config['step'] >= 1:
                value = int(round(value))
            else:
                value = round(value, 2)
            value_label.config(text=str(value))
        
        var.trace('w', update_label)

        # 对整数步长的滑块在释放时做“吸附”到最近整数（如 pitch 步长=1）
        def _snap_on_release(event=None):
            try:
                if config.get('step', 0) >= 1:
                    iv = int(round(float(var.get())))
                    # 只有差异时才回写，避免无限触发
                    if abs(var.get() - iv) > 1e-9:
                        var.set(iv)
            except Exception:
                pass
        scale.bind("<ButtonRelease-1>", _snap_on_release)
        
        frame.columnconfigure(0, weight=1)
        frame.var = var  # 保存变量引用
        
        return frame
        
    def create_dropdown_widget(self, parent, field_name, config):
        """创建下拉选择控件"""
        var = tk.StringVar(value=config['default'])
        
        values = [opt['label'] for opt in config['options']]
        combo = ttk.Combobox(parent, textvariable=var, values=values, state="readonly")
        
        # 设置默认选择
        for i, opt in enumerate(config['options']):
            if opt['value'] == config['default']:
                combo.current(i)
                break
        
        combo.var = var
        combo.config_options = config['options']
        
        return combo
        
    def create_voice_selector_widget(self, parent, field_name, config):
        """创建音色选择控件"""
        frame = ttk.Frame(parent)
        
        # 筛选区域
        filter_frame = ttk.Frame(frame)
        filter_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 5))
        
        self.voice_filters = {}
        col = 0
        for filter_name, filter_config in config['filters'].items():
            ttk.Label(filter_frame, text=f"{filter_config['label']}:").grid(
                row=0, column=col*2, padx=(0, 5))
            
            filter_var = tk.StringVar(value="全部")
            filter_combo = ttk.Combobox(filter_frame, textvariable=filter_var,
                                       values=["全部"] + filter_config['options'],
                                       state="readonly", width=8)
            filter_combo.grid(row=0, column=col*2+1, padx=(0, 10))
            filter_combo.bind('<<ComboboxSelected>>', 
                             lambda e, fn=filter_name: self.update_voice_list(field_name))
            
            self.voice_filters[filter_name] = filter_var
            col += 1
        
        # 音色选择与试听区域
        voice_row = ttk.Frame(frame)
        voice_row.grid(row=1, column=0, sticky=(tk.W, tk.E))
        
        voice_var = tk.StringVar()
        voice_combo = ttk.Combobox(voice_row, textvariable=voice_var, state="readonly")
        voice_combo.grid(row=0, column=0, sticky=(tk.W, tk.E))
        
        # 试听按钮（默认禁用）
        preview_btn = ttk.Button(voice_row, text="试听", state=tk.DISABLED)
        preview_btn.grid(row=0, column=1, padx=(8, 0))
        
        voice_row.columnconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        frame.var = voice_var
        frame.voice_combo = voice_combo
        frame.preview_btn = preview_btn
        frame.config = config
        frame._vlc_instance = None
        frame._vlc_player = None
        frame._preview_playing = False
        frame._current_preview_url = None
        
        # 初始化 VLC（仅音频）
        def _ensure_vlc():
            nonlocal frame
            if frame._vlc_instance is None:
                try:
                    import vlc
                    frame._vlc_instance = vlc.Instance(["--no-video", "--quiet", "--intf", "dummy"])
                    frame._vlc_player = frame._vlc_instance.media_player_new()
                except Exception as e:
                    messagebox.showerror("播放错误", f"VLC 初始化失败：{e}")
                    frame._vlc_instance = None
                    frame._vlc_player = None
        
        # 停止试听
        def _stop_preview():
            if frame._vlc_player:
                try:
                    frame._vlc_player.stop()
                except Exception:
                    pass
            frame._preview_playing = False
            frame.preview_btn.config(text="试听")
        
        # 播放/停止 切换
        def _on_preview_click():
            if frame._preview_playing:
                _stop_preview()
                return
            url = frame._current_preview_url
            if not url:
                return
            _ensure_vlc()
            if not frame._vlc_instance or not frame._vlc_player:
                return
            try:
                import vlc
                media = frame._vlc_instance.media_new(url)
                frame._vlc_player.set_media(media)
                media.release()
                frame._vlc_player.play()
                frame._preview_playing = True
                frame.preview_btn.config(text="停止")
                # 当播放结束时恢复按钮
                def check_end():
                    try:
                        state = frame._vlc_player.get_state()
                        # Ended or Error -> 重置
                        if state in (vlc.State.Ended, vlc.State.Stopped, vlc.State.Error):
                            _stop_preview()
                            return
                    except Exception:
                        _stop_preview()
                        return
                    # 循环检查直到结束
                    frame.after(300, check_end)
                frame.after(300, check_end)
            except Exception as e:
                messagebox.showerror("播放错误", f"无法播放预览：{e}")
                _stop_preview()
        
        preview_btn.config(command=_on_preview_click)
        
        # 下拉选择变化时，更新按钮可用状态与预览URL
        def _on_voice_selected(event=None):
            selected_label = voice_var.get()
            preview_url = None
            if hasattr(frame, 'filtered_voices'):
                for v in frame.filtered_voices:
                    if v.get('label') == selected_label:
                        preview_url = v.get('preview_url') or None
                        break
            frame._current_preview_url = preview_url
            _stop_preview()
            if preview_url:
                frame.preview_btn.config(state=tk.NORMAL)
            else:
                frame.preview_btn.config(state=tk.DISABLED)
        
        voice_combo.bind('<<ComboboxSelected>>', _on_voice_selected)
        
        # 初始化音色列表
        self.update_voice_list(field_name)
        # 触发一次以设置按钮状态
        _on_voice_selected()
        
        return frame
        
    def create_toggle_widget(self, parent, field_name, config):
        """创建切换控件"""
        var = tk.IntVar(value=config['default'])
        
        frame = ttk.Frame(parent)
        
        for i, option in enumerate(config['options']):
            radio = ttk.Radiobutton(frame, text=option['label'], 
                                   variable=var, value=option['value'])
            radio.grid(row=0, column=i, padx=(0, 10))
        
        frame.var = var
        return frame
        
    def create_switch_widget(self, parent, field_name, config):
        """创建开关控件"""
        var = tk.BooleanVar(value=config['default'])
        
        check = ttk.Checkbutton(parent, text="启用", variable=var)
        check.var = var
        
        return check
        
    def update_voice_list(self, field_name):
        """更新音色列表"""
        if field_name not in self.widgets:
            return
            
        widget = self.widgets[field_name]
        config = widget.config
        
        # 获取筛选条件
        filters = {}
        for filter_name, filter_var in self.voice_filters.items():
            value = filter_var.get()
            if value != "全部":
                filters[filter_name] = value
        
        # 筛选音色
        filtered_voices = []
        for voice in config['voices']:
            match = True
            for filter_name, filter_value in filters.items():
                if voice.get(filter_name) != filter_value:
                    match = False
                    break
            if match:
                filtered_voices.append(voice)
        
        # 更新下拉列表
        voice_labels = [voice['label'] for voice in filtered_voices]
        widget.voice_combo['values'] = voice_labels
        
        # 设置默认选择
        if filtered_voices:
            selected_index = None
            for i, voice in enumerate(filtered_voices):
                if voice['value'] == config['default']:
                    selected_index = i
                    break
            if selected_index is None:
                selected_index = 0
            widget.voice_combo.current(selected_index)
            # 同步试听按钮状态与URL
            try:
                selected_voice = filtered_voices[selected_index]
                widget._current_preview_url = selected_voice.get('preview_url') or None
                if widget._current_preview_url:
                    widget.preview_btn.config(state=tk.NORMAL)
                else:
                    widget.preview_btn.config(state=tk.DISABLED)
            except Exception:
                widget.preview_btn.config(state=tk.DISABLED)
        else:
            widget.voice_combo.set("")
            widget.preview_btn.config(state=tk.DISABLED)
            widget._current_preview_url = None
        
        widget.filtered_voices = filtered_voices
        
    def create_button_section(self, parent, row):
        """创建按钮区域"""
        button_frame = ttk.Frame(parent)
        button_frame.grid(row=row, column=0, columnspan=2, pady=(10, 0))
        
        ttk.Button(button_frame, text="重置为默认", 
                  command=self.reset_to_default).grid(row=0, column=0, padx=(0, 10))
        ttk.Button(button_frame, text="保存配置", 
                  command=self.save_config).grid(row=0, column=1, padx=(0, 10))
        ttk.Button(button_frame, text="加载配置", 
                  command=self.load_config).grid(row=0, column=2, padx=(0, 10))
        ttk.Button(button_frame, text="应用", 
                  command=self.apply_config).grid(row=0, column=3, padx=(0, 10))
        ttk.Button(button_frame, text="取消", 
                  command=self.cancel).grid(row=0, column=4)
        
    def get_current_config(self):
        """获取当前配置"""
        config = {}
        
        for field_name, widget in self.widgets.items():
            if field_name == 'preset_combo':
                continue
                
            field_config = self.ui_config[field_name]
            
            if field_config["type"] == "slider":
                val = widget.var.get()
                if field_name in ("speed", "volume"):
                    try:
                        val = round(float(val), 2)
                    except Exception:
                        pass
                config[field_name] = val
            elif field_config["type"] == "dropdown":
                selected_label = widget.var.get()
                for opt in widget.config_options:
                    if opt['label'] == selected_label:
                        config[field_name] = opt['value']
                        break
            elif field_config["type"] == "voice_selector":
                selected_label = widget.var.get()
                if hasattr(widget, 'filtered_voices'):
                    for voice in widget.filtered_voices:
                        if voice['label'] == selected_label:
                            config[field_name] = voice['value']
                            break
            elif field_config["type"] == "toggle":
                config[field_name] = widget.var.get()
            elif field_config["type"] == "switch":
                config[field_name] = widget.var.get()
        
        return config
        
    def set_config(self, config):
        """设置配置值"""
        for field_name, value in config.items():
            if field_name not in self.widgets:
                continue
                
            widget = self.widgets[field_name]
            field_config = self.ui_config[field_name]
            
            if field_config["type"] == "slider":
                widget.var.set(value)
            elif field_config["type"] == "dropdown":
                for i, opt in enumerate(widget.config_options):
                    if opt['value'] == value:
                        widget.current(i)
                        break
            elif field_config["type"] == "voice_selector":
                # 更新音色列表后设置值
                self.update_voice_list(field_name)
                if hasattr(widget, 'filtered_voices'):
                    for i, voice in enumerate(widget.filtered_voices):
                        if voice['value'] == value:
                            widget.voice_combo.current(i)
                            break
            elif field_config["type"] == "toggle":
                widget.var.set(value)
            elif field_config["type"] == "switch":
                widget.var.set(value)
                
    def load_default_config(self):
        """加载配置（优先使用用户之前的配置，否则使用默认配置）"""
        # 先加载默认配置
        config_to_load = {}
        for field_name, field_config in self.ui_config.items():
            config_to_load[field_name] = field_config['default']
        
        # 从配置管理器加载保存的配置
        saved_config = load_tts_config()
        for field_name, value in saved_config.items():
            if field_name in config_to_load:
                config_to_load[field_name] = value
        
        # 如果有传入的初始配置，则覆盖
        if self.initial_config:
            for field_name, value in self.initial_config.items():
                if field_name in config_to_load:
                    config_to_load[field_name] = value
        
        self.set_config(config_to_load)
        
    def on_preset_selected(self, event=None):
        """预设选择事件"""
        pass  # 预设选择时不自动应用，需要点击"应用预设"按钮
        
    def apply_preset(self, preset_name):
        """应用预设配置"""
        if preset_name in self.presets:
            preset_config = self.presets[preset_name].copy()
            self.set_config(preset_config)
            messagebox.showinfo("成功", f"已应用预设: {preset_name}")
        
    def reset_to_default(self):
        """重置为默认值"""
        # 重置为默认配置（不包含保存的配置）
        config_to_load = {}
        for field_name, field_config in self.ui_config.items():
            config_to_load[field_name] = field_config['default']
        
        self.set_config(config_to_load)
        messagebox.showinfo("成功", "已重置为默认配置")
        
    def save_config(self):
        """保存配置到文件"""
        from tkinter import filedialog
        
        config = self.get_current_config()
        errors = validate_config(config)
        
        if errors:
            messagebox.showerror("配置错误", "\n".join(errors))
            return
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        
        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(config, f, indent=2, ensure_ascii=False)
                messagebox.showinfo("成功", f"配置已保存到: {filename}")
            except Exception as e:
                messagebox.showerror("错误", f"保存失败: {e}")
                
    def load_config(self):
        """从文件加载配置"""
        from tkinter import filedialog
        
        filename = filedialog.askopenfilename(
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        
        if filename:
            try:
                with open(filename, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                
                errors = validate_config(config)
                if errors:
                    messagebox.showerror("配置错误", "\n".join(errors))
                    return
                
                self.set_config(config)
                messagebox.showinfo("成功", f"配置已从 {filename} 加载")
            except Exception as e:
                messagebox.showerror("错误", f"加载失败: {e}")
                
    def apply_config(self):
        """应用配置"""
        config = self.get_current_config()
        errors = validate_config(config)
        
        if errors:
            messagebox.showerror("配置错误", "\n".join(errors))
            return
        
        # 保存配置到配置管理器
        save_tts_config(config)
        
        self.config_data = config
        messagebox.showinfo("成功", "配置已应用并保存")
        
        if self.parent:
            self.root.destroy()
        
    def cancel(self):
        """取消"""
        if self.parent:
            self.root.destroy()
        else:
            self.root.quit()

def main():
    """主函数 - 独立运行界面"""
    app = TTSSettingsUI()
    
    def on_closing():
        print("当前配置:", app.get_current_config())
        app.root.quit()
    
    app.root.protocol("WM_DELETE_WINDOW", on_closing)
    app.root.mainloop()

if __name__ == "__main__":
    main()