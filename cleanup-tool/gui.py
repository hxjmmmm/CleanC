"""C盘清理工具 - Tkinter 图形界面（现代风格）"""

import os
import ctypes
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from scanner import scan_all, get_disk_info, format_size, is_admin
from cleaner import clean_selected, get_cleanup_report

# ── 配色方案 ──────────────────────────────────────────

COLORS = {
    "bg":             "#f0f2f5",
    "card":           "#ffffff",
    "text_primary":   "#1e293b",
    "text_secondary": "#64748b",
    "text_muted":     "#94a3b8",
    "accent":         "#4a6cf7",
    "accent_hover":   "#3b5de7",
    "accent_light":   "#eef1ff",
    "safe":           "#10b981",
    "safe_hover":     "#059669",
    "safe_bg":        "#ecfdf5",
    "safe_text":      "#059669",
    "caution":        "#f59e0b",
    "caution_bg":     "#fffbeb",
    "caution_text":   "#d97706",
    "danger":         "#ef4444",
    "danger_hover":   "#dc2626",
    "danger_bg":      "#fef2f2",
    "danger_text":    "#dc2626",
    "border":         "#e2e8f0",
    "divider":        "#f1f5f9",
    "white":          "#ffffff",
    "bar_green":      "#10b981",
    "bar_yellow":     "#f59e0b",
    "bar_red":        "#ef4444",
}

FONT_TITLE   = ("Microsoft YaHei UI", 15, "bold")
FONT_HEADING = ("Microsoft YaHei UI", 11, "bold")
FONT_BODY    = ("Microsoft YaHei UI", 10)
FONT_SMALL   = ("Microsoft YaHei UI", 9)
FONT_NUM     = ("Segoe UI", 20, "bold")
FONT_NUM_SUB = ("Segoe UI", 11)

CHECKED   = "☑"
UNCHECKED = "☐"


# ── 自定义按钮（支持 hover 效果） ──────────────────────

class ModernButton(tk.Frame):
    """圆角扁平按钮，支持 hover / disabled 状态"""

    def __init__(self, parent, text, bg, fg, hover_bg=None, font=FONT_BODY,
                 command=None, width=100, height=36, **kw):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, **kw)
        self.bg = bg
        self.fg = fg
        self.hover_bg = hover_bg or bg
        self.command = command
        self._enabled = True

        self.inner = tk.Frame(self, bg=bg, highlightthickness=0)
        self.inner.pack(fill=tk.BOTH, expand=True)

        self.label = tk.Label(self.inner, text=text, font=font,
                              bg=bg, fg=fg, padx=16, pady=6)
        self.label.pack()

        self.inner.configure(width=width, height=height)
        self.inner.pack_propagate(False)

        self._bind_events()

    def _bind_events(self):
        for w in (self, self.inner, self.label):
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
            w.bind("<Button-1>", self._on_click)

    def _on_enter(self, _e):
        if not self._enabled:
            return
        self.inner.configure(bg=self.hover_bg)
        self.label.configure(bg=self.hover_bg)

    def _on_leave(self, _e):
        if not self._enabled:
            return
        self.inner.configure(bg=self.bg)
        self.label.configure(bg=self.bg)

    def _on_click(self, _e):
        if self._enabled and self.command:
            self.command()

    def config(self, **kw):
        if "text" in kw:
            self.label.configure(text=kw.pop("text"))
        if "state" in kw:
            state = kw.pop("state")
            self._enabled = (state != tk.DISABLED)
            c = self.bg if self._enabled else COLORS["border"]
            self.inner.configure(bg=c)
            self.label.configure(bg=c, fg=COLORS["text_muted"] if not self._enabled else self.fg)
        super().config(**kw)

    def configure(self, **kw):
        self.config(**kw)


# ── 主窗口 ────────────────────────────────────────────

class CleanupApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("CleanC - C盘清理工具")
        self.root.geometry("960x680")
        self.root.minsize(760, 520)
        self.root.configure(bg=COLORS["bg"])

        self.results: list = []
        self.scanning = False
        self.cleaning = False

        # DPI 感知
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
        self._build_header()
        self._build_disk_bar()
        self._build_toolbar()
        self._build_list()
        self._build_progress()
        self._build_footer()

    def _build_header(self):
        """顶部标题栏"""
        h = tk.Frame(self.root, bg=COLORS["card"], height=48)
        h.pack(fill=tk.X, padx=12, pady=(12, 0))
        h.pack_propagate(False)

        tk.Label(h, text="🖥  C盘清理工具", font=FONT_TITLE,
                 bg=COLORS["card"], fg=COLORS["text_primary"]).pack(
            side=tk.LEFT, padx=16, pady=10)

        if not is_admin():
            warn = tk.Frame(h, bg=COLORS["danger_bg"])
            warn.pack(side=tk.RIGHT, padx=12, pady=8)
            tk.Label(warn, text="⚠ 非管理员模式，部分功能受限", font=FONT_SMALL,
                     bg=COLORS["danger_bg"], fg=COLORS["danger_text"]).pack(
                padx=10, pady=3)

    def _build_disk_bar(self):
        """磁盘用量可视化"""
        card = tk.Frame(self.root, bg=COLORS["card"])
        card.pack(fill=tk.X, padx=12, pady=(8, 0))

        inner = tk.Frame(card, bg=COLORS["card"])
        inner.pack(fill=tk.X, padx=16, pady=12)

        self.disk_label = tk.Label(inner, text="C盘: 扫描中...", font=FONT_HEADING,
                                   bg=COLORS["card"], fg=COLORS["text_primary"])
        self.disk_label.pack(anchor=tk.W)

        # 进度条行
        bar_row = tk.Frame(inner, bg=COLORS["card"])
        bar_row.pack(fill=tk.X, pady=(8, 4))

        self.disk_canvas = tk.Canvas(bar_row, height=10, bg=COLORS["border"],
                                     highlightthickness=0)
        self.disk_canvas.pack(fill=tk.X)

        # 数字行
        num_row = tk.Frame(inner, bg=COLORS["card"])
        num_row.pack(fill=tk.X)

        self.disk_detail_label = tk.Label(
            num_row, text="", font=FONT_SMALL,
            bg=COLORS["card"], fg=COLORS["text_secondary"]
        )
        self.disk_detail_label.pack(side=tk.LEFT)

    def _build_toolbar(self):
        """工具栏"""
        bar = tk.Frame(self.root, bg=COLORS["bg"])
        bar.pack(fill=tk.X, padx=12, pady=(8, 0))

        btn_frame = tk.Frame(bar, bg=COLORS["bg"])
        btn_frame.pack(side=tk.LEFT)

        self.btn_safe = ModernButton(btn_frame, "全选安全项", COLORS["accent_light"],
                                     COLORS["accent"], COLORS["border"],
                                     font=FONT_SMALL, width=90, height=30,
                                     command=self._select_safe)
        self.btn_safe.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_all = ModernButton(btn_frame, "全选", COLORS["white"],
                                    COLORS["text_secondary"], COLORS["border"],
                                    font=FONT_SMALL, width=60, height=30,
                                    command=lambda: self._select_all(True))
        self.btn_all.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_none = ModernButton(btn_frame, "取消全选", COLORS["white"],
                                     COLORS["text_secondary"], COLORS["border"],
                                     font=FONT_SMALL, width=72, height=30,
                                     command=lambda: self._select_all(False))
        self.btn_none.pack(side=tk.LEFT)

        self.selected_label = tk.Label(
            bar, text="", font=FONT_SMALL,
            bg=COLORS["bg"], fg=COLORS["text_secondary"]
        )
        self.selected_label.pack(side=tk.RIGHT, padx=4)

    def _build_list(self):
        """项目列表"""
        outer = tk.Frame(self.root, bg=COLORS["card"])
        outer.pack(fill=tk.BOTH, expand=True, padx=12, pady=6)

        tree_frame = tk.Frame(outer, bg=COLORS["card"])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=(10, 4))

        columns = ("check", "name", "size", "desc")
        self.tree = ttk.Treeview(
            tree_frame, columns=columns, show="headings",
            selectmode="browse"
        )
        self.tree.heading("check", text="")
        self.tree.heading("name", text="名称")
        self.tree.heading("size", text="大小")
        self.tree.heading("desc", text="说明")

        self.tree.column("check", width=36, anchor=tk.CENTER, stretch=False)
        self.tree.column("name", width=220, minwidth=140)
        self.tree.column("size", width=100, anchor=tk.E, stretch=False)
        self.tree.column("desc", width=400, minwidth=180)

        scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)

        self.tree.bind("<ButtonRelease-1>", self._on_tree_click)

        # 样式
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", font=FONT_BODY, rowheight=34,
                        background=COLORS["white"], fieldbackground=COLORS["white"],
                        foreground=COLORS["text_primary"], borderwidth=0)
        style.configure("Treeview.Heading", font=FONT_SMALL,
                        background=COLORS["bg"], foreground=COLORS["text_secondary"],
                        borderwidth=0, relief="flat")
        style.map("Treeview.Heading", relief=[("active", "flat")],
                  background=[("active", COLORS["border"])])
        style.map("Treeview", background=[("selected", COLORS["accent_light"])],
                  foreground=[("selected", COLORS["text_primary"])])

    def _build_progress(self):
        """进度条"""
        pf = tk.Frame(self.root, bg=COLORS["bg"])
        pf.pack(fill=tk.X, padx=12, pady=(4, 0))

        self.progress_bar = ttk.Progressbar(pf, mode="determinate")
        self.progress_bar.pack(fill=tk.X, side=tk.LEFT, expand=True)

        self.status_label = tk.Label(
            pf, text="就绪", font=FONT_SMALL,
            bg=COLORS["bg"], fg=COLORS["text_secondary"],
            width=16, anchor=tk.E
        )
        self.status_label.pack(side=tk.RIGHT, padx=(8, 0))

    def _build_footer(self):
        """底部操作栏"""
        foot = tk.Frame(self.root, bg=COLORS["card"], height=52)
        foot.pack(fill=tk.X, padx=12, pady=(6, 12))
        foot.pack_propagate(False)

        self.scan_btn = ModernButton(
            foot, "🔍 重新扫描", COLORS["accent"], COLORS["white"],
            COLORS["accent_hover"], font=FONT_BODY, width=120, height=38,
            command=self._start_scan
        )
        self.scan_btn.pack(side=tk.LEFT, padx=12, pady=7)

        self.exit_btn = ModernButton(
            foot, "退出", COLORS["white"], COLORS["text_secondary"],
            COLORS["border"], font=FONT_BODY, width=72, height=38,
            command=self.root.destroy
        )
        self.exit_btn.pack(side=tk.LEFT, padx=4, pady=7)

        self.clean_btn = ModernButton(
            foot, "🧹 清理选中", COLORS["safe"], COLORS["white"],
            COLORS["safe_hover"], font=FONT_BODY, width=120, height=38,
            command=self._start_clean
        )
        self.clean_btn.pack(side=tk.RIGHT, padx=12, pady=7)

    # ── 磁盘信息 ──────────────────────────────────────

    def _update_disk_info(self):
        """更新磁盘信息"""
        try:
            info = get_disk_info()
            total = info["total"]
            used = info["used"]
            free = info["free"]
            pct = used / total * 100 if total > 0 else 0

            self.disk_label.config(
                text=f"C盘: 已用 {format_size(used)} / {format_size(total)}"
            )
            self.disk_detail_label.config(
                text=f"剩余 {format_size(free)}  ({100 - pct:.0f}%)"
            )

            # 绘制磁盘用量条
            self._draw_disk_bar(pct)
        except Exception:
            self.disk_label.config(text="C盘: 无法获取磁盘信息")

    def _draw_disk_bar(self, pct):
        """绘制磁盘用量进度条（绿→黄→红渐变）"""
        c = self.disk_canvas
        c.delete("all")
        w = c.winfo_width()
        if w < 10:
            w = 800  # 默认宽度

        if pct < 50:
            color = COLORS["bar_green"]
        elif pct < 80:
            color = COLORS["bar_yellow"]
        else:
            color = COLORS["bar_red"]

        fill_w = int(w * pct / 100)
        c.create_rectangle(0, 0, fill_w, 10, fill=color, outline="", tags="bar")
        # 圆角效果：两端加小圆
        c.create_oval(0, 0, 10, 10, fill=color, outline="")
        if fill_w > 10:
            c.create_oval(fill_w - 10, 0, fill_w, 10, fill=color, outline="")

    # ── 扫描逻辑 ──────────────────────────────────────

    def _start_scan(self):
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
        def progress(i, total, msg):
            self.root.after(0, lambda: self._on_scan_progress(i, total, msg))

        try:
            results = scan_all(progress)
            self.root.after(0, lambda: self._on_scan_done(results))
        except Exception as e:
            self.root.after(0, lambda: self._on_scan_error(str(e)))

    def _on_scan_progress(self, i, total, msg):
        self.status_label.config(text=msg)

    def _on_scan_done(self, results):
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
        self.scanning = False
        self.progress_bar.stop()
        self.progress_bar.config(mode="determinate", value=0)
        self.scan_btn.config(state=tk.NORMAL, text="🔍 重新扫描")
        self.status_label.config(text=f"扫描失败: {error}")
        messagebox.showerror("扫描错误", f"扫描过程中发生错误:\n{error}")

    # ── 列表填充 ──────────────────────────────────────

    def _populate_tree(self):
        self.tree.delete(*self.tree.get_children())
        self._item_map = {}

        safe   = [r for r in self.results if r.target.safety == "safe" and r.exists]
        caution = [r for r in self.results if r.target.safety == "caution" and r.exists]
        danger = [r for r in self.results if r.target.safety == "danger" and r.exists]
        not_found = [r for r in self.results if not r.exists]

        self._setup_tags()

        def add_group(emoji, title, items, tag_color, bg_color):
            if not items:
                return
            total_size = sum(r.size for r in items)
            gid = self.tree.insert("", tk.END, values=(
                "", f"  {emoji}  {title}  ·  {format_size(total_size)}", "", ""
            ))
            self.tree.item(gid, tags=(f"grp_{title}",))

            for r in sorted(items, key=lambda x: x.size, reverse=True):
                check = CHECKED if r.checked else UNCHECKED
                desc = r.target.description
                if r.error:
                    desc = f"⚠ {r.error}"

                iid = self.tree.insert("", tk.END, values=(
                    check, f"  {r.target.name}", format_size(r.size), desc
                ))
                self.tree.item(iid, tags=(r.target.safety,))
                self._item_map[iid] = r

        add_group("🟢", "安全清理", safe, COLORS["safe"], COLORS["safe_bg"])
        add_group("🟡", "注意清理", caution, COLORS["caution"], COLORS["caution_bg"])
        add_group("🔴", "谨慎操作", danger, COLORS["danger"], COLORS["danger_bg"])

        if not_found:
            nf_id = self.tree.insert("", tk.END, values=(
                "", f"  ⬜  未安装 / 未发现  ·  {len(not_found)} 项", "", ""
            ))
            self.tree.item(nf_id, tags=("notfound",))

            for r in sorted(not_found, key=lambda x: x.target.name):
                iid = self.tree.insert("", tk.END, values=(
                    "", f"  {r.target.name}", "—", r.error or "未安装"
                ))
                self.tree.item(iid, tags=("notfound",))
                self._item_map[iid] = r

    def _setup_tags(self):
        """配置行样式"""
        style = ttk.Style()

        # 分组标题
        style.configure("grp.Treeview", font=FONT_HEADING)
        self.tree.tag_configure("grp_安全清理", font=FONT_HEADING,
                                background=COLORS["safe_bg"], foreground=COLORS["safe_text"])
        self.tree.tag_configure("grp_注意清理", font=FONT_HEADING,
                                background=COLORS["caution_bg"], foreground=COLORS["caution_text"])
        self.tree.tag_configure("grp_谨慎操作", font=FONT_HEADING,
                                background=COLORS["danger_bg"], foreground=COLORS["danger_text"])

        # 安全等级
        self.tree.tag_configure("safe", background=COLORS["safe_bg"])
        self.tree.tag_configure("caution", background=COLORS["caution_bg"])
        self.tree.tag_configure("danger", background=COLORS["danger_bg"])
        self.tree.tag_configure("notfound", background="#f8fafc",
                                foreground=COLORS["text_muted"], font=FONT_SMALL)

    # ── 交互处理 ──────────────────────────────────────

    def _on_tree_click(self, event):
        region = self.tree.identify_region(event.x, event.y)
        if region != "cell":
            return
        column = self.tree.identify_column(event.x)
        if column != "#1":
            return
        iid = self.tree.identify_row(event.y)
        if not iid or iid not in self._item_map:
            return

        item = self._item_map[iid]
        if not item.exists:
            return

        item.checked = not item.checked
        self.tree.set(iid, "check", CHECKED if item.checked else UNCHECKED)
        self._update_selected_label()

    def _select_safe(self):
        for iid, item in self._item_map.items():
            if item.exists:
                item.checked = (item.target.safety == "safe")
                self.tree.set(iid, "check", CHECKED if item.checked else UNCHECKED)
        self._update_selected_label()

    def _select_all(self, select: bool):
        for iid, item in self._item_map.items():
            if item.exists:
                item.checked = select
                self.tree.set(iid, "check", CHECKED if select else UNCHECKED)
        self._update_selected_label()

    def _update_selected_label(self):
        selected = [r for r in self.results if r.exists and r.checked]
        total_size = sum(r.size for r in selected)
        self.selected_label.config(
            text=f"已选: {len(selected)} 项 / {format_size(total_size)}"
        )

    # ── 清理逻辑 ──────────────────────────────────────

    def _start_clean(self):
        selected = [r for r in self.results if r.exists and r.checked]
        if not selected:
            messagebox.showinfo("提示", "请先勾选要清理的项目")
            return

        total_size = format_size(sum(r.size for r in selected))
        item_list = "\n".join(
            [f"  • {r.target.name} ({format_size(r.size)})" for r in selected[:10]]
        )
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
        def progress(i, total, msg):
            self.root.after(0, lambda: self._on_clean_progress(i, total, msg))

        try:
            cleaned = clean_selected(selected, progress)
            self.root.after(0, lambda: self._on_clean_done(cleaned))
        except Exception as e:
            self.root.after(0, lambda: self._on_clean_error(str(e)))

    def _on_clean_progress(self, i, total, msg):
        self.status_label.config(text=msg)

    def _on_clean_done(self, cleaned):
        self.cleaning = False
        self.progress_bar.stop()
        self.progress_bar.config(mode="determinate", value=100)
        self.clean_btn.config(state=tk.NORMAL, text="🧹 清理选中")
        self.scan_btn.config(state=tk.NORMAL, text="🔍 重新扫描")

        report = get_cleanup_report(cleaned)
        self.status_label.config(text="清理完成")
        self._update_disk_info()

        messagebox.showinfo("清理完成", report)
        self._start_scan()

    def _on_clean_error(self, error):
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
    root.after(500, app._start_scan)
    root.mainloop()


if __name__ == "__main__":
    main()