"""C盘清理工具 - Tkinter 图形界面"""

import os
import sys
import ctypes
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from scanner import scan_all, get_disk_info, format_size, is_admin
from cleaner import clean_selected, get_cleanup_report

# ── 颜色主题 ──────────────────────────────────────────

COLORS = {
    "bg": "#f5f5f5",
    "card": "#ffffff",
    "text": "#333333",
    "subtext": "#888888",
    "safe": "#4caf50",
    "safe_bg": "#e8f5e9",
    "caution": "#ff9800",
    "caution_bg": "#fff3e0",
    "danger": "#f44336",
    "danger_bg": "#ffebee",
    "accent": "#1976d2",
    "accent_hover": "#1565c0",
    "border": "#e0e0e0",
    "progress": "#4caf50",
    "progress_bg": "#e0e0e0",
}

FONT_TITLE = ("Microsoft YaHei UI", 14, "bold")
FONT_HEADING = ("Microsoft YaHei UI", 11, "bold")
FONT_BODY = ("Microsoft YaHei UI", 10)
FONT_SMALL = ("Microsoft YaHei UI", 9)
FONT_MONO = ("Consolas", 10)

CHECKED = "☑"
UNCHECKED = "☐"

# ── 主窗口 ────────────────────────────────────────────

class CleanupApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("C盘清理工具")
        self.root.geometry("900x620")
        self.root.minsize(700, 500)
        self.root.configure(bg=COLORS["bg"])

        # 数据
        self.results: list = []
        self.scanning = False
        self.cleaning = False

        # 设置 DPI 感知（Windows 10+ 使用 PerMonitorV2）
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
        except Exception:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass

        self._build_ui()
        self._update_disk_info()

    # ── UI 构建 ───────────────────────────────────────

    def _build_ui(self):
        # 顶部：磁盘信息
        self._build_header()

        # 进度条
        self._build_progress()

        # 中部：项目列表
        self._build_list()

        # 底部：操作按钮
        self._build_footer()

    def _build_header(self):
        """顶部磁盘信息栏"""
        header = tk.Frame(self.root, bg=COLORS["card"], height=56)
        header.pack(fill=tk.X, padx=12, pady=(12, 0))
        header.pack_propagate(False)

        self.disk_label = tk.Label(
            header, text="C盘: 扫描中...", font=FONT_HEADING,
            bg=COLORS["card"], fg=COLORS["text"]
        )
        self.disk_label.pack(side=tk.LEFT, padx=16, pady=12)

        # 管理员状态
        if not is_admin():
            admin_label = tk.Label(
                header, text="⚠ 非管理员模式，部分功能受限", font=FONT_SMALL,
                bg=COLORS["card"], fg=COLORS["danger"]
            )
            admin_label.pack(side=tk.RIGHT, padx=16, pady=12)

    def _build_progress(self):
        """进度条和状态"""
        progress_frame = tk.Frame(self.root, bg=COLORS["bg"])
        progress_frame.pack(fill=tk.X, padx=12, pady=(6, 0))

        self.progress_bar = ttk.Progressbar(
            progress_frame, mode="determinate", length=300
        )
        self.progress_bar.pack(fill=tk.X, side=tk.LEFT, expand=True)

        self.status_label = tk.Label(
            progress_frame, text="就绪", font=FONT_SMALL,
            bg=COLORS["bg"], fg=COLORS["subtext"], width=20, anchor=tk.E
        )
        self.status_label.pack(side=tk.RIGHT, padx=(8, 0))

    def _build_list(self):
        """项目列表（Treeview）"""
        list_frame = tk.Frame(self.root, bg=COLORS["card"])
        list_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=6)

        # 工具栏
        toolbar = tk.Frame(list_frame, bg=COLORS["card"])
        toolbar.pack(fill=tk.X, padx=8, pady=(8, 4))

        self.select_all_var = tk.BooleanVar(value=False)
        self.select_all_btn = tk.Button(
            toolbar, text="全选安全项", font=FONT_SMALL,
            bg=COLORS["accent"], fg="white", relief=tk.FLAT,
            padx=12, pady=4, cursor="hand2",
            command=self._select_safe
        )
        self.select_all_btn.pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            toolbar, text="全选", font=FONT_SMALL,
            bg=COLORS["border"], fg=COLORS["text"], relief=tk.FLAT,
            padx=10, pady=4, cursor="hand2",
            command=lambda: self._select_all(True)
        ).pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            toolbar, text="取消全选", font=FONT_SMALL,
            bg=COLORS["border"], fg=COLORS["text"], relief=tk.FLAT,
            padx=10, pady=4, cursor="hand2",
            command=lambda: self._select_all(False)
        ).pack(side=tk.LEFT)

        self.selected_label = tk.Label(
            toolbar, text="", font=FONT_SMALL,
            bg=COLORS["card"], fg=COLORS["subtext"]
        )
        self.selected_label.pack(side=tk.RIGHT, padx=8)

        # Treeview
        tree_frame = tk.Frame(list_frame, bg=COLORS["card"])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        columns = ("check", "name", "size", "desc")
        self.tree = ttk.Treeview(
            tree_frame, columns=columns, show="headings",
            selectmode="browse", height=15
        )
        self.tree.heading("check", text="")
        self.tree.heading("name", text="名称")
        self.tree.heading("size", text="大小")
        self.tree.heading("desc", text="说明")

        self.tree.column("check", width=30, anchor=tk.CENTER, stretch=False)
        self.tree.column("name", width=200, minwidth=120)
        self.tree.column("size", width=90, anchor=tk.E, stretch=False)
        self.tree.column("desc", width=350, minwidth=150)

        # 滚动条
        scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)

        # 绑定点击事件
        self.tree.bind("<ButtonRelease-1>", self._on_tree_click)
        # 绑定选择变化
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        # 样式
        style = ttk.Style()
        style.configure("Treeview", font=FONT_BODY, rowheight=30)
        style.configure("Treeview.Heading", font=FONT_SMALL)

    def _build_footer(self):
        """底部操作栏"""
        footer = tk.Frame(self.root, bg=COLORS["card"], height=52)
        footer.pack(fill=tk.X, padx=12, pady=(0, 12))
        footer.pack_propagate(False)

        self.scan_btn = tk.Button(
            footer, text="🔍 重新扫描", font=FONT_BODY,
            bg=COLORS["accent"], fg="white", relief=tk.FLAT,
            padx=20, pady=8, cursor="hand2",
            command=self._start_scan
        )
        self.scan_btn.pack(side=tk.LEFT, padx=12, pady=8)

        self.clean_btn = tk.Button(
            footer, text="🧹 清理选中", font=FONT_BODY,
            bg=COLORS["safe"], fg="white", relief=tk.FLAT,
            padx=20, pady=8, cursor="hand2",
            command=self._start_clean
        )
        self.clean_btn.pack(side=tk.RIGHT, padx=12, pady=8)

        self.exit_btn = tk.Button(
            footer, text="退出", font=FONT_BODY,
            bg=COLORS["border"], fg=COLORS["text"], relief=tk.FLAT,
            padx=16, pady=8, cursor="hand2",
            command=self.root.destroy
        )
        self.exit_btn.pack(side=tk.RIGHT, pady=8)

    # ── 磁盘信息 ──────────────────────────────────────

    def _update_disk_info(self):
        """更新磁盘信息"""
        try:
            info = get_disk_info()
            total = format_size(info["total"])
            used = format_size(info["used"])
            free = format_size(info["free"])
            pct = info["used"] / info["total"] * 100 if info["total"] > 0 else 0
            self.disk_label.config(
                text=f"C盘: 已用 {used} / {total}  剩余 {free}  ({pct:.0f}%)"
            )
        except Exception:
            self.disk_label.config(text="C盘: 无法获取磁盘信息")

    # ── 扫描逻辑 ──────────────────────────────────────

    def _start_scan(self):
        """开始扫描"""
        if self.scanning:
            return

        self.scanning = True
        self.scan_btn.config(state=tk.DISABLED, text="⏳ 扫描中...")
        self.clean_btn.config(state=tk.DISABLED)
        self.tree.delete(*self.tree.get_children())
        self.status_label.config(text="正在扫描...")
        self.progress_bar.config(mode="indeterminate")
        self.progress_bar.start()

        thread = threading.Thread(target=self._scan_thread, daemon=True)
        thread.start()

    def _scan_thread(self):
        """扫描线程"""
        def progress(i, total, msg):
            self.root.after(0, lambda: self._on_scan_progress(i, total, msg))

        try:
            results = scan_all(progress)
            self.root.after(0, lambda: self._on_scan_done(results))
        except Exception as e:
            self.root.after(0, lambda: self._on_scan_error(str(e)))

    def _on_scan_progress(self, i, total, msg):
        """扫描进度更新"""
        self.status_label.config(text=msg)

    def _on_scan_done(self, results):
        """扫描完成"""
        self.results = results
        self.scanning = False
        self.progress_bar.stop()
        self.progress_bar.config(mode="determinate", value=100)
        self.scan_btn.config(state=tk.NORMAL, text="🔍 重新扫描")
        self.clean_btn.config(state=tk.NORMAL)

        self._populate_tree()
        self._update_selected_label()
        self._update_disk_info()
        self.status_label.config(text=f"扫描完成，发现 {len(results)} 项")

    def _on_scan_error(self, error):
        """扫描出错"""
        self.scanning = False
        self.progress_bar.stop()
        self.progress_bar.config(mode="determinate", value=0)
        self.scan_btn.config(state=tk.NORMAL, text="🔍 重新扫描")
        self.status_label.config(text=f"扫描失败: {error}")
        messagebox.showerror("扫描错误", f"扫描过程中发生错误:\n{error}")

    # ── 列表填充 ──────────────────────────────────────

    def _populate_tree(self):
        """填充树形列表"""
        self.tree.delete(*self.tree.get_children())
        self._item_map = {}  # tree item iid → ScanResult

        # 按安全等级分组
        safe = [r for r in self.results if r.target.safety == "safe" and r.exists]
        caution = [r for r in self.results if r.target.safety == "caution" and r.exists]
        danger = [r for r in self.results if r.target.safety == "danger" and r.exists]
        not_found = [r for r in self.results if not r.exists]

        def add_group(title, items, color, bg_color):
            if not items:
                return
            total_size = sum(r.size for r in items)
            group_id = self.tree.insert("", tk.END, values=(
                "", f"── {title} ({format_size(total_size)}) ──", "", ""
            ))
            self.tree.tag_configure(f"group_{title}", background=bg_color,
                                    foreground=color, font=FONT_HEADING)
            self.tree.item(group_id, tags=(f"group_{title}",))

            for r in sorted(items, key=lambda x: x.size, reverse=True):
                check = CHECKED if r.checked else UNCHECKED
                desc = r.target.description
                if r.error:
                    desc = f"⚠ {r.error}"
                tag = r.target.safety
                self._configure_tag(tag)

                iid = self.tree.insert("", tk.END, values=(
                    check, r.target.name, format_size(r.size), desc
                ))
                self.tree.item(iid, tags=(tag,))
                self._item_map[iid] = r

        add_group("🟢 安全清理", safe, COLORS["safe"], COLORS["safe_bg"])
        add_group("🟡 注意清理", caution, COLORS["caution"], COLORS["caution_bg"])
        add_group("🔴 谨慎操作", danger, COLORS["danger"], COLORS["danger_bg"])

        # 未找到的项
        if not_found:
            nf_id = self.tree.insert("", tk.END, values=(
                "", f"── 未安装/未发现 ({len(not_found)} 项) ──", "", ""
            ))
            self.tree.tag_configure("notfound", background="#f9f9f9",
                                    foreground="#bbb", font=FONT_SMALL)
            self.tree.item(nf_id, tags=("notfound",))

            for r in sorted(not_found, key=lambda x: x.target.name):
                iid = self.tree.insert("", tk.END, values=(
                    "", r.target.name, "—", r.error or "未安装"
                ))
                self.tree.item(iid, tags=("notfound",))
                self._item_map[iid] = r

    def _configure_tag(self, tag):
        """配置标签样式"""
        if tag == "safe":
            self.tree.tag_configure("safe", background=COLORS["safe_bg"])
        elif tag == "caution":
            self.tree.tag_configure("caution", background=COLORS["caution_bg"])
        elif tag == "danger":
            self.tree.tag_configure("danger", background=COLORS["danger_bg"])

    # ── 交互处理 ──────────────────────────────────────

    def _on_tree_click(self, event):
        """处理点击切换勾选"""
        region = self.tree.identify_region(event.x, event.y)
        if region != "cell":
            return

        column = self.tree.identify_column(event.x)
        if column != "#1":  # 只处理第一列（勾选框）
            return

        iid = self.tree.identify_row(event.y)
        if not iid or iid not in self._item_map:
            return

        item = self._item_map[iid]
        if not item.exists:
            return

        item.checked = not item.checked
        check = CHECKED if item.checked else UNCHECKED
        self.tree.set(iid, "check", check)
        self._update_selected_label()

    def _on_select(self, event):
        """Treeview 选择变化"""
        pass

    def _select_safe(self):
        """只勾选安全项"""
        for iid, item in self._item_map.items():
            if item.exists and item.target.safety == "safe":
                item.checked = True
                self.tree.set(iid, "check", CHECKED)
            elif item.exists and item.target.safety != "safe":
                item.checked = False
                self.tree.set(iid, "check", UNCHECKED)
        self._update_selected_label()

    def _select_all(self, select: bool):
        """全选/取消全选"""
        for iid, item in self._item_map.items():
            if item.exists:
                item.checked = select
                self.tree.set(iid, "check", CHECKED if select else UNCHECKED)
        self._update_selected_label()

    def _update_selected_label(self):
        """更新已选标签"""
        selected = [r for r in self.results if r.exists and r.checked]
        total_size = sum(r.size for r in selected)
        self.selected_label.config(
            text=f"已选: {len(selected)} 项 / {format_size(total_size)}"
        )

    # ── 清理逻辑 ──────────────────────────────────────

    def _start_clean(self):
        """开始清理"""
        selected = [r for r in self.results if r.exists and r.checked]
        if not selected:
            messagebox.showinfo("提示", "请先勾选要清理的项目")
            return

        total_size = format_size(sum(r.size for r in selected))
        item_list = "\n".join([f"  • {r.target.name} ({format_size(r.size)})" for r in selected[:10]])
        if len(selected) > 10:
            item_list += f"\n  ... 等共 {len(selected)} 项"

        if not messagebox.askyesno(
            "确认清理",
            f"即将清理以下 {len(selected)} 项（共 {total_size}）:\n\n{item_list}\n\n确认继续？"
        ):
            return

        self.cleaning = True
        self.clean_btn.config(state=tk.DISABLED, text="⏳ 清理中...")
        self.scan_btn.config(state=tk.DISABLED)
        self.progress_bar.config(mode="indeterminate")
        self.progress_bar.start()
        self.status_label.config(text="正在清理...")

        thread = threading.Thread(
            target=self._clean_thread, args=(selected,), daemon=True
        )
        thread.start()

    def _clean_thread(self, selected):
        """清理线程"""
        def progress(i, total, msg):
            self.root.after(0, lambda: self._on_clean_progress(i, total, msg))

        try:
            cleaned = clean_selected(selected, progress)
            self.root.after(0, lambda: self._on_clean_done(cleaned))
        except Exception as e:
            self.root.after(0, lambda: self._on_clean_error(str(e)))

    def _on_clean_progress(self, i, total, msg):
        """清理进度"""
        self.status_label.config(text=msg)

    def _on_clean_done(self, cleaned):
        """清理完成"""
        self.cleaning = False
        self.progress_bar.stop()
        self.progress_bar.config(mode="determinate", value=100)
        self.clean_btn.config(state=tk.NORMAL, text="🧹 清理选中")
        self.scan_btn.config(state=tk.NORMAL, text="🔍 重新扫描")

        report = get_cleanup_report(cleaned)
        self.status_label.config(text="清理完成")
        self._update_disk_info()

        # 显示报告
        messagebox.showinfo("清理完成", report)

        # 重新扫描
        self._start_scan()

    def _on_clean_error(self, error):
        """清理出错"""
        self.cleaning = False
        self.progress_bar.stop()
        self.progress_bar.config(mode="determinate", value=0)
        self.clean_btn.config(state=tk.NORMAL, text="🧹 清理选中")
        self.scan_btn.config(state=tk.NORMAL, text="🔍 重新扫描")
        self.status_label.config(text=f"清理失败: {error}")
        messagebox.showerror("清理错误", f"清理过程中发生错误:\n{error}")


# ── 入口 ──────────────────────────────────────────────

def main():
    root = tk.Tk()
    app = CleanupApp(root)
    # 启动后自动扫描
    root.after(500, app._start_scan)
    root.mainloop()


if __name__ == "__main__":
    main()