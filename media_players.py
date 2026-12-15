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