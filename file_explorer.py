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
        print("DEBUG: 开始加载文件树根节点...")  # 调试日志
        
        # 清空现有内容
        for item in self.tree.get_children():
            self.tree.delete(item)

        drives = []
        if os.name == 'nt':
            print("DEBUG: 检测 Windows 驱动器...")
            # 优化：尝试使用 win32api 获取驱动器，速度更快且更准确
            try:
                import win32api
                drives_str = win32api.GetLogicalDriveStrings()
                drives = [d for d in drives_str.split('\000') if d]
                print(f"DEBUG: 通过 win32api 找到驱动器: {drives}")
            except ImportError:
                # 回退方案：只检查 C 到 Z，跳过 A/B 防止软驱卡顿
                print("DEBUG: win32api 未找到，使用循环检测 (C-Z)...")
                for d in range(ord('C'), ord('Z') + 1):
                    drive_path = f"{chr(d)}:\\"
                    print(f"DEBUG: 检查 {drive_path} ...", end="", flush=True)
                    if os.path.exists(drive_path):
                        drives.append(drive_path)
                        print(" 存在")
                    else:
                        print(" 不存在")
        
        # 如果没有驱动器 (例如在Linux/macOS上)，或获取失败，则使用备选方案
        if not drives:
            drives.append(str(Path.home()))
            if os.path.exists("/") and "/" not in drives:
                drives.insert(0, "/")
        
        print(f"DEBUG: 准备将以下路径添加到树中: {drives}")

        for drive_path_str in drives:
            try:
                # 插入节点
                node = self.tree.insert("", "end", text=drive_path_str, values=[drive_path_str, "folder"], open=False)
                
                # 【关键修改】对于驱动器根目录，不再调用 _add_dummy_node (避免扫描内容)
                # 直接插入一个 dummy 节点，让每个盘符都显示“+”号，用户点击时再加载
                self.tree.insert(node, "end", text="dummy")
                
            except PermissionError:
                self.tree.insert("", "end", text=f"{drive_path_str} [无权限]", values=[drive_path_str, "error_folder"], open=False)
            except Exception as e:
                print(f"Error adding root path {drive_path_str}: {e}")
        
        print("DEBUG: 文件树根节点加载完成。")
    
    
    
    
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