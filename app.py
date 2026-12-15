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
    