# === File Start: app.py ===
# app.py
"""
主应用程序模块，包含 MultifunctionalApp 类。
负责构建UI、管理状态、并调度后台工作者。
"""
import os
import io
import sys
import threading
import traceback
import re
import subprocess
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext, colorchooser

# 第三方库
from pptx import Presentation
from pptx.util import Inches
from PIL import Image, ImageTk

# 项目内部模块
import config
import utils
from file_explorer import FileExplorer
from media_players import AudioPlayer, VideoPlayer
from workers import tts_worker, png_worker, video_worker, orchestrator

class MultifunctionalApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(config.APP_TITLE)
        self.root.geometry(config.APP_GEOMETRY)

        # --- 状态变量 ---
        self.presentation = None
        self.current_pptx_filepath = None
        self.current_slide_index = -1
        self.slide_images_tk = []
        self.scale_factor = 1.0
        self._notes_modified_flag = False
        self._presentation_dirty_flag = False
        self.is_processing = False
        self.font_path_for_subtitles = utils.find_subtitle_font()
        
        from tts_config_manager import load_tts_config
        self.tts_config = load_tts_config()
        self.dependencies = utils.check_dependencies()
        
        self._setup_ui()
        self._bind_events()
        self.clear_editor_panes()

    def _setup_ui(self):
        """构建整个应用程序的UI界面。"""
        menubar = tk.Menu(self.root)
        self.filemenu = tk.Menu(menubar, tearoff=0)
        self.filemenu.add_command(label="打开 PPTX...", command=self.open_file_dialog, accelerator="Ctrl+O")
        self.filemenu.add_command(label="保存", command=self.save_pptx_file, accelerator="Ctrl+S", state=tk.DISABLED)
        self.filemenu.add_command(label="另存为 PPTX...", command=self.save_as_pptx_file, state=tk.DISABLED)
        self.filemenu.add_separator()
        self.filemenu.add_command(label="退出", command=self.on_closing)
        menubar.add_cascade(label="文件", menu=self.filemenu)
        self.root.config(menu=menubar)

        main_paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_paned.pack(fill=tk.BOTH, expand=True)

        explorer_frame = ttk.Frame(main_paned, width=300)
        self.file_explorer = FileExplorer(explorer_frame, self._on_explorer_double_click)
        main_paned.add(explorer_frame, weight=1)

        content_area_frame = ttk.Frame(main_paned)
        self._setup_content_area(content_area_frame)
        main_paned.add(content_area_frame, weight=4)

        media_player_outer_frame = ttk.Frame(main_paned, width=450)
        self._setup_media_players(media_player_outer_frame)
        main_paned.add(media_player_outer_frame, weight=2)
        
        status_frame = ttk.Frame(self.root)
        status_frame.pack(side=tk.BOTTOM, fill=tk.X)
        self.status_var = tk.StringVar(value="请在左侧选择文件。")
        status_bar_label = ttk.Label(status_frame, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.progress_bar = ttk.Progressbar(status_frame, orient=tk.HORIZONTAL, length=200, mode='determinate')

    def _setup_content_area(self, parent: ttk.Frame):
        """构建中间的内容编辑区。"""
        editor_outer_frame = ttk.Frame(parent)
        editor_outer_frame.pack(fill=tk.BOTH, expand=True)

        editor_paned = ttk.PanedWindow(editor_outer_frame, orient=tk.VERTICAL)
        editor_paned.pack(fill=tk.BOTH, expand=True)

        slide_content_frame = ttk.Frame(editor_paned, relief=tk.SUNKEN)
        self.slide_canvas = tk.Canvas(slide_content_frame, bg="lightgrey")
        v_scroll = ttk.Scrollbar(slide_content_frame, orient=tk.VERTICAL, command=self.slide_canvas.yview)
        h_scroll = ttk.Scrollbar(slide_content_frame, orient=tk.HORIZONTAL, command=self.slide_canvas.xview)
        self.slide_canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        self.slide_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        editor_paned.add(slide_content_frame, weight=3)

        notes_controls_frame = ttk.Frame(editor_paned)
        self._setup_notes_and_controls(notes_controls_frame)
        editor_paned.add(notes_controls_frame, weight=2)
        
        bottom_controls_frame = ttk.Frame(editor_outer_frame)
        bottom_controls_frame.pack(fill=tk.X, side=tk.BOTTOM, pady=5)
        self.prev_button = ttk.Button(bottom_controls_frame, text="<< 上一张", command=self.prev_slide, state=tk.DISABLED)
        self.slide_label = ttk.Label(bottom_controls_frame, text="未加载PPTX", anchor=tk.CENTER)
        self.next_button = ttk.Button(bottom_controls_frame, text="下一张 >>", command=self.next_slide, state=tk.DISABLED)
        self.prev_button.pack(side=tk.LEFT, padx=10)
        self.slide_label.pack(side=tk.LEFT, padx=10, expand=True, fill=tk.X)
        self.next_button.pack(side=tk.LEFT, padx=10)

    def _setup_notes_and_controls(self, parent: ttk.Frame):
        """构建备注、SRT编辑器和所有功能按钮。"""
        notebook = ttk.Notebook(parent)
        notebook.pack(pady=2, padx=5, fill=tk.BOTH, expand=True)

        notes_tab = ttk.Frame(notebook)
        notebook.add(notes_tab, text="幻灯片备注")
        self.notes_text = scrolledtext.ScrolledText(notes_tab, wrap=tk.WORD, height=5, state=tk.DISABLED)
        self.notes_text.pack(fill=tk.BOTH, expand=True)
        self.notes_text.bind("<<Modified>>", self._on_notes_modified)

        srt_tab = ttk.Frame(notebook)
        notebook.add(srt_tab, text="SRT 字幕编辑器")
        
        srt_editor_frame = ttk.Frame(srt_tab)
        srt_editor_frame.pack(fill=tk.BOTH, expand=True)
        
        self.srt_text = scrolledtext.ScrolledText(srt_editor_frame, wrap=tk.WORD, height=5, state=tk.DISABLED)
        self.srt_text.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        
        self.save_srt_button = ttk.Button(srt_editor_frame, text="保存SRT文件", command=self.save_srt_file, state=tk.DISABLED)
        self.save_srt_button.pack(side=tk.BOTTOM, fill=tk.X, pady=(5,0))

        controls_frame = ttk.Frame(parent)
        controls_frame.pack(pady=5, padx=5, fill=tk.X)
        
        self.one_click_button = ttk.Button(controls_frame, text="🚀 一键生成全部", command=self.trigger_one_click_generate_all, state=tk.DISABLED)
        self.one_click_button.pack(pady=(0, 5), fill=tk.X)
        
        controls_grid = ttk.Frame(controls_frame)
        controls_grid.pack(fill=tk.X)
        controls_grid.columnconfigure((0, 1, 2), weight=1)

        self.tts_concurrency_var = tk.StringVar(value=str(config.DEFAULT_TTS_CONCURRENCY))
        tts_frame = self._create_control_group(controls_grid, 0, "语音/SRT", self.trigger_notes_to_speech, self.trigger_all_notes_to_speech, self.tts_concurrency_var, (1, 10))
        
        # 添加TTS设置按钮
        tts_settings_btn = ttk.Button(tts_frame, text="⚙️ TTS设置", command=self.open_tts_settings)
        tts_settings_btn.grid(row=2, column=0, padx=2, pady=2, sticky="ew")

        self.png_concurrency_var = tk.StringVar(value=str(config.DEFAULT_PNG_CONCURRENCY))
        self._create_control_group(controls_grid, 1, "PNG图片", self.trigger_convert_current_slide_to_png, self.trigger_convert_all_slides_to_png, self.png_concurrency_var, (1, 8))

        self.video_concurrency_var = tk.StringVar(value=str(config.DEFAULT_VIDEO_CONCURRENCY))
        self._create_control_group(controls_grid, 2, "合成视频", self.trigger_create_current_slide_video, self.trigger_create_all_videos, self.video_concurrency_var, (1, 8))
        
        subtitle_frame = ttk.Frame(controls_frame)
        subtitle_frame.pack(pady=5, fill=tk.X)
        
        self.current_subtitle_color = tk.StringVar(value=config.DEFAULT_SUBTITLE_COLOR)
        self.subtitle_color_button = ttk.Button(subtitle_frame, text="字幕颜色", command=self.choose_subtitle_color)
        self.subtitle_color_preview = tk.Label(subtitle_frame, text="  ", bg=self.current_subtitle_color.get(), relief=tk.SUNKEN, width=2)
        
        self.subtitle_var = tk.BooleanVar(value=True)
        self.subtitle_checkbutton = ttk.Checkbutton(subtitle_frame, text="添加字幕", variable=self.subtitle_var, command=self.update_ui_state)
        
        self.combine_videos_button = ttk.Button(subtitle_frame, text="合并所有视频", command=self.trigger_combine_all_videos)
        
        self.subtitle_color_button.pack(side=tk.LEFT, padx=(0, 2))
        self.subtitle_color_preview.pack(side=tk.LEFT, padx=(0, 10))
        self.subtitle_checkbutton.pack(side=tk.LEFT, padx=(0, 10))
        self.combine_videos_button.pack(side=tk.LEFT, expand=True, fill=tk.X)
    
    def _create_control_group(self, parent, col, text, cmd_current, cmd_all, var_concurrency, concurrency_range):
        frame = ttk.LabelFrame(parent, text=text)
        frame.grid(row=0, column=col, padx=2, sticky="ew")
        frame.columnconfigure(0, weight=1)
        
        btn_current = ttk.Button(frame, text="当前页", command=cmd_current)
        btn_current.grid(row=0, column=0, padx=2, pady=2, sticky="ew")

        all_frame = ttk.Frame(frame)
        all_frame.grid(row=1, column=0, padx=2, pady=2, sticky="ew")
        
        btn_all = ttk.Button(all_frame, text="全部", command=cmd_all)
        btn_all.pack(side=tk.LEFT, expand=True, fill=tk.X)

        ttk.Label(all_frame, text="并发:").pack(side=tk.LEFT, padx=(5, 2))
        spinbox = ttk.Spinbox(all_frame, from_=concurrency_range[0], to=concurrency_range[1], textvariable=var_concurrency, width=3, state="readonly")
        spinbox.pack(side=tk.LEFT)
        
        prefix = text.replace('/', '_').lower().replace(" ", "_")
        setattr(self, f"{prefix}_btn_current", btn_current)
        setattr(self, f"{prefix}_btn_all", btn_all)
        setattr(self, f"{prefix}_spinbox", spinbox)
        return frame
        
    def _setup_media_players(self, parent: ttk.Frame):
        media_paned = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        media_paned.pack(fill=tk.BOTH, expand=True)

        audio_frame = ttk.LabelFrame(media_paned, text="音频播放器")
        self.audio_player = AudioPlayer(audio_frame, self.sync_views_to_notes_audio)
        media_paned.add(audio_frame, weight=1)

        video_frame = ttk.LabelFrame(media_paned, text="视频播放器")
        self.video_player = VideoPlayer(video_frame)
        media_paned.add(video_frame, weight=3)

    def _bind_events(self):
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.bind_all("<Control-o>", lambda e: self.open_file_dialog())
        self.root.bind_all("<Control-s>", lambda e: self.save_pptx_file())
        self.slide_canvas.bind("<Configure>", self.on_canvas_resize)
        self.notes_text.bind("<<Modified>>", self._on_notes_modified)

    # --- 状态更新和UI控制 ---
    
    def update_ui_state(self, is_processing=None):
        if is_processing is not None:
            self.is_processing = is_processing
        
        state = tk.DISABLED if self.is_processing else tk.NORMAL
        spinbox_state = "disabled" if self.is_processing else "readonly"

        has_pres = bool(self.presentation)
        has_slides = has_pres and bool(self.presentation.slides)
        is_slide_selected = has_slides and self.current_slide_index != -1

        self.filemenu.entryconfig("保存", state=state if self._presentation_dirty_flag and self.current_pptx_filepath else tk.DISABLED)
        self.filemenu.entryconfig("另存为 PPTX...", state=state if has_pres else tk.DISABLED)
        
        self.prev_button.config(state=state if is_slide_selected and self.current_slide_index > 0 else tk.DISABLED)
        self.next_button.config(state=state if is_slide_selected and self.current_slide_index < len(self.presentation.slides) - 1 else tk.DISABLED)
        
        self.notes_text.config(state=state if is_slide_selected else tk.DISABLED)

        can_tts = self.dependencies.get('ffmpeg', False)
        can_png = self.dependencies.get('win32com', False) and self.dependencies.get('pymupdf', False)
        can_video = self.dependencies.get('ffmpeg', False)
        can_subtitle = self.dependencies.get('ffmpeg', False)
        
        self.one_click_button.config(state=state if has_slides and can_tts and can_png and can_video else tk.DISABLED)

        self.语音_srt_btn_current.config(state=state if is_slide_selected and can_tts else tk.DISABLED)
        self.语音_srt_btn_all.config(state=state if has_slides and can_tts else tk.DISABLED)
        self.语音_srt_spinbox.config(state=spinbox_state if has_slides and can_tts else "disabled")

        self.png图片_btn_current.config(state=state if is_slide_selected and can_png else tk.DISABLED)
        self.png图片_btn_all.config(state=state if has_slides and can_png else tk.DISABLED)
        self.png图片_spinbox.config(state=spinbox_state if has_slides and can_png else "disabled")

        self.合成视频_btn_current.config(state=state if is_slide_selected and can_video else tk.DISABLED)
        self.合成视频_btn_all.config(state=state if has_slides and can_video else tk.DISABLED)
        self.合成视频_spinbox.config(state=spinbox_state if has_slides and can_video else "disabled")
        
        self.subtitle_checkbutton.config(state=state if has_slides and can_video and can_subtitle else tk.DISABLED)
        self.subtitle_color_button.config(state=state if self.subtitle_var.get() and self.subtitle_checkbutton['state'] == tk.NORMAL else tk.DISABLED)
        
        can_combine = False
        if self.current_pptx_filepath and not self.is_processing:
            video_dir = Path(self.current_pptx_filepath).parent / config.VIDEO_OUTPUT_SUBDIR
            if video_dir.is_dir() and any(video_dir.glob('*.mp4')):
                can_combine = True
        self.combine_videos_button.config(state=tk.NORMAL if can_combine else tk.DISABLED)
        
        if is_slide_selected:
            num_slides = len(self.presentation.slides)
            dirty_indicator = "*" if self._presentation_dirty_flag else ""
            self.slide_label.config(text=f"幻灯片 {self.current_slide_index + 1}/{num_slides}{dirty_indicator}")
        elif has_pres:
            self.slide_label.config(text=f"{Path(self.current_pptx_filepath).name} (无幻灯片)")
        else:
            self.slide_label.config(text="未加载PPTX")    

    def _set_progress(self, current, total=None):
        if total is not None:
            self.progress_bar.config(maximum=total)
        self.progress_bar.config(value=current)
        self.root.update_idletasks()

    def _show_progress(self, show=True):
        if show:
            self.progress_bar.pack(side=tk.RIGHT, padx=5, pady=2)
        else:
            self.progress_bar.pack_forget()

    def _execute_in_main_thread(self, task):
        self.root.after(0, task)

    def set_status(self, message: str):
        self.status_var.set(message)
    
    def on_closing(self):
        if self._presentation_dirty_flag:
            if not messagebox.askyesno("退出确认", "有未保存的更改，确定要退出吗？"):
                return
        self.audio_player.quit()
        self.video_player.release()
        self.root.destroy()
        sys.exit(0)

    def _on_explorer_double_click(self, filepath, filetype, item_id):
        if self.audio_player.is_busy(): self.audio_player.stop()
        if self.video_player.is_busy(): self.video_player.stop()

        def do_action():
            if filetype == "folder":
                is_open = self.file_explorer.tree.item(item_id, "open")
                self.file_explorer.tree.item(item_id, open=not is_open)
                if not is_open: self.file_explorer._on_item_open(None)
            elif filetype == "pptx":
                self.load_pptx_file(filepath)
            elif filetype == "audio":
                self.audio_player.load_file(filepath, autoplay=True)
            elif filetype == "video":
                self.video_player.load_file(filepath, autoplay=True)
            elif filetype == "srt":
                try:
                    if sys.platform == "win32": os.startfile(filepath)
                    elif sys.platform == "darwin": subprocess.call(['open', filepath])
                    else: subprocess.call(['xdg-open', filepath])
                except Exception as e:
                    messagebox.showerror("打开文件失败", f"无法打开文件 '{Path(filepath).name}': {e}")
            else:
                self.show_format_error(filepath, "不支持的文件类型")
        
        self.root.after(100, do_action)

    def on_canvas_resize(self, event=None):
        if hasattr(self, '_canvas_resize_id'):
            self.root.after_cancel(self._canvas_resize_id)
        self._canvas_resize_id = self.root.after(250, self.render_current_slide_on_canvas)

    def _on_notes_modified(self, event=None):
        if self.notes_text.edit_modified():
            self._notes_modified_flag = True
            self._presentation_dirty_flag = True
            self.update_ui_state()

    def open_file_dialog(self):
        if self._presentation_dirty_flag:
            if not messagebox.askyesno("未保存更改", "当前PPTX有未保存更改，确定打开新文件并丢失更改吗？"):
                return
        filepath = filedialog.askopenfilename(
            title="打开PPTX文件",
            filetypes=(("PPTX 文件", "*.pptx"), ("所有文件", "*.*"))
        )
        if filepath:
            self.load_pptx_file(filepath)
    
    def load_pptx_file(self, filepath):
        if self.current_pptx_filepath == filepath and not self._presentation_dirty_flag:
            self.set_status(f"文件 '{Path(filepath).name}' 已加载。")
            return
        
        if self._presentation_dirty_flag:
            if not messagebox.askyesno("未保存更改", "当前PPTX有未保存更改，确定打开新文件并丢失更改吗？"):
                return
        
        self.clear_editor_panes(f"加载中: {Path(filepath).name}...")
        try:
            self.presentation = Presentation(filepath)
            self.current_pptx_filepath = filepath
            self._presentation_dirty_flag = False
            self._notes_modified_flag = False
            
            if self.presentation.slides:
                self.current_slide_index = 0
                self.load_slide_content_and_notes()
            else:
                self.clear_editor_panes(f"{Path(filepath).name} (无幻灯片)")

            self.file_explorer.navigate_to_path(filepath)
            self.set_status(f"已加载: {Path(filepath).name}")

        except Exception as e:
            self.clear_editor_panes(f"打开PPTX错误: {Path(filepath).name}")
            messagebox.showerror("打开PPTX错误", f"无法打开 '{Path(filepath).name}':\n{e}")
            traceback.print_exc()
        
        self.update_ui_state()
    
    def save_pptx_file(self):
        if not self.current_pptx_filepath:
            self.save_as_pptx_file()
            return
        
        if self._notes_modified_flag:
            self._update_presentation_with_current_notes()

        try:
            self.presentation.save(self.current_pptx_filepath)
            self._presentation_dirty_flag = False
            self.set_status(f"已保存: {Path(self.current_pptx_filepath).name}")
            self.update_ui_state()
        except Exception as e:
            messagebox.showerror("保存错误", f"无法保存文件:\n{e}")

    def save_as_pptx_file(self):
        if not self.presentation: return
        
        if self._notes_modified_flag:
            self._update_presentation_with_current_notes()
        
        filepath = filedialog.asksaveasfilename(
            title="PPTX另存为",
            defaultextension=".pptx",
            filetypes=(("PowerPoint 文件", "*.pptx"), ("所有文件", "*.*")),
            initialfile=Path(self.current_pptx_filepath).name if self.current_pptx_filepath else "untitled.pptx"
        )
        if not filepath: return
        
        try:
            self.presentation.save(filepath)
            self.current_pptx_filepath = filepath
            self._presentation_dirty_flag = False
            self.set_status(f"已另存为: {Path(filepath).name}")
            self.file_explorer.navigate_to_path(filepath)
            self.update_ui_state()
        except Exception as e:
            messagebox.showerror("另存为错误", f"无法保存文件:\n{e}")
            
    def clear_editor_panes(self, message="未加载PPTX文件"):
        self.presentation = None
        self.current_pptx_filepath = None
        self.current_slide_index = -1
        self.slide_images_tk.clear()
        
        self.slide_canvas.delete("all")
        
        self.notes_text.config(state=tk.NORMAL)
        self.notes_text.delete("1.0", tk.END)
        self.notes_text.edit_modified(False)
        
        self.srt_text.config(state=tk.NORMAL)
        self.srt_text.delete("1.0", tk.END)
        self.save_srt_button.config(state=tk.DISABLED)
        
        self._notes_modified_flag = False
        self._presentation_dirty_flag = False
        self.set_status(message)
        self.update_ui_state()

    def show_format_error(self, filepath, error_type="格式不对"):
        self.clear_editor_panes(f"{error_type}: {Path(filepath).name}")
        self.set_status(f"错误: {Path(filepath).name} ({error_type})")
        
    def load_slide_content_and_notes(self):
        if not self.presentation or not (0 <= self.current_slide_index < len(self.presentation.slides)):
            self.clear_editor_panes("无法加载幻灯片内容。")
            return
        
        self.render_current_slide_on_canvas()
        self.load_current_slide_notes()
        self.load_current_slide_srt()
        self.update_ui_state()
        self.sync_explorer_to_current_slide_audio()
    
    def render_current_slide_on_canvas(self):
        self.slide_canvas.delete("all")
        self.slide_images_tk.clear()
        if not self.presentation or self.current_slide_index == -1: return

        slide = self.presentation.slides[self.current_slide_index]
        pres_w, pres_h = self.presentation.slide_width, self.presentation.slide_height
        canvas_w, canvas_h = self.slide_canvas.winfo_width(), self.slide_canvas.winfo_height()

        if canvas_w <= 1 or canvas_h <= 1: return
        slide_w_px = utils.emu_to_pixels(pres_w)
        slide_h_px = utils.emu_to_pixels(pres_h)
        if slide_w_px == 0 or slide_h_px == 0: return

        self.scale_factor = min(canvas_w / slide_w_px, canvas_h / slide_h_px) * 0.98
        
        scaled_w = slide_w_px * self.scale_factor
        scaled_h = slide_h_px * self.scale_factor
        offset_x = (canvas_w - scaled_w) / 2
        offset_y = (canvas_h - scaled_h) / 2
        
        self.slide_canvas.create_rectangle(offset_x, offset_y, offset_x + scaled_w, offset_y + scaled_h, fill="white", outline="black")
        
        for shape in slide.shapes:
            try:
                left = utils.emu_to_pixels(shape.left) * self.scale_factor + offset_x
                top = utils.emu_to_pixels(shape.top) * self.scale_factor + offset_y
                width = utils.emu_to_pixels(shape.width) * self.scale_factor
                height = utils.emu_to_pixels(shape.height) * self.scale_factor
                
                if shape.has_text_frame and shape.text.strip():
                    font_size = 10
                    try:
                        font_size_pt = shape.text_frame.paragraphs[0].font.size.pt
                        if font_size_pt: font_size = int(font_size_pt * self.scale_factor * 0.75)
                    except (AttributeError, IndexError): pass
                    
                    self.slide_canvas.create_text(
                        left + width/2, top + height/2,
                        text=shape.text, width=max(10, width),
                        font=("Arial", max(4, font_size)), fill="black"
                    )
                elif hasattr(shape, 'image'):
                    if width > 0 and height > 0:
                        pil_img = Image.open(io.BytesIO(shape.image.blob))
                        tk_img = ImageTk.PhotoImage(pil_img.resize((int(width), int(height)), Image.Resampling.LANCZOS))
                        self.slide_images_tk.append(tk_img)
                        self.slide_canvas.create_image(left, top, image=tk_img, anchor=tk.NW)
            except Exception:
                pass

    def load_current_slide_notes(self):
        self.notes_text.config(state=tk.NORMAL)
        self.notes_text.delete("1.0", tk.END)
        notes_content = self._get_notes_for_slide(self.current_slide_index)
        if notes_content:
            self.notes_text.insert("1.0", notes_content)
        self.notes_text.edit_modified(False)
        self._notes_modified_flag = False

    def load_current_slide_srt(self):
        """加载当前幻灯片对应的SRT文件内容。"""
        self.srt_text.config(state=tk.NORMAL)
        self.srt_text.delete("1.0", tk.END)
        
        srt_content = ""
        srt_path = None
        if self.current_pptx_filepath and self.current_slide_index != -1:
            srt_dir = Path(self.current_pptx_filepath).parent / config.SUBTITLES_OUTPUT_SUBDIR
            srt_path = srt_dir / f"{self.current_slide_index + 1:03d}.srt"
            if srt_path.is_file():
                try:
                    srt_content = srt_path.read_text(encoding="utf-8")
                except Exception as e:
                    print(f"Error reading SRT file {srt_path.name}: {e}")
                    srt_content = f"Error reading file: {e}"

        if srt_content:
            self.srt_text.insert("1.0", srt_content)

        can_edit_srt = srt_path and srt_path.is_file()
        self.srt_text.config(state=tk.NORMAL if can_edit_srt else tk.DISABLED)
        self.save_srt_button.config(state=tk.NORMAL if can_edit_srt else tk.DISABLED)

    def save_srt_file(self):
        """保存SRT文本框中的内容到文件。"""
        if not self.current_pptx_filepath or self.current_slide_index == -1:
            return
            
        srt_dir = Path(self.current_pptx_filepath).parent / config.SUBTITLES_OUTPUT_SUBDIR
        srt_path = srt_dir / f"{self.current_slide_index + 1:03d}.srt"
        
        content_to_save = self.srt_text.get("1.0", tk.END)
        
        try:
            srt_dir.mkdir(parents=True, exist_ok=True)
            srt_path.write_text(content_to_save, encoding="utf-8")
            self.set_status(f"字幕文件 {srt_path.name} 已保存。")
            #messagebox.showinfo("保存成功", f"字幕文件 '{srt_path.name}' 已成功保存。")
        except Exception as e:
            messagebox.showerror("保存失败", f"无法保存字幕文件 '{srt_path.name}':\n{e}")
            self.set_status(f"字幕文件 {srt_path.name} 保存失败。")

    def _get_notes_for_slide(self, slide_idx):
        if not self.presentation or not (0 <= slide_idx < len(self.presentation.slides)):
            return ""
        slide = self.presentation.slides[slide_idx]
        notes_text = ""
        if slide.has_notes_slide:
            notes_slide = slide.notes_slide
            if notes_slide.notes_placeholder and notes_slide.notes_placeholder.has_text_frame:
                notes_text = notes_slide.notes_placeholder.text_frame.text.strip()
            else:
                for shape in notes_slide.shapes:
                    if shape.is_placeholder and hasattr(shape, 'placeholder_format') and shape.placeholder_format.type in (14, 7):
                        if shape.has_text_frame:
                            notes_text = shape.text_frame.text.strip()
                            if notes_text: break
                if not notes_text:
                    for shape in notes_slide.shapes:
                        if shape.has_text_frame:
                            notes_text = shape.text_frame.text.strip()
                            if notes_text: break
        return notes_text
    
    def _update_presentation_with_current_notes(self):
        if not (self.presentation and 0 <= self.current_slide_index < len(self.presentation.slides) and self._notes_modified_flag):
            return
        
        slide = self.presentation.slides[self.current_slide_index]
        notes_slide = slide.notes_slide
        text_frame = notes_slide.notes_text_frame
        
        if text_frame is None:
            text_frame = notes_slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(6), Inches(4)).text_frame
            text_frame.word_wrap = True

        new_text = self.notes_text.get("1.0", tk.END).strip()
        
        text_frame.clear() 
        p = text_frame.paragraphs[0] if text_frame.paragraphs else text_frame.add_paragraph()
        p.text = new_text

        self.notes_text.edit_modified(False)
        self._notes_modified_flag = False

    def prev_slide(self):
        if self._notes_modified_flag: self._update_presentation_with_current_notes()
        if self.presentation and self.current_slide_index > 0:
            self.current_slide_index -= 1
            self.load_slide_content_and_notes()
    
    def next_slide(self):
        if self._notes_modified_flag: self._update_presentation_with_current_notes()
        if self.presentation and self.current_slide_index < len(self.presentation.slides) - 1:
            self.current_slide_index += 1
            self.load_slide_content_and_notes()
    
    def choose_subtitle_color(self):
        color_info = colorchooser.askcolor(initialcolor=self.current_subtitle_color.get(), title="选择字幕文字颜色")
        if color_info and color_info[1]:
            self.current_subtitle_color.set(color_info[1])
            self.subtitle_color_preview.config(bg=self.current_subtitle_color.get())

    def open_tts_settings(self):
        """打开TTS参数设置窗口"""
        try:
            from tts_settings_ui import TTSSettingsUI
            # 创建设置窗口
            settings_window = TTSSettingsUI(parent=self.root)
            # 等待窗口关闭
            self.root.wait_window(settings_window.root)
            # 可以在这里处理用户保存的配置
            self.set_status("TTS设置已更新")
        except ImportError as e:
            messagebox.showerror("错误", f"无法加载TTS设置界面: {e}")
        except Exception as e:
            messagebox.showerror("错误", f"打开TTS设置时发生错误: {e}")
            
    def sync_views_to_notes_audio(self, audio_filepath_str):
        match = re.fullmatch(r"(\d{3,})\.(mp3|wav|ogg|flac)", Path(audio_filepath_str).name, re.IGNORECASE)
        if match and self.presentation:
            slide_idx = int(match.group(1)) - 1
            if 0 <= slide_idx < len(self.presentation.slides) and self.current_slide_index != slide_idx:
                if self._notes_modified_flag: self._update_presentation_with_current_notes()
                self.current_slide_index = slide_idx
                self.load_slide_content_and_notes()
                self.set_status(f"同步到幻灯片 {slide_idx + 1}")
    
    def sync_explorer_to_current_slide_audio(self):
        if not self.current_pptx_filepath or self.current_slide_index == -1: return
        audio_dir = Path(self.current_pptx_filepath).parent / config.AUDIO_OUTPUT_SUBDIR
        expected_stem = f"{self.current_slide_index + 1:03d}"
        for ext in config.AUDIO_EXTENSIONS:
            potential_file = audio_dir / (expected_stem + ext)
            if potential_file.exists():
                self.file_explorer.navigate_to_path(str(potential_file))
                break

    def _run_in_thread(self, target_fn, on_complete=None):
        def thread_target():
            self.update_ui_state(is_processing=True)
            result = None
            try:
                result = target_fn()
            except Exception as e:
                print(f"后台任务 '{target_fn.__name__}' 发生严重错误: {e}")
                traceback.print_exc()
                self.root.after(0, self.set_status, f"任务失败: {e}")
            finally:
                def final_callback():
                    self.update_ui_state(is_processing=False)
                    if on_complete:
                        on_complete(result)

                self.root.after(0, final_callback)
    
        threading.Thread(target=thread_target, daemon=True).start()

    def trigger_notes_to_speech(self):
        if self.current_slide_index == -1: return
        if self._notes_modified_flag:
            self._update_presentation_with_current_notes()
        
        slide_idx = self.current_slide_index
        notes_text = self._get_notes_for_slide(slide_idx)
        
        if not notes_text.strip():
            messagebox.showinfo("无备注", f"幻灯片 {slide_idx + 1} 没有备注内容，无法生成语音。")
            return

        def task():
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            success = loop.run_until_complete(
                tts_worker.convert_slide_to_speech_async(
                    slide_idx, notes_text, Path(self.current_pptx_filepath).parent, self.set_status
                )
            )
            loop.close()
            
            final_msg = f"幻灯片 {slide_idx+1} TTS/SRT 生成 {'成功' if success else '失败'}。"
            self.root.after(0, lambda: messagebox.showinfo("完成", final_msg))
            self.root.after(0, self.set_status, final_msg)
            return success

        def on_task_complete(was_successful):
            # 刷新文件浏览器和SRT编辑器
            self.file_explorer.populate_root()
            self.load_current_slide_srt()

            if was_successful:
                slide_idx_for_path = self.current_slide_index
                audio_dir = Path(self.current_pptx_filepath).parent / config.AUDIO_OUTPUT_SUBDIR
                expected_stem = f"{slide_idx_for_path + 1:03d}"
                found_audio_file = None
                for ext in config.AUDIO_EXTENSIONS:
                    potential_file = audio_dir / (expected_stem + ext)
                    if potential_file.exists():
                        found_audio_file = str(potential_file)
                        break
                
                if found_audio_file:
                    self.root.after(100, self.audio_player.load_file, found_audio_file, True)

        self.set_status(f"开始为幻灯片 {self.current_slide_index+1} 生成语音...")
        self._run_in_thread(task, on_complete=on_task_complete)

    def trigger_all_notes_to_speech(self):
        if self._notes_modified_flag: self._update_presentation_with_current_notes()
        slides_data = [(idx, self._get_notes_for_slide(idx)) for idx, slide in enumerate(self.presentation.slides) if self._get_notes_for_slide(idx)]
        
        if not slides_data:
            messagebox.showinfo("无备注", "所有幻灯片均无备注内容。")
            return

        concurrency = int(self.tts_concurrency_var.get())
        
        def task():
            import asyncio
            self._show_progress()
            self._set_progress(0, len(slides_data))
            
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            s, f = loop.run_until_complete(
                tts_worker.run_all_slides_to_speech(
                    slides_data, Path(self.current_pptx_filepath).parent, concurrency, self.set_status, lambda v: self._set_progress(v)
                )
            )
            loop.close()
            
            self._show_progress(False)
            final_msg = f"批量TTS/SRT完成: {s}成功, {f}失败。"
            self.root.after(0, lambda: messagebox.showinfo("完成", final_msg))
            self.root.after(0, self.set_status, final_msg)

        def on_complete(result):
            self.file_explorer.populate_root()
            self.load_current_slide_srt() # 刷新当前页的SRT编辑器

        self.set_status(f"开始批量生成语音/SRT...")
        self._run_in_thread(task, on_complete=on_complete)

    def trigger_convert_current_slide_to_png(self):
        if self.current_slide_index == -1: return
        slide_idx_plus_1 = self.current_slide_index + 1
        
        def task():
            success = png_worker.run_full_png_conversion(
                self.current_pptx_filepath,
                len(self.presentation.slides),
                1,
                slide_idx_plus_1,
                self._execute_in_main_thread,
                self.set_status,
                None
            )
            final_msg = f"幻灯片 {slide_idx_plus_1} PNG 生成 {'成功' if success else '失败'}。"
            self.root.after(0, lambda: messagebox.showinfo("完成", final_msg))
            self.root.after(0, self.set_status, final_msg)

        self.set_status(f"开始为幻灯片 {slide_idx_plus_1} 生成PNG...")
        self._run_in_thread(task, on_complete=lambda result: self.file_explorer.populate_root())

    def trigger_convert_all_slides_to_png(self):
        if not (self.presentation and self.presentation.slides): return
        concurrency = int(self.png_concurrency_var.get())
        
        def task():
            self._show_progress()
            success = png_worker.run_full_png_conversion(
                self.current_pptx_filepath,
                len(self.presentation.slides),
                concurrency,
                None,
                self._execute_in_main_thread,
                self.set_status,
                lambda v, t=None: self._set_progress(v, t)
            )
            self._show_progress(False)
            final_msg = f"批量PNG生成 {'成功' if success else '失败'}。"
            self.root.after(0, lambda: messagebox.showinfo("完成", final_msg))
            self.root.after(0, self.set_status, final_msg)

        self.set_status(f"开始批量生成PNG...")
        self._run_in_thread(task, on_complete=lambda result: self.file_explorer.populate_root())
    
    def _get_subtitle_config(self):
        return {
            "enabled": self.subtitle_var.get(),
            "color": self.current_subtitle_color.get(),
            "font_path": self.font_path_for_subtitles,
        }

    def trigger_create_current_slide_video(self):
        if self.current_slide_index == -1: return
        slide_num = self.current_slide_index + 1
        
        def task():
            result = video_worker._create_single_slide_video_task(
                slide_num,
                Path(self.current_pptx_filepath).parent,
                self._get_subtitle_config(),
                self.set_status
            )
            success = result == 'success'
            final_msg = f"幻灯片 {slide_num} 视频生成 {'成功' if success else f'失败 ({result})'}。"
            self.root.after(0, lambda: messagebox.showinfo("完成", final_msg))
            self.root.after(0, self.set_status, final_msg)
            return success

        def on_complete(was_successful):
            self.file_explorer.populate_root()
            if was_successful:
                slide_num_for_path = self.current_slide_index + 1
                video_path = Path(self.current_pptx_filepath).parent / config.VIDEO_OUTPUT_SUBDIR / f"{slide_num_for_path:03d}.mp4"
                if video_path.exists():
                    self.root.after(100, self.video_player.load_file, str(video_path), True)
        
        self.set_status(f"开始为幻灯片 {self.current_slide_index + 1} 合成视频...")
        self._run_in_thread(task, on_complete=on_complete)

    def trigger_create_all_videos(self):
        if not (self.presentation and self.presentation.slides): return
        
        concurrency = int(self.video_concurrency_var.get())
        slides_info = list(range(1, len(self.presentation.slides) + 1))
        
        def task():
            self._show_progress()
            success = video_worker.run_create_all_videos(
                slides_info,
                self.current_pptx_filepath,
                concurrency,
                self._get_subtitle_config(),
                self.set_status,
                lambda v, t=None: self._set_progress(v, t)
            )
            self._show_progress(False)
            final_msg = f"批量视频合成 {'成功' if success else '失败'}。"
            self.root.after(0, lambda: messagebox.showinfo("完成", final_msg))
            self.root.after(0, self.set_status, final_msg)
            return success

        def on_complete(was_successful):
            self.file_explorer.populate_root()
            if was_successful and slides_info:
                first_video_path = Path(self.current_pptx_filepath).parent / config.VIDEO_OUTPUT_SUBDIR / f"{slides_info[0]:03d}.mp4"
                if first_video_path.exists():
                    self.root.after(100, self.video_player.load_file, str(first_video_path), True)

        self.set_status("开始批量合成视频...")
        self._run_in_thread(task, on_complete=on_complete)
    
    def trigger_combine_all_videos(self):
        def task():
            success, result_msg_or_path = video_worker.run_combine_all_videos(
                self.current_pptx_filepath,
                self.set_status
            )
            return success, result_msg_or_path

        def on_complete(result):
            self.file_explorer.populate_root()
            if result:
                success, path_or_msg = result
                if success:
                    final_msg = f"视频合并成功"
                    messagebox.showinfo("完成", f"{final_msg}: {Path(path_or_msg).name}")
                    self.set_status(final_msg)
                    if Path(path_or_msg).exists():
                         self.root.after(100, self.video_player.load_file, str(path_or_msg), True)
                else:
                    final_msg = f"视频合并失败"
                    messagebox.showwarning("失败", f"{final_msg}: {path_or_msg}")
                    self.set_status(final_msg)

        self.set_status("开始合并所有视频...")
        self._run_in_thread(task, on_complete=on_complete)

    def trigger_one_click_generate_all(self):
        if self._notes_modified_flag: self._update_presentation_with_current_notes()
        
        concurrencies = {
            'tts': int(self.tts_concurrency_var.get()),
            'png': int(self.png_concurrency_var.get()),
            'video': int(self.video_concurrency_var.get())
        }
        
        def task():
            self._show_progress()
            
            def update_step_progress(step, total, message):
                self._set_progress(step, total)
                self.set_status(f"步骤 {step}/{total}: {message}")

            success, results, final_video_path = orchestrator.run_one_click_generation(
                self.presentation,
                self.current_pptx_filepath,
                concurrencies,
                self._get_subtitle_config(),
                self._execute_in_main_thread,
                self.set_status,
                update_step_progress
            )
            
            self._show_progress(False)
            final_title = "“一键生成”完成" if success else "“一键生成”部分完成或失败"
            final_msg = "所有步骤已执行。\n\n结果:\n- " + "\n- ".join(results)
            
            if success:
                self.root.after(0, lambda: messagebox.showinfo(final_title, final_msg))
                if final_video_path:
                    self.root.after(100, self.video_player.load_file, final_video_path, True)
            else:
                self.root.after(0, lambda: messagebox.showwarning(final_title, final_msg))
            
            self.root.after(0, self.set_status, final_title)
            return success

        confirm = messagebox.askyesno("确认操作", "“一键生成全部”将依次执行所有步骤并可能覆盖现有文件。\n是否继续？")
        if confirm:
            self._run_in_thread(task, on_complete=lambda result: self.file_explorer.populate_root())
    
# === File End: app.py ===

# === File Start: config.py ===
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
DEFAULT_SUBTITLE_MARGIN_BOTTOM_PERCENT = 0.02 # 占视频高度的百分比
DEFAULT_SUBTITLE_AREA_WIDTH_PERCENT = 0.90 # 占视频宽度的百分比
SUBTITLE_SCROLL_SPEED_FACTOR = 30 # 用于滚动字幕（暂未使用，保留）

# FFmpeg 烧录 SRT 字幕样式
FFMPEG_SUBTITLE_FONT_SIZE_PT = 12 # 磅值大小 (points)

# --- 默认并发数 ---
DEFAULT_TTS_CONCURRENCY = 2
DEFAULT_PNG_CONCURRENCY = 2
DEFAULT_VIDEO_CONCURRENCY = 1
# === File End: config.py ===

# === File Start: file_explorer.py ===
# file_explorer.py
"""
UI组件：封装了文件浏览器的所有逻辑 (ttk.Treeview)。
"""
import os
import tkinter as tk
from tkinter import ttk
from pathlib import Path

# 项目内部模块
import config

class FileExplorer:
    def __init__(self, parent_frame: ttk.Frame, double_click_callback: callable):
        """
        初始化文件浏览器。

        Args:
            parent_frame: 用于放置Treeview的父框架。
            double_click_callback: 当用户双击条目时调用的回调函数。
                                  该回调接收 (filepath, filetype) 两个参数。
        """
        self.tree = ttk.Treeview(parent_frame, selectmode="browse")
        self.double_click_callback = double_click_callback

        # --- 设置滚动条 ---
        tree_scrollbar_y = ttk.Scrollbar(parent_frame, orient="vertical", command=self.tree.yview)
        tree_scrollbar_x = ttk.Scrollbar(parent_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=tree_scrollbar_y.set, xscrollcommand=tree_scrollbar_x.set)

        # --- 布局 ---
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)
        tree_scrollbar_x.pack(side=tk.BOTTOM, fill=tk.X)

        # --- 绑定事件 ---
        self.tree.bind("<<TreeviewOpen>>", self._on_item_open)
        self.tree.bind("<Double-1>", self._on_item_double_click)

        # --- 初始化内容 ---
        self.populate_root()

    def populate_root(self):
        """填充根节点，即驱动器或主目录。"""
        # 清空现有内容
        for item in self.tree.get_children():
            self.tree.delete(item)

        drives = []
        if os.name == 'nt':
            # 获取所有存在的驱动器号
            drives = [f"{chr(d)}:\\" for d in range(ord('A'), ord('Z') + 1) if os.path.exists(f"{chr(d)}:\\")]
        
        # 如果没有驱动器 (例如在Linux/macOS上)，或获取失败，则使用备选方案
        if not drives:
            drives.append(str(Path.home()))
            if os.path.exists("/") and "/" not in drives:
                drives.insert(0, "/")
        
        for drive_path_str in drives:
            try:
                node = self.tree.insert("", "end", text=drive_path_str, values=[drive_path_str, "folder"], open=False)
                # 插入一个虚拟子节点，以便显示展开图标
                self._add_dummy_node(node, drive_path_str)
            except PermissionError:
                self.tree.insert("", "end", text=f"{drive_path_str} [无权限]", values=[drive_path_str, "error_folder"], open=False)
            except Exception as e:
                print(f"Error adding root path {drive_path_str}: {e}")

    def _populate_directory(self, parent_node_id: str, path: str):
        """填充指定目录下的子节点。"""
        # 删除虚拟节点
        for child_id in self.tree.get_children(parent_node_id):
            self.tree.delete(child_id)

        try:
            items_in_dir = os.listdir(path)
        except PermissionError:
            self.tree.insert(parent_node_id, "end", text="[无权限]", values=[path, "error_folder"])
            return
        
        folders, files = [], []
        for item_name in items_in_dir:
            # 忽略隐藏文件和链接
            if item_name.startswith('.'): continue
            full_path = os.path.join(path, item_name)
            if os.path.islink(full_path): continue
            
            try:
                if os.path.isdir(full_path):
                    folders.append(item_name)
                else:
                    files.append(item_name)
            except (PermissionError, FileNotFoundError):
                continue
        
        # 分别排序并插入
        folders.sort(key=str.lower)
        files.sort(key=str.lower)

        for folder_name in folders:
            full_path = os.path.join(path, folder_name)
            node = self.tree.insert(parent_node_id, "end", text=folder_name, values=[full_path, "folder"], open=False)
            self._add_dummy_node(node, full_path)
            
        for file_name in files:
            ext = os.path.splitext(file_name)[1].lower()
            file_type = "pptx" if ext == '.pptx' else \
                        "audio" if ext in config.AUDIO_EXTENSIONS else \
                        "video" if ext in config.VIDEO_EXTENSIONS else \
                        "srt" if ext == '.srt' else "file"
            full_path = os.path.join(path, file_name)
            self.tree.insert(parent_node_id, "end", text=file_name, values=[full_path, file_type])

    def _add_dummy_node(self, node_id: str, path: str):
        """检查目录是否为空，如果不为空则添加一个虚拟子节点以显示展开图标。"""
        try:
            # os.scandir is more efficient than os.listdir
            for entry in os.scandir(path):
                if not entry.name.startswith('.'):
                    self.tree.insert(node_id, "end", text="dummy")
                    break
        except (PermissionError, FileNotFoundError):
            pass

    def _on_item_open(self, event):
        """当用户展开一个目录时触发。"""
        focused_node_id = self.tree.focus()
        if not focused_node_id: return
        
        item_values = self.tree.item(focused_node_id, "values")
        if not item_values or item_values[1] != "folder": return

        path = item_values[0]
        children = self.tree.get_children(focused_node_id)
        # 只有当子节点是虚拟节点时才填充
        if children and self.tree.item(children[0], 'text') == "dummy":
            self._populate_directory(focused_node_id, path)

    def _on_item_double_click(self, event):
        """当用户双击一个条目时触发，调用回调函数。"""
        item_id = self.tree.identify_row(event.y)
        if not item_id: return
        
        self.tree.selection_set(item_id)
        item_values = self.tree.item(item_id, "values")
        if not item_values: return
        
        filepath, filetype = item_values[0], item_values[1]
        self.double_click_callback(filepath, filetype, item_id)

    def navigate_to_path(self, target_path_str: str):
        """自动展开树状视图并选中指定的文件或目录路径。"""
        target_path = Path(target_path_str).resolve()
        if not target_path.exists():
            print(f"Navigation path does not exist: {target_path}")
            return

        # 逐级展开路径
        components = target_path.parent.parts
        current_node_id = ""
        
        # 从根节点开始匹配
        # 对于Windows，第一个组件是驱动器号（例如 'C:\\'）
        # 对于Linux/macOS，第一个组件是'/'
        path_so_far = components[0]
        if os.name == 'nt':
             # Windows路径的第一个组件是驱动器号，需要加上'\'
             path_so_far += '\\'
        
        node_id_to_check = ""
        for child_id in self.tree.get_children(""):
            if Path(self.tree.item(child_id, "values")[0]).resolve() == Path(path_so_far).resolve():
                node_id_to_check = child_id
                break
        
        if not node_id_to_check: return # 驱动器或根目录未找到
        current_node_id = node_id_to_check
        
        # 遍历路径的其余部分
        for part in components[1:]:
            self.tree.item(current_node_id, open=True)
            self._on_item_open(None) # 手动触发内容加载
            self.tree.update_idletasks() # 确保UI更新

            found_child = None
            for child_id in self.tree.get_children(current_node_id):
                if self.tree.item(child_id, "text") == part:
                    found_child = child_id
                    break
            
            if found_child:
                current_node_id = found_child
            else:
                return # 路径中的某个部分未找到
        
        # 展开最后一级目录并选中目标文件
        self.tree.item(current_node_id, open=True)
        self._on_item_open(None)
        self.tree.update_idletasks()
        
        for child_id in self.tree.get_children(current_node_id):
            if self.tree.item(child_id, "text") == target_path.name:
                self.tree.selection_set(child_id)
                self.tree.focus(child_id)
                self.tree.see(child_id)
                break
# === File End: file_explorer.py ===

# === File Start: main.py ===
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
# === File End: main.py ===

# === File Start: media_players.py ===
# media_players.py
"""
UI组件：封装了音频播放器(Pygame)和视频播放器(VLC)的逻辑。
"""
import os
import time
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path

# 第三方库
import pygame
import vlc

# 项目内部模块
import config
from utils import format_time_hhmmss

class AudioPlayer:
    """封装了基于Pygame的音频播放器。"""

    def __init__(self, parent_frame: ttk.LabelFrame, sync_callback: callable):
        """
        初始化音频播放器。

        Args:
            parent_frame: 放置播放器控件的父框架 (一个LabelFrame)。
            sync_callback: 当播放特定格式的音频文件时，用于同步主视图的回调。
        """
        self.root = parent_frame.winfo_toplevel()
        self.sync_callback = sync_callback
        
        self.current_path = None
        self.is_playing = False
        self.is_paused = False
        self.playlist = []
        self.playlist_idx = -1
        
        try:
            pygame.mixer.init()
            self.player_ready = True
        except pygame.error:
            self.player_ready = False
            messagebox.showwarning("音频播放器错误", "Pygame Mixer 初始化失败，音频功能可能受限。")

        # --- UI 组件 ---
        self.file_label = ttk.Label(parent_frame, text="未选择音频文件", wraplength=400)
        self.file_label.pack(pady=5, padx=5, fill=tk.X)
        
        controls_frame = ttk.Frame(parent_frame)
        controls_frame.pack(pady=2)

        self.prev_button = ttk.Button(controls_frame, text="上一个", command=self.play_prev, state=tk.DISABLED)
        self.play_pause_button = ttk.Button(controls_frame, text="播放/暂停", command=self.toggle_play_pause, state=tk.DISABLED)
        self.next_button = ttk.Button(controls_frame, text="下一个", command=self.play_next, state=tk.DISABLED)
        self.stop_button = ttk.Button(controls_frame, text="停止", command=self.stop, state=tk.DISABLED)
        
        self.prev_button.pack(side=tk.LEFT, padx=2)
        self.play_pause_button.pack(side=tk.LEFT, padx=2)
        self.next_button.pack(side=tk.LEFT, padx=2)
        self.stop_button.pack(side=tk.LEFT, padx=2)

    def load_file(self, filepath: str, autoplay: bool = False):
        if not self.player_ready: return
        self.stop()
        
        self.current_path = filepath
        self.file_label.config(text=f"准备: {Path(filepath).name}")
        self.play_pause_button.config(state=tk.NORMAL)
        
        # 构建播放列表
        current_dir = Path(filepath).parent
        try:
            self.playlist = sorted(
                [str(item) for item in current_dir.iterdir() if item.is_file() and item.suffix.lower() in config.AUDIO_EXTENSIONS],
                key=lambda p: Path(p).name.lower()
            )
            self.playlist_idx = self.playlist.index(filepath)
        except (ValueError, FileNotFoundError):
            self.playlist = []
            self.playlist_idx = -1
            
        self._update_nav_buttons_state()
        
        # 尝试与主视图同步
        if self.sync_callback:
            self.sync_callback(filepath)
            
        if autoplay:
            self.play()

    def play(self):
        if not self.current_path or not self.player_ready: return
        try:
            if self.is_paused:
                pygame.mixer.music.unpause()
            else:
                pygame.mixer.music.load(self.current_path)
                pygame.mixer.music.play()
            
            self.is_playing = True
            self.is_paused = False
            self.stop_button.config(state=tk.NORMAL)
        except pygame.error as e:
            messagebox.showerror("音频播放错误", f"无法播放 '{Path(self.current_path).name}':\n{e}")
            self.current_path = None
    
    def pause(self):
        if self.is_playing and not self.is_paused:
            pygame.mixer.music.pause()
            self.is_paused = True
            self.is_playing = False

    def stop(self):
        if self.player_ready and pygame.mixer.get_init():
            pygame.mixer.music.stop()
            pygame.mixer.music.unload()
        self.is_playing = False
        self.is_paused = False
        self.stop_button.config(state=tk.DISABLED)
        self.play_pause_button.config(state=tk.NORMAL if self.current_path else tk.DISABLED)
        
    def toggle_play_pause(self):
        if self.is_playing:
            self.pause()
        else:
            self.play()

    def play_prev(self):
        if self.playlist and self.playlist_idx > 0:
            self.playlist_idx -= 1
            self.load_file(self.playlist[self.playlist_idx], autoplay=True)
            
    def play_next(self):
        if self.playlist and self.playlist_idx < len(self.playlist) - 1:
            self.playlist_idx += 1
            self.load_file(self.playlist[self.playlist_idx], autoplay=True)

    def _update_nav_buttons_state(self):
        can_prev = self.playlist and self.playlist_idx > 0
        can_next = self.playlist and self.playlist_idx < len(self.playlist) - 1
        self.prev_button.config(state=tk.NORMAL if can_prev else tk.DISABLED)
        self.next_button.config(state=tk.NORMAL if can_next else tk.DISABLED)

    def is_busy(self):
        return self.is_playing or self.is_paused
    
    def quit(self):
        if self.player_ready and pygame.mixer.get_init():
            pygame.mixer.quit()



# media_players.py - 修正后的 VideoPlayer 类

class VideoPlayer:
    """封装了基于VLC的视频播放器。"""
    
    def __init__(self, parent_frame: ttk.LabelFrame):
        self.root = parent_frame.winfo_toplevel()
        self.current_path = None
        self.playlist = []
        self.playlist_idx = -1
        self._is_dragging_slider = False
        self._update_id = None
        
        # --- VLC 初始化 ---
        try:
            vlc_args = ["--no-xlib", "--no-video-title-show", "--no-stats", "--no-osd", "--verbose=0"]
            os.environ['VLC_PLUGIN_PATH'] = str(config.VLC_PLUGIN_PATH)
            self.instance = vlc.Instance(vlc_args)
            self.player = self.instance.media_player_new()
            self.player_ready = True
        except Exception as e:
            self.player_ready = False
            messagebox.showwarning("视频播放器错误", f"VLC 初始化失败: {e}\n视频功能将不可用。")

        # --- UI 组件 (这部分代码不变，为简洁省略) ---
        self.file_label = ttk.Label(parent_frame, text="未选择视频文件", wraplength=400)
        self.video_display = tk.Frame(parent_frame, bg="black", width=300, height=200)
        progress_frame = ttk.Frame(parent_frame)
        self.current_time_var = tk.StringVar(value="00:00:00")
        self.total_time_var = tk.StringVar(value="00:00:00")
        self.position_var = tk.DoubleVar(value=0.0)
        self.time_label_current = ttk.Label(progress_frame, textvariable=self.current_time_var)
        self.progress_slider = ttk.Scale(progress_frame, from_=0.0, to=1.0, orient=tk.HORIZONTAL, variable=self.position_var, command=self._seek)
        self.time_label_total = ttk.Label(progress_frame, textvariable=self.total_time_var)
        controls_frame = ttk.Frame(parent_frame)
        self.prev_button = ttk.Button(controls_frame, text="上一个", command=self.play_prev, state=tk.DISABLED)
        self.play_pause_button = ttk.Button(controls_frame, text="播放/暂停", command=self.toggle_play_pause, state=tk.DISABLED)
        self.next_button = ttk.Button(controls_frame, text="下一个", command=self.play_next, state=tk.DISABLED)
        self.stop_button = ttk.Button(controls_frame, text="停止", command=self.stop, state=tk.DISABLED)
        self.file_label.pack(pady=5, padx=5, fill=tk.X)
        self.video_display.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        progress_frame.pack(fill=tk.X, padx=5, pady=2)
        self.time_label_current.pack(side=tk.LEFT)
        self.progress_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.time_label_total.pack(side=tk.RIGHT)
        controls_frame.pack(pady=2)
        self.prev_button.pack(side=tk.LEFT, padx=2)
        self.play_pause_button.pack(side=tk.LEFT, padx=2)
        self.next_button.pack(side=tk.LEFT, padx=2)
        self.stop_button.pack(side=tk.LEFT, padx=2)

        if self.player_ready:
            self._setup_vlc_events()
            self.progress_slider.bind("<ButtonPress-1>", self._on_slider_press)
            self.progress_slider.bind("<ButtonRelease-1>", self._on_slider_release)

    def _setup_vlc_events(self):
        em = self.player.event_manager()
        em.event_attach(vlc.EventType.MediaPlayerEndReached, self._on_end_reached)
        em.event_attach(vlc.EventType.MediaPlayerStopped, self._on_stopped)
        em.event_attach(vlc.EventType.MediaPlayerPlaying, self._on_playing)
        em.event_attach(vlc.EventType.MediaPlayerPaused, self._on_paused)

    def load_file(self, filepath: str, autoplay: bool = False):
        if not self.player_ready: return
        self.stop(internal_call=True) # 停止当前播放，标记为内部调用
        
        self.current_path = filepath
        self.file_label.config(text=f"准备: {Path(filepath).name}")
        
        try:
            media = self.instance.media_new_path(str(Path(filepath).resolve()))
            self.player.set_media(media)
            media.release()
            
            if os.name == 'nt':
                self.player.set_hwnd(self.video_display.winfo_id())
            else:
                self.player.set_xwindow(self.video_display.winfo_id())

        except Exception as e:
            messagebox.showerror("加载视频错误", f"无法加载视频 '{Path(filepath).name}':\n{e}")
            self.current_path = None
            return

        self.play_pause_button.config(state=tk.NORMAL)

        current_dir = Path(filepath).parent
        try:
            self.playlist = sorted(
                [str(item) for item in current_dir.iterdir() if item.is_file() and item.suffix.lower() in config.VIDEO_EXTENSIONS],
                key=lambda p: Path(p).name.lower()
            )
            self.playlist_idx = self.playlist.index(filepath)
        except (ValueError, FileNotFoundError):
            self.playlist = []
            self.playlist_idx = -1
        self._update_nav_buttons_state()
        
        if autoplay:
            self.root.after(100, self.play)

    # --- 修正后的方法 ---

    def play(self):
        """播放当前加载的媒体。如果播放器已停止，则重新加载媒体再播放。"""
        if not self.current_path or not self.player_ready:
            return
            
        current_state = self.player.get_state()
        
        # 如果播放器处于停止/结束/错误状态，需要重新加载媒体才能播放
        if current_state in [vlc.State.Stopped, vlc.State.Ended, vlc.State.Error, vlc.State.NothingSpecial]:
            # 创建新的媒体对象并设置给播放器
            media = self.instance.media_new_path(self.current_path)
            self.player.set_media(media)
            media.release()

        # 无论之前状态如何，现在调用play()都是有效的
        self.player.play()

    def toggle_play_pause(self):
        """智能地切换播放/暂停状态。"""
        if not self.player_ready or not self.current_path:
            return
        
        current_state = self.player.get_state()
        if current_state == vlc.State.Playing:
            self.player.pause()
        elif current_state == vlc.State.Paused:
            self.player.pause()  # VLC的pause()是切换
        else: # 包括 Stopped, Ended, Error 等状态
            self.play() # 调用我们修正过的play方法

    def stop(self, internal_call=False):
        """停止播放。增加一个内部调用标志以避免不必要的UI更新。"""
        if self.player_ready and self.player.get_media() and self.player.is_playing():
            self.player.stop()
        # 只有在用户主动点击停止时才重置标签，加载新文件时不重置
        if not internal_call:
             self.file_label.config(text=f"已停止: {Path(self.current_path).name if self.current_path else '无文件'}")


    # --- 其他方法保持不变 ---

    def play_prev(self):
        if self.playlist and self.playlist_idx > 0:
            self.playlist_idx -= 1
            self.load_file(self.playlist[self.playlist_idx], autoplay=True)

    def play_next(self):
        if self.playlist and self.playlist_idx < len(self.playlist) - 1:
            self.playlist_idx += 1
            self.load_file(self.playlist[self.playlist_idx], autoplay=True)

    def _on_playing(self, event):
        self.stop_button.config(state=tk.NORMAL)
        self._start_progress_update()

    def _on_paused(self, event):
        self._stop_progress_update()
    
    def _on_stopped(self, event):
        self._stop_progress_update(reset=True)
        self.stop_button.config(state=tk.DISABLED)
    
    def _on_end_reached(self, event):
        # 触发 on_stopped 来重置UI
        self._on_stopped(event)
        # 延迟播放下一个，给UI一点响应时间
        self.root.after(100, self.play_next)

    def _update_progress(self):
        if not self.player_ready or not self.player.is_playing():
            self._stop_progress_update()
            return
        
        if not self._is_dragging_slider:
            pos = self.player.get_position()
            if pos > -1: self.position_var.set(pos)
        
        total_time = self.player.get_length()
        current_time = self.player.get_time()
        # 只有在能获取到有效时间时才更新
        if total_time > 0:
            self.total_time_var.set(format_time_hhmmss(total_time))
            self.current_time_var.set(format_time_hhmmss(current_time))

        self._update_id = self.root.after(200, self._update_progress)

    def _start_progress_update(self):
        if self._update_id: self.root.after_cancel(self._update_id)
        self._update_progress()

    def _stop_progress_update(self, reset=False):
        if self._update_id:
            self.root.after_cancel(self._update_id)
            self._update_id = None
        if reset:
            self.position_var.set(0.0)
            self.current_time_var.set("00:00:00")
            # 不重置总时长，除非加载新文件
            # self.total_time_var.set("00:00:00")

    def _seek(self, value):
        if self.player_ready and self.player.get_media() and self.player.is_seekable():
            if not self._is_dragging_slider:
                self.player.set_position(float(value))

    def _on_slider_press(self, event):
        self._is_dragging_slider = True

    def _on_slider_release(self, event):
        self._is_dragging_slider = False
        self._seek(self.position_var.get())

    def _update_nav_buttons_state(self):
        can_prev = self.playlist and self.playlist_idx > 0
        can_next = self.playlist and self.playlist_idx < len(self.playlist) - 1
        self.prev_button.config(state=tk.NORMAL if can_prev else tk.DISABLED)
        self.next_button.config(state=tk.NORMAL if can_next else tk.DISABLED)
    
    def is_busy(self):
        return self.player_ready and self.player.is_playing()

    def release(self):
        if self.player_ready:
            self.player.release()
# === File End: media_players.py ===

# === File Start: test_config_save.py ===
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
# === File End: test_config_save.py ===

# === File Start: test_edge_tts.py ===
#!/usr/bin/env python3
"""
测试 edge-tts 功能的简化脚本
用于诊断为什么在代码中无法生成音频文件
"""
import asyncio
import os
from pathlib import Path
import edge_tts

async def test_edge_tts_simple():
    """简单测试 edge-tts 功能"""
    print("=== 开始测试 edge-tts ===")
    
    # 测试文本
    text = "这部分我们为教育工作者呈现一幅人工智能在教育中应用的技术全景图。"
    voice = "zh-CN-YunxiNeural"
    
    # 输出文件路径
    output_file = Path("test_simple.mp3")
    
    try:
        print(f"正在生成音频: {text}")
        print(f"使用语音: {voice}")
        print(f"输出文件: {output_file.absolute()}")
        
        # 创建 Communicate 对象
        communicate = edge_tts.Communicate(text, voice)
        
        # 方法1: 直接保存到文件
        print("\n--- 方法1: 使用 save() 方法 ---")
        try:
            await communicate.save(str(output_file))
            if output_file.exists():
                size = output_file.stat().st_size
                print(f"✓ 成功生成文件: {output_file} (大小: {size} 字节)")
            else:
                print("✗ 文件未生成")
        except Exception as e:
            print(f"✗ save() 方法失败: {e}")
        
        # 方法2: 流式处理（类似原代码）
        print("\n--- 方法2: 使用 stream() 方法 ---")
        output_file2 = Path("test_stream.mp3")
        try:
            audio_data = b""
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_data += chunk["data"]
            
            if audio_data:
                with open(output_file2, "wb") as f:
                    f.write(audio_data)
                
                if output_file2.exists():
                    size = output_file2.stat().st_size
                    print(f"✓ 成功生成文件: {output_file2} (大小: {size} 字节)")
                else:
                    print("✗ 文件未生成")
            else:
                print("✗ 未获取到音频数据")
                
        except Exception as e:
            print(f"✗ stream() 方法失败: {e}")
            import traceback
            traceback.print_exc()
        
        # 方法3: 测试到指定目录
        print("\n--- 方法3: 测试到 test_output 目录 ---")
        test_dir = Path("test_output/audio")
        test_dir.mkdir(parents=True, exist_ok=True)
        output_file3 = test_dir / "test_method3.mp3"
        
        try:
            communicate = edge_tts.Communicate(text, voice)
            await communicate.save(str(output_file3))
            
            if output_file3.exists():
                size = output_file3.stat().st_size
                print(f"✓ 成功生成文件: {output_file3} (大小: {size} 字节)")
            else:
                print("✗ 文件未生成")
        except Exception as e:
            print(f"✗ 方法3失败: {e}")
            import traceback
            traceback.print_exc()
            
    except Exception as e:
        print(f"整体测试失败: {e}")
        import traceback
        traceback.print_exc()

async def test_original_function():
    """测试原始函数的简化版本"""
    print("\n=== 测试原始函数逻辑 ===")
    
    # 导入原始函数
    try:
        from workers.tts_worker import convert_slide_to_speech_async
        
        slide_idx = 0
        notes_text = "这部分我们为教育工作者呈现一幅人工智能在教育中应用的技术全景图。"
        base_dir = Path("test_output")
        
        def status_callback(msg):
            print(f"[状态]: {msg}")
        
        print(f"调用原始函数...")
        success = await convert_slide_to_speech_async(
            slide_idx, notes_text, base_dir, status_callback
        )
        
        print(f"原始函数返回: {success}")
        
        # 检查生成的文件
        audio_file = base_dir / "audio" / "001.mp3"
        srt_file = base_dir / "subtitles" / "001.srt"
        
        if audio_file.exists():
            size = audio_file.stat().st_size
            print(f"✓ 音频文件已生成: {audio_file} (大小: {size} 字节)")
        else:
            print("✗ 音频文件未生成")
            
        if srt_file.exists():
            size = srt_file.stat().st_size
            print(f"✓ 字幕文件已生成: {srt_file} (大小: {size} 字节)")
        else:
            print("✗ 字幕文件未生成")
            
    except Exception as e:
        print(f"原始函数测试失败: {e}")
        import traceback
        traceback.print_exc()

async def main():
    """主测试函数"""
    print("Edge-TTS 诊断测试")
    print("=" * 50)
    
    # 显示当前工作目录
    print(f"当前工作目录: {os.getcwd()}")
    
    # 测试简单功能
    await test_edge_tts_simple()
    
    # 测试原始函数
    await test_original_function()
    
    print("\n" + "=" * 50)
    print("测试完成")

if __name__ == "__main__":
    asyncio.run(main())
# === File End: test_edge_tts.py ===

# === File Start: test_minimax.py ===
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试 MiniMax API 的简单脚本
"""
import requests
import json
import sys

def test_minimax_api():
    api_key = "your_api_key_here"
    url = "https://api.minimaxi.com/v1/t2a_v2"
    
    # 测试文本
    test_text = "今天是不是很开心呀，当然了！"
    
    payload = {
        "model": "speech-2.5-hd-preview",
        "text": test_text,
        "stream": False,
        "voice_setting": {
            "voice_id": "male-qn-qingse",
            "speed": 1,
            "vol": 1,
            "pitch": 0,
            "emotion": "happy"
        },
        "pronunciation_dict": {
            "tone": []
        },
        "audio_setting": {
            "sample_rate": 32000,
            "bitrate": 128000,
            "format": "mp3",
            "channel": 1
        },
        "subtitle_enable": False
    }
    
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json'
    }
    
    try:
        print(f"发送请求到: {url}")
        print(f"测试文本: {test_text}")
        
        # 方法1: 使用 json 参数
        print("\n=== 方法1: 使用 json 参数 ===")
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        print(f"状态码: {response.status_code}")
        if response.status_code == 200:
            result = response.json()
            print("请求成功!")
            print(f"响应: {json.dumps(result, indent=2, ensure_ascii=False)}")
        else:
            print(f"请求失败: {response.text}")
            
    except Exception as e:
        print(f"错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_minimax_api()
# === File End: test_minimax.py ===

# === File Start: test_tts_ui.py ===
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
# === File End: test_tts_ui.py ===

# === File Start: tts_config_manager.py ===
# tts_config_manager.py
"""
TTS配置管理器
负责保存和加载用户的TTS配置到文件
"""

import json
import os
from pathlib import Path

class TTSConfigManager:
    def __init__(self, config_file="tts_user_config.json"):
        """
        初始化配置管理器
        
        Args:
            config_file: 配置文件名
        """
        self.config_file = Path(config_file)
        self.default_config = {
            "model": "speech-2.5-hd-preview",
            "voice_id": "male-qn-qingse",
            "speed": 1.0,
            "volume": 1.0,
            "pitch": 0,
            "emotion": "auto",
            "sample_rate": 32000,
            "bitrate": 128000,
            "format": "mp3",
            "channel": 1
        }
    
    def save_config(self, config_dict):
        """
        保存配置到文件
        
        Args:
            config_dict: 要保存的配置字典
        """
        try:
            # 只保存有效的配置项
            valid_config = {}
            for key, value in config_dict.items():
                if key in self.default_config:
                    valid_config[key] = value
            
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(valid_config, f, indent=2, ensure_ascii=False)
            
            print(f"TTS配置已保存到: {self.config_file}")
            return True
            
        except Exception as e:
            print(f"保存TTS配置失败: {e}")
            return False
    
    def load_config(self):
        """
        从文件加载配置
        
        Returns:
            dict: 加载的配置字典，如果文件不存在则返回默认配置
        """
        if not self.config_file.exists():
            print("TTS配置文件不存在，使用默认配置")
            return self.default_config.copy()
        
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                saved_config = json.load(f)
            
            # 合并默认配置和保存的配置
            config = self.default_config.copy()
            config.update(saved_config)
            
            print(f"TTS配置已从文件加载: {self.config_file}")
            return config
            
        except Exception as e:
            print(f"加载TTS配置失败: {e}，使用默认配置")
            return self.default_config.copy()
    
    def reset_to_default(self):
        """
        重置为默认配置
        
        Returns:
            dict: 默认配置
        """
        try:
            if self.config_file.exists():
                self.config_file.unlink()  # 删除配置文件
                print("TTS配置文件已删除，重置为默认配置")
        except Exception as e:
            print(f"删除配置文件失败: {e}")
        
        return self.default_config.copy()
    
    def get_config_info(self):
        """
        获取配置文件信息
        
        Returns:
            dict: 配置文件信息
        """
        info = {
            "config_file": str(self.config_file.absolute()),
            "exists": self.config_file.exists(),
            "size": self.config_file.stat().st_size if self.config_file.exists() else 0
        }
        
        if self.config_file.exists():
            try:
                info["modified_time"] = self.config_file.stat().st_mtime
            except:
                info["modified_time"] = None
        
        return info

# 全局配置管理器实例
tts_config_manager = TTSConfigManager()

def save_tts_config(config_dict):
    """保存TTS配置的便捷函数"""
    return tts_config_manager.save_config(config_dict)

def load_tts_config():
    """加载TTS配置的便捷函数"""
    return tts_config_manager.load_config()

def reset_tts_config():
    """重置TTS配置的便捷函数"""
    return tts_config_manager.reset_to_default()

# 测试代码
if __name__ == "__main__":
    print("=== TTS配置管理器测试 ===")
    
    # 测试加载配置
    config = load_tts_config()
    print(f"当前配置: {config}")
    
    # 测试保存配置
    test_config = config.copy()
    test_config["speed"] = 1.5
    test_config["volume"] = 2.0
    test_config["emotion"] = "happy"
    
    print(f"保存测试配置: {test_config}")
    save_tts_config(test_config)
    
    # 测试重新加载
    reloaded_config = load_tts_config()
    print(f"重新加载的配置: {reloaded_config}")
    
    # 测试配置信息
    info = tts_config_manager.get_config_info()
    print(f"配置文件信息: {info}")
# === File End: tts_config_manager.py ===

# === File Start: tts_settings_ui.py ===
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
# === File End: tts_settings_ui.py ===

# === File Start: tts_ui_config.py ===
# tts_ui_config_new.py
"""
TTS界面配置文件 - 使用独立音色配置
定义MiniMax TTS API参数的界面控件配置
"""

from voice_metadata_config import (
    VOICE_METADATA, LANGUAGE_CATEGORIES, GENDER_CATEGORIES, 
    AGE_CATEGORIES, STYLE_CATEGORIES, ACCENT_CATEGORIES,
    get_voices_by_language, get_available_languages, get_available_filters
)

def _build_voice_selector_config():
    """构建音色选择器配置"""
    # 获取所有可用的筛选选项
    filters_data = get_available_filters()
    
    # 构建筛选器配置
    filters = {
        "language": {
            "label": "语言",
            "options": filters_data["languages"]  # 这已经是列表了
        },
        "gender": {
            "label": "性别",
            "options": filters_data["genders"]  # 提取键
        },
        "age": {
            "label": "年龄",
            "options": filters_data["ages"]  # 提取键
        },
        "style": {
            "label": "风格",
            "options": filters_data["styles"]  # 提取键
        },
        "accent": {
            "label": "口音",
            "options": filters_data["accents"]  # 提取键
        }
    }
    
    # 构建音色列表（将标签映射为筛选项名称，确保筛选生效）
    def _map_tag_to_name(categories, tag):
        for key, info in categories.items():
            if tag in info.get("tags", []):
                return info.get("name", tag)
        return tag

    voices = []
    for voice in VOICE_METADATA:
        voices.append({
            "value": voice["audio_id"],
            "label": voice["voice_name"],
            "language": voice["language_name"],  # 已与筛选名称一致
            "accent": _map_tag_to_name(ACCENT_CATEGORIES, voice.get("accent_tag", "")),
            "gender": _map_tag_to_name(GENDER_CATEGORIES, voice.get("gender_tag", "")),
            "age": _map_tag_to_name(AGE_CATEGORIES, voice.get("age_tag", "")),
            "style": _map_tag_to_name(STYLE_CATEGORIES, voice.get("style_tag", "")),
            "description": voice.get("description", ""),
            "preview_url": voice.get("preview_url", "")
        })
    
    return {
        "type": "voice_selector",
        "label": "音色选择",
        "default": "Chinese (Mandarin)_Reliable_Executive",  # 默认使用沉稳高管
        "filters": filters,
        "voices": voices,
        "description": "选择合适的音色，可按语言、性别等筛选"
    }

# MiniMax TTS 界面配置
TTS_UI_CONFIG = {
    # 模型选择 - 下拉选择
    "model": {
        "type": "dropdown",
        "label": "模型选择",
        "default": "speech-2.5-hd-preview",
        "options": [
            {"value": "speech-2.5-hd-preview", "label": "Speech 2.5 HD Preview (推荐)"},
            {"value": "speech-2.5-turbo-preview", "label": "speech-2.5-turbo-preview"},
            {"value": "speech-02-hd", "label": "speech-02-hd"},
            {"value": "speech-02-turbo", "label": "speech-02-turbo"},
            {"value": "speech-01-hd", "label": "speech-01-hd"},
            {"value": "speech-01-turbo", "label": "speech-02-turbo"}
        ],
        "description": "选择TTS模型版本，HD Preview版本质量最高"
    },
    
    # 音色选择 - 使用独立配置文件的数据
    "voice_id": _build_voice_selector_config(),
    
    # 语速 - 滑动条
    "speed": {
        "type": "slider",
        "label": "语速",
        "default": 1.0,
        "min": 0.5,
        "max": 2.0,
        "step": 0.01,
        "unit": "倍",
        "description": "调整语音播放速度，1.0为正常速度"
    },
    
    # 音量 - 滑动条
    "volume": {
        "type": "slider",
        "label": "音量",
        "default": 1.0,
        "min": 0.1,
        "max": 10.0,
        "step": 0.01,
        "unit": "",
        "description": "调整音频音量大小，1.0为标准音量"
    },
    
    # 声调 - 滑动条
    "pitch": {
        "type": "slider",
        "label": "声调",
        "default": 0,
        "min": -12,
        "max": 12,
        "step": 1,
        "unit": "半音",
        "description": "调整音调高低，0为原始音调"
    },
    
    # 情绪 - 下拉选择
    "emotion": {
        "type": "dropdown",
        "label": "情绪",
        "default": "auto",
        "options": [
            {"value": "auto", "label": "自动 🤖"},
            {"value": "happy", "label": "开心 😊"},
            {"value": "sad", "label": "悲伤 😢"},
            {"value": "angry", "label": "愤怒 😠"},
            {"value": "fearful", "label": "恐惧 😨"},
            {"value": "disgusted", "label": "厌恶 🤢"},
            {"value": "surprised", "label": "惊讶 😲"},
            {"value": "neutral", "label": "中性 😐"}
        ],
        "description": "选择语音的情感色彩，自动模式会根据文本内容智能选择"
    },
    
    # 声道 - 开关切换
    "channel": {
        "type": "toggle",
        "label": "声道",
        "default": 1,
        "options": [
            {"value": 1, "label": "单声道"},
            {"value": 2, "label": "双声道"}
        ],
        "description": "选择音频声道模式"
    },
    
    # 采样率 - 下拉选择
    "sample_rate": {
        "type": "dropdown",
        "label": "采样率",
        "default": 32000,
        "options": [
            {"value": 8000, "label": "8kHz (电话级)"},
            {"value": 16000, "label": "16kHz (标准质量)"},
            {"value": 22050, "label": "22.05kHz (兼容常见采样)"},
            {"value": 24000, "label": "24kHz (高质量)"},
            {"value": 32000, "label": "32kHz (超高质量)"},
            {"value": 44100, "label": "44.1kHz (CD标准)"}
        ],
        "unit": "Hz",
        "description": "音频采样率，越高质量越好但文件越大"
    },
    
    # 比特率 - 下拉选择
    "bitrate": {
        "type": "dropdown",
        "label": "比特率",
        "default": 128000,
        "options": [
            {"value": 32000, "label": "32kbps (超省空间)"},
            {"value": 64000, "label": "64kbps (节省空间)"},
            {"value": 128000, "label": "128kbps (标准质量)"},
            {"value": 256000, "label": "256kbps (高质量)"}
        ],
        "unit": "bps",
        "description": "音频比特率，影响音质和文件大小"
    },
    
    # 音频格式 - 下拉选择
    "format": {
        "type": "dropdown",
        "label": "音频格式",
        "default": "mp3",
        "options": [
            {"value": "mp3", "label": "MP3 (通用格式)"},
            {"value": "wav", "label": "WAV (无损格式)"},
            {"value": "flac", "label": "FLAC (无损压缩)"}
        ],
        "description": "选择输出音频格式"
    }
}

# 界面布局配置
TTS_UI_LAYOUT = {
    "sections": [
        {
            "title": "基础设置",
            "fields": ["model", "voice_id"]
        },
        {
            "title": "语音调节",
            "fields": ["speed", "volume", "pitch", "emotion"]
        },
        {
            "title": "音频质量",
            "fields": ["sample_rate", "bitrate", "format", "channel"]
        }
    ]
}

# 预设配置 - 使用真实音色ID
TTS_PRESETS = {
    "高质量": {
        "model": "speech-2.5-hd-preview",
        "voice_id": "Chinese (Mandarin)_Reliable_Executive",
        "sample_rate": 32000,
        "bitrate": 256000,
        "format": "mp3",
        "channel": 2
    },
    "标准质量": {
        "model": "speech-2.5-hd-preview",
        "voice_id": "Chinese (Mandarin)_Reliable_Executive",
        "sample_rate": 24000,
        "bitrate": 128000,
        "format": "mp3",
        "channel": 1
    },
    "节省空间": {
        "model": "speech-2.0",
        "voice_id": "Chinese (Mandarin)_Reliable_Executive",
        "sample_rate": 16000,
        "bitrate": 64000,
        "format": "mp3",
        "channel": 1
    },
    "播客模式": {
        "voice_id": "Chinese (Mandarin)_Reliable_Executive",
        "speed": 1.1,
        "volume": 1.2,
        "emotion": "neutral",
        "sample_rate": 24000,
        "bitrate": 128000
    },
    "有声书模式": {
        "voice_id": "Chinese (Mandarin)_Gentle_Female",
        "speed": 0.9,
        "volume": 1.0,
        "emotion": "neutral",
        "sample_rate": 24000,
        "bitrate": 128000
    },
    "新闻播报": {
        "voice_id": "Chinese (Mandarin)_News_Anchor",
        "speed": 1.0,
        "volume": 1.1,
        "emotion": "neutral",
        "sample_rate": 24000,
        "bitrate": 128000
    }
}

def get_ui_config():
    """获取TTS界面配置"""
    return TTS_UI_CONFIG

def get_layout_config():
    """获取界面布局配置"""
    return TTS_UI_LAYOUT

def get_presets():
    """获取预设配置"""
    return TTS_PRESETS

def get_voice_by_id(voice_id):
    """根据音色ID获取音色信息"""
    for voice in VOICE_METADATA:
        if voice["audio_id"] == voice_id:
            return voice
    return None

def get_voices_by_filter(**filters):
    """根据筛选条件获取音色列表"""
    filtered_voices = []
    for voice in VOICE_METADATA:
        if voice["status"] != 1:  # 跳过未启用的音色
            continue
            
        match = True
        for key, value in filters.items():
            if key == "language" and voice["language_name"] != value:
                match = False
                break
            elif key == "gender" and voice["gender_tag"] != value:
                match = False
                break
            elif key == "age" and voice["age_tag"] != value:
                match = False
                break
            elif key == "style" and voice["style_tag"] != value:
                match = False
                break
            elif key == "accent" and voice["accent_tag"] != value:
                match = False
                break
        
        if match:
            filtered_voices.append(voice)
    
    return filtered_voices

def validate_config(config_dict):
    """验证配置参数是否有效"""
    errors = []
    
    for key, value in config_dict.items():
        if key in TTS_UI_CONFIG:
            ui_config = TTS_UI_CONFIG[key]
            
            # 检查滑动条范围
            if ui_config["type"] == "slider":
                if value < ui_config["min"] or value > ui_config["max"]:
                    errors.append(f"{ui_config['label']} 值 {value} 超出范围 [{ui_config['min']}, {ui_config['max']}]")
            
            # 检查下拉选择值
            elif ui_config["type"] == "dropdown":
                valid_values = [opt["value"] for opt in ui_config["options"]]
                if value not in valid_values:
                    errors.append(f"{ui_config['label']} 值 '{value}' 不在有效选项中: {valid_values}")
            
            # 检查音色选择
            elif ui_config["type"] == "voice_selector":
                if not get_voice_by_id(value):
                    errors.append(f"音色ID '{value}' 不存在")
    
    return errors

# 示例使用
if __name__ == "__main__":
    import json
    
    print("=== 可用音色数量 ===")
    print(f"总计: {len([v for v in VOICE_METADATA if v['status'] == 1])} 个音色")
    
    print("\n=== 按语言分组 ===")
    languages = get_available_languages()
    for lang in languages:
        voices = get_voices_by_language(lang)
        print(f"{lang}: {len(voices)} 个音色")
    
    print("\n=== 预设配置 ===")
    print(json.dumps(TTS_PRESETS, indent=2, ensure_ascii=False))
# === File End: tts_ui_config.py ===

# === File Start: utils.py ===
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
# === File End: utils.py ===

# === File Start: voice_metadata_config.py ===
# voice_metadata_config.py
"""
音色元数据配置文件
基于 biz_voice_metadata 数据库表的真实数据
"""

# 音色数据配置
VOICE_METADATA = [
    # 中文-普通话音色
    {
        "audio_id": "Chinese (Mandarin)_Reliable_Executive",
        "voice_name": "沉稳高管",
        "voice_en_name": "Reliable Executive",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "中年",
        "age_en_tag": "Middle Age",
        "style_tag": "稳重",
        "style_en_tag": "Steady",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位沉稳可靠的中年男性高管声音，标准普通话，传递出值得信赖的感觉。",
        "description_en": "A steady and reliable middle-aged male executive voice in Standard Mandarin, conveying trustworthiness.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939828702964727-/hailuo-audio-25eb48c50a3b58c5b35a768da95d19c8.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_Lyrical_Voice",
        "voice_name": "抒情男声",
        "voice_en_name": "Lyrical Voice",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "磁性",
        "style_en_tag": "Mellow",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "Mellow",
        "description_en": "A mellow and lyrical adult male voice in Standard Mandarin, smooth and expressive.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939836918602572-/hailuo-audio-aab5a44d96e8d5e364111b893e51fc3e.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_News_Anchor",
        "voice_name": "新闻女声",
        "voice_en_name": "News Anchor",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "中年",
        "age_en_tag": "Middle Age",
        "style_tag": "播音腔",
        "style_en_tag": "Broadcaster-like",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位专业、播音腔的中年女性新闻主播，标准普通话。",
        "description_en": "A professional, broadcaster-like middle-aged female news anchor in Standard Mandarin.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939837404521410-/hailuo-audio-8c441f895ef46207b31ee1818b3c0bdf.mp3",
    },
    {
        "audio_id": "hunyin_6",
        "voice_name": "舒朗男声",
        "voice_en_name": "Refreshing Young Man",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "开朗",
        "style_en_tag": "Cheerful",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位开朗洁新的青年男性声音，标准普通话，听起来阳光积极。",
        "description_en": "A cheerful and refreshing adult male voice in Standard Mandarin, bright and positive.",
        "preview_url": "https://filecdn.minimax.chat/public/2984b933-6437-4cc0-82a2-e992893e1539.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_Mature_Woman",
        "voice_name": "傲娇御姐",
        "voice_en_name": "Mature Woman",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "妩媚",
        "style_en_tag": "Charming",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位妩媚成熟的青年御姐声音，标准普通话。",
        "description_en": "A charming and mature adult female voice in Standard Mandarin.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939835298225708-/hailuo-audio-d8196e5799c65552662fc56f38af13db.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_Gentleman",
        "voice_name": "温润男声",
        "voice_en_name": "Gentleman",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "磁性",
        "style_en_tag": "Magnetic",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位温润磁性的青年男性声音，标准普通话。",
        "description_en": "A magnetic and charismatic adult male gentleman in Standard Mandarin.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939807409530648-/hailuo-audio-7f6792db55d582f5426f2df7ce642bd2.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_Warm_Bestie",
        "voice_name": "温暖闺蜜",
        "voice_en_name": "Warm Bestie",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "清脆",
        "style_en_tag": "Crisp",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位温暖清脆的青年女性闺蜜声音，标准普通话，友好而清晰。",
        "description_en": "A warm and crisp adult female \"bestie\" voice in Standard Mandarin, friendly and clear.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939827676982824-/hailuo-audio-8e92f8bc7cdeecdfdc24163fdbf10585.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_Sweet_Lady",
        "voice_name": "甜美女声",
        "voice_en_name": "Sweet Lady",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "温柔",
        "style_en_tag": "Tender",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位温柔甜美的青年女性声音，标准普通话。",
        "description_en": "A tender and sweet adult female voice in Standard Mandarin.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939827504481402-/hailuo-audio-3304bbc66940c3d35c28475cff84ab9d.mp3",
    },

    # 中文-粤语音色
    {
        "audio_id": "Cantonese_ProfessionalHost（F)",
        "voice_name": "专业女主持",
        "voice_en_name": "Professional Female Host",
        "language_name": "中文-粤语",
        "language_en_name": "Cantonese",
        "language_code": "30000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "中性",
        "style_en_tag": "Neutral",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位中性、专业的青年女性粤语主持人声音。",
        "description_en": "A neutral and professional adult female host in Cantonese.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939828113325894-/hailuo-audio-ec20b69092d05139038c6e8c549717d7.mp3",
    },
    {
        "audio_id": "Cantonese_GentleLady",
        "voice_name": "温柔女声",
        "voice_en_name": "Gentle Lady",
        "language_name": "中文-粤语",
        "language_en_name": "Cantonese",
        "language_code": "30000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "平静",
        "style_en_tag": "Calm",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位平静温柔的青年女性粤语声音。",
        "description_en": "A calm and gentle adult female voice in Cantonese.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939828295448521-/hailuo-audio-21a788ea9ce972a38ee9bbc00557becd.mp3",
    },

    # 英语音色
    {
        "audio_id": "English_radiant_girl",
        "voice_name": "阳光女孩",
        "voice_en_name": "Radiant Girl",
        "language_name": "英语",
        "language_en_name": "English",
        "language_code": "50000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Young Adult",
        "style_tag": "生动",
        "style_en_tag": "Lively",
        "accent_tag": "英语-美音",
        "accent_en_tag": "EN-US (General)",
        "description": "一位阳光活泼的青年女性声音，带通用美式口音，充满能量与活力。",
        "description_en": "A radiant and lively young adult female voice with a general American accent, full of energy and brightness.",
        "preview_url": "https://filecdn.minimax.chat/public/823ffeb8-ca44-4edd-943f-2d40360ecfab.mp3",
    },
    {
        "audio_id": "English_magnetic_voiced_man",
        "voice_name": "磁性男声",
        "voice_en_name": "Magnetic-voiced Male",
        "language_name": "英语",
        "language_en_name": "English",
        "language_code": "50000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "中年",
        "age_en_tag": "Adult",
        "style_tag": "广告",
        "style_en_tag": "Ads",
        "accent_tag": "英语-美音",
        "accent_en_tag": "EN-US (General)",
        "description": "一位富有磁性、具说服力的中年男性声音，带通用美式口音，非常适合广告和宣传。",
        "description_en": "A magnetic and persuasive adult male voice with a general American accent, ideal for advertisements and promotions.",
        "preview_url": "https://filecdn.minimax.chat/public/814fbf45-bf5a-41c4-a1d7-b6161d5c7b3d.mp3",
    },
    {
        "audio_id": "English_compelling_lady1",
        "voice_name": "权威女士",
        "voice_en_name": "Compelling Lady",
        "language_name": "英语",
        "language_en_name": "English",
        "language_code": "50000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "中年",
        "age_en_tag": "Adult",
        "style_tag": "标准",
        "style_en_tag": "Broadcast",
        "accent_tag": "英语-英音",
        "accent_en_tag": "EN-British",
        "description": "一位令人信服的成熟女性声音，带有标准的英式口音。",
        "description_en": "A compelling adult female voice with a British accent, suitable for broadcast and formal announcements. Clear and authoritative.",
        "preview_url": "https://filecdn.minimax.chat/public/1417585a-50f1-40ba-9023-1548e06f0c4a.mp3",
    },

    # 日语音色
    {
        "audio_id": "Japanese_IntellectualSenior",
        "voice_name": "知性前辈",
        "voice_en_name": "Intellectual Senior",
        "language_name": "日语",
        "language_en_name": "Japanese",
        "language_code": "100000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "青年",
        "age_en_tag": "Young Adult",
        "style_tag": "成熟",
        "style_en_tag": "Mature",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位成熟知性的青年男性声音，日语标准发音。",
        "description_en": "A mature and intellectual young adult male voice in Japanese, sounding older than his age.",
        "preview_url": "",
    },
    {
        "audio_id": "Japanese_DecisivePrincess",
        "voice_name": "果断公主",
        "voice_en_name": "Decisive Princess",
        "language_name": "日语",
        "language_en_name": "Japanese",
        "language_code": "100000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "坚定",
        "style_en_tag": "Firm",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位坚定果断的青年公主声音，日语标准发音。",
        "description_en": "A firm and decisive adult princess's voice in Japanese.",
        "preview_url": "",
        "status": 1
    },

    # 韩语音色
    {
        "audio_id": "Korean_PowerfulGirl",
        "voice_name": "力量女孩",
        "voice_en_name": "Powerful Girl",
        "language_name": "韩语",
        "language_en_name": "Korean",
        "language_code": "110000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "质朴",
        "style_en_tag": "Rural",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位充满力量的青年女性声音，韩语标准发音。",
        "description_en": "A powerful adult female voice with a rural Korean accent.",
        "preview_url": "",
        "status": 1
    }
]

# 语言分类配置
LANGUAGE_CATEGORIES = {
    "10000": {
        "name": "中文-普通话",
        "en_name": "Chinese (Mandarin)",
        "order": 1
    },
    "30000": {
        "name": "中文-粤语",
        "en_name": "Cantonese",
        "order": 2
    },
    "50000": {
        "name": "英语",
        "en_name": "English",
        "order": 3
    },
    "100000": {
        "name": "日语",
        "en_name": "Japanese",
        "order": 4
    },
    "110000": {
        "name": "韩语",
        "en_name": "Korean",
        "order": 5
    }
}

# 性别分类
GENDER_CATEGORIES = {
    "male": {
        "name": "男性",
        "en_name": "Male",
        "tags": ["男"]
    },
    "female": {
        "name": "女性", 
        "en_name": "Female",
        "tags": ["女"]
    }
}

# 年龄分类
AGE_CATEGORIES = {
    "youth": {
        "name": "少年",
        "en_name": "Youth",
        "tags": ["少年"]
    },
    "young_adult": {
        "name": "青年",
        "en_name": "Young Adult", 
        "tags": ["青年"]
    },
    "adult": {
        "name": "成年",
        "en_name": "Adult",
        "tags": ["成年"]
    },
    "middle_age": {
        "name": "中年",
        "en_name": "Middle Age",
        "tags": ["中年"]
    },
    "senior": {
        "name": "老年",
        "en_name": "Senior",
        "tags": ["老年"]
    }
}

# 风格分类
STYLE_CATEGORIES = {
    "standard": {
        "name": "标准",
        "en_name": "Standard",
        "tags": ["标准", "中性", "播音腔"]
    },
    "gentle": {
        "name": "温柔",
        "en_name": "Gentle",
        "tags": ["温柔", "温暖", "柔和", "甜美"]
    },
    "energetic": {
        "name": "活力",
        "en_name": "Energetic", 
        "tags": ["开朗", "活泼", "生动", "阳光"]
    },
    "mature": {
        "name": "成熟",
        "en_name": "Mature",
        "tags": ["稳重", "成熟", "磁性", "沉稳"]
    },
    "charming": {
        "name": "魅力",
        "en_name": "Charming",
        "tags": ["妩媚", "迷人", "魅力"]
    }
}

# 口音分类
ACCENT_CATEGORIES = {
    "standard": {
        "name": "标准",
        "en_name": "Standard",
        "tags": ["默认", "标准"]
    },
    "us": {
        "name": "美式",
        "en_name": "US",
        "tags": ["英语-美音", "EN-US (General)"]
    },
    "british": {
        "name": "英式", 
        "en_name": "British",
        "tags": ["英语-英音", "EN-British"]
    },
    "australian": {
        "name": "澳式",
        "en_name": "Australian",
        "tags": ["英语-澳洲口音", "EN-Australian"]
    },
    "southern_china": {
        "name": "南方",
        "en_name": "Southern China",
        "tags": ["中国-南方", "CN-Southern"]
    },
    "northern_china": {
        "name": "北方",
        "en_name": "Northern China", 
        "tags": ["中国-北方", "CN-Northern"]
    }
}

def get_voices_by_language(language_code=None):
    """根据语言代码获取音色列表"""
    if language_code is None:
        return VOICE_METADATA
    
    return [voice for voice in VOICE_METADATA 
            if voice["language_code"] == language_code and voice["status"] == 1]

def get_voices_by_filter(language=None, gender=None, age=None, style=None, accent=None):
    """根据多个条件筛选音色"""
    filtered_voices = [voice for voice in VOICE_METADATA]
    
    if language:
        filtered_voices = [v for v in filtered_voices if v["language_code"] == language]
    
    if gender:
        filtered_voices = [v for v in filtered_voices if v["gender_tag"] == gender]
    
    if age:
        filtered_voices = [v for v in filtered_voices if v["age_tag"] == age]
    
    if style:
        filtered_voices = [v for v in filtered_voices if v["style_tag"] == style]
    
    if accent:
        filtered_voices = [v for v in filtered_voices if v["accent_tag"] == accent]
    
    return filtered_voices

def get_voice_by_id(audio_id):
    """根据音频ID获取音色信息"""
    for voice in VOICE_METADATA:
        if voice["audio_id"] == audio_id and voice["status"] == 1:
            return voice
    return None

def get_available_languages():
    """获取可用的语言列表"""
    return sorted(LANGUAGE_CATEGORIES.items(), key=lambda x: x[1]["order"])

def get_available_filters():
    """获取所有可用的筛选选项"""
    return {
        "languages": [info["name"] for code, info in get_available_languages()],
        "genders": [info["name"] for code, info in GENDER_CATEGORIES.items()],
        "ages": [info["name"] for code, info in AGE_CATEGORIES.items()],
        "styles": [info["name"] for code, info in STYLE_CATEGORIES.items()],
        "accents": [info["name"] for code, info in ACCENT_CATEGORIES.items()]
    }
# === File End: voice_metadata_config.py ===

