#!/usr/bin/env python3
"""番茄钟 - 简洁高效的桌面番茄工作法计时器"""

import tkinter as tk
from tkinter import ttk
import threading
import time
import math

# ---------- 常量 ----------
WORK_MINUTES = 25
SHORT_BREAK_MINUTES = 5
LONG_BREAK_MINUTES = 15
POMODOROS_PER_ROUND = 4          # 每 N 个番茄后进入长休息
TIMER_TICK_MS = 200              # 刷新间隔（毫秒）
FONT_TIMER = ("Segoe UI", 72, "bold")
FONT_LABEL = ("Segoe UI", 16, "bold")
FONT_PHASE = ("Segoe UI", 14)
FONT_BUTTON = ("Segoe UI", 11)
FONT_DOTS = ("Segoe UI", 18)
FONT_CHECK = ("Segoe UI", 10)

COLOR_BG = "#1e1e2e"
COLOR_FRAME = "#2a2a3c"
COLOR_TEXT = "#cdd6f4"
COLOR_SUBTLE = "#6c7086"
COLOR_ACCENT = "#f38ba8"         # 粉红（专注）
COLOR_BREAK = "#a6e3a1"          # 绿（休息）
COLOR_LONG_BREAK = "#89b4fa"     # 蓝（长休息）
COLOR_BUTTON = "#45475a"
COLOR_BUTTON_HOVER = "#585b70"
COLOR_BUTTON_TEXT = "#cdd6f4"
COLOR_PROGRESS_BG = "#313244"
COLOR_DOT_DONE = "#f38ba8"
COLOR_DOT_TODO = "#45475a"


class PomodoroApp(tk.Tk):
    """番茄钟主应用"""

    def __init__(self):
        super().__init__()

        # ---- 状态 ----
        self.work_sec = WORK_MINUTES * 60
        self.short_break_sec = SHORT_BREAK_MINUTES * 60
        self.long_break_sec = LONG_BREAK_MINUTES * 60

        self.remaining = self.work_sec        # 当前阶段剩余秒数（float）
        self.total = self.work_sec            # 当前阶段总秒数
        self.pomodoros = 0                    # 本轮已完成番茄数
        self.is_work = True                   # 是否在工作阶段
        self.running = False                  # 计时器是否在跑
        self._after_id = None                 # tk.after 句柄
        self._last_tick = 0.0                 # 上一次 tick 的 perf_counter

        # ---- 窗口设置 ----
        self.title("🍅 番茄钟")
        self.geometry("420x500")
        self.resizable(False, False)
        self.configure(bg=COLOR_BG)
        self.attributes("-topmost", True)

        # ---- 样式 ----
        self._configure_styles()

        # ---- 构建界面 ----
        self._build_ui()

        # ---- 居中 ----
        self.update_idletasks()
        w = self.winfo_width()
        h = self.winfo_height()
        x = (self.winfo_screenwidth() - w) // 2
        y = (self.winfo_screenheight() - h) // 2
        self.geometry(f"+{x}+{y}")

        # ---- 快捷键 ----
        self.bind("<space>", lambda e: self.toggle())
        self.bind("<Escape>", lambda e: self.reset())

        # ---- 初始显示 ----
        self._update_display()

    # ==================== 样式 ====================

    def _configure_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        # 按钮样式
        style.configure(
            "Pomodoro.TButton",
            font=FONT_BUTTON,
            background=COLOR_BUTTON,
            foreground=COLOR_BUTTON_TEXT,
            borderwidth=0,
            padding=(16, 8),
        )
        style.map(
            "Pomodoro.TButton",
            background=[("active", COLOR_BUTTON_HOVER), ("!active", COLOR_BUTTON)],
        )

    # ==================== UI 构建 ====================

    def _build_ui(self):
        # 主容器
        main = tk.Frame(self, bg=COLOR_BG, padx=30, pady=20)
        main.pack(fill=tk.BOTH, expand=True)

        # ---- 阶段标签 ----
        self.phase_label = tk.Label(
            main, text="🍅 专注工作", font=FONT_PHASE,
            bg=COLOR_BG, fg=COLOR_ACCENT
        )
        self.phase_label.pack(pady=(0, 10))

        # ---- 计时器 ----
        self.timer_var = tk.StringVar(value="25:00")
        timer_label = tk.Label(
            main, textvariable=self.timer_var, font=FONT_TIMER,
            bg=COLOR_BG, fg=COLOR_TEXT
        )
        timer_label.pack(pady=(0, 15))

        # ---- 进度条 ----
        self.progress = ttk.Progressbar(
            main, length=340, mode="determinate",
            style="Pomodoro.Horizontal.TProgressbar"
        )
        self._style_progressbar()
        self.progress.pack(pady=(0, 20))

        # ---- 按钮区 ----
        btn_frame = tk.Frame(main, bg=COLOR_BG)
        btn_frame.pack(pady=(0, 15))

        self.start_btn = ttk.Button(
            btn_frame, text="▶  开始", style="Pomodoro.TButton",
            command=self.start
        )
        self.start_btn.grid(row=0, column=0, padx=3)

        self.pause_btn = ttk.Button(
            btn_frame, text="⏸  暂停", style="Pomodoro.TButton",
            command=self.pause, state=tk.DISABLED
        )
        self.pause_btn.grid(row=0, column=1, padx=3)

        self.reset_btn = ttk.Button(
            btn_frame, text="↺  重置", style="Pomodoro.TButton",
            command=self.reset
        )
        self.reset_btn.grid(row=0, column=2, padx=3)

        self.skip_btn = ttk.Button(
            btn_frame, text="⏭  跳过", style="Pomodoro.TButton",
            command=self.skip
        )
        self.skip_btn.grid(row=0, column=3, padx=3)

        # ---- 番茄计数 ----
        self.dots_var = tk.StringVar()
        dots_label = tk.Label(
            main, textvariable=self.dots_var, font=FONT_DOTS,
            bg=COLOR_BG, fg=COLOR_DOT_DONE
        )
        dots_label.pack(pady=(5, 5))

        self.count_label = tk.Label(
            main, text="已完成 0 个番茄", font=FONT_CHECK,
            bg=COLOR_BG, fg=COLOR_SUBTLE
        )
        self.count_label.pack(pady=(0, 15))

        # ---- 置顶开关 ----
        self.topmost_var = tk.BooleanVar(value=True)
        cb = tk.Checkbutton(
            main, text="窗口置顶", variable=self.topmost_var,
            command=self._toggle_topmost,
            font=FONT_CHECK, bg=COLOR_BG, fg=COLOR_SUBTLE,
            selectcolor=COLOR_FRAME, activebackground=COLOR_BG,
            activeforeground=COLOR_TEXT
        )
        cb.pack()

    def _style_progressbar(self):
        """为进度条设置自定义颜色"""
        style = ttk.Style(self)
        style.layout(
            "Pomodoro.Horizontal.TProgressbar",
            [("Horizontal.Progressbar.trough",
              {"children": [("Horizontal.Progressbar.pbar",
                             {"side": "left", "sticky": "ns"})],
               "sticky": "nswe"})]
        )
        style.configure(
            "Pomodoro.Horizontal.TProgressbar",
            troughcolor=COLOR_PROGRESS_BG,
            background=COLOR_ACCENT,
            borderwidth=0,
            lightcolor=COLOR_ACCENT,
            darkcolor=COLOR_ACCENT,
        )

    # ==================== 计时核心 ====================

    def _tick(self):
        """每次计时滴答"""
        if not self.running:
            return

        now = time.perf_counter()
        elapsed = now - self._last_tick
        self._last_tick = now

        self.remaining -= elapsed
        if self.remaining <= 0:
            self.remaining = 0
            self._update_display()
            self._time_up()
            return

        self._update_display()
        self._after_id = self.after(TIMER_TICK_MS, self._tick)

    def _time_up(self):
        """计时结束，切换阶段"""
        self.running = False

        if self.is_work:
            # 完成一个番茄
            self.pomodoros += 1
            self._update_dots()

        self._notify()
        self._switch_phase()
        self._update_display()

    def _switch_phase(self):
        """切换到下一阶段"""
        if self.is_work:
            # 刚完成工作 → 进入休息
            self.is_work = False
            if self.pomodoros > 0 and self.pomodoros % POMODOROS_PER_ROUND == 0:
                # 长休息
                self.total = self.long_break_sec
                self.phase_label.config(
                    text="☕ 长休息", fg=COLOR_LONG_BREAK
                )
            else:
                # 短休息
                self.total = self.short_break_sec
                self.phase_label.config(
                    text="☕ 短休息", fg=COLOR_BREAK
                )
        else:
            # 刚完成休息 → 进入工作
            self.is_work = True
            self.total = self.work_sec
            self.phase_label.config(
                text="🍅 专注工作", fg=COLOR_ACCENT
            )

        self.remaining = self.total
        self._update_progressbar_color()

    def _notify(self):
        """通知：声音 + 弹窗"""
        # 声音（Windows: winsound / 跨平台: 打印 \a）
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except ImportError:
            print("\a", end="", flush=True)

        # 弹窗提醒（非阻塞线程）
        def popup():
            top = tk.Toplevel(self)
            top.title("⏰ 时间到！")
            top.geometry("280x100")
            top.resizable(False, False)
            top.configure(bg=COLOR_FRAME)
            top.attributes("-topmost", True)

            if self.is_work:
                msg = "休息结束，开始专注！"
            elif self.pomodoros % POMODOROS_PER_ROUND == 0:
                msg = "太棒了！来段长休息吧 🎉"
            else:
                msg = "番茄完成，休息一下 ☕"

            tk.Label(
                top, text=msg, font=("Segoe UI", 12),
                bg=COLOR_FRAME, fg=COLOR_TEXT, wraplength=240
            ).pack(expand=True)

            tk.Button(
                top, text="知道了", font=FONT_CHECK,
                command=top.destroy,
                bg=COLOR_BUTTON, fg=COLOR_BUTTON_TEXT,
                activebackground=COLOR_BUTTON_HOVER,
                borderwidth=0, padx=20, pady=6
            ).pack(pady=(0, 15))

            # 居中
            top.update_idletasks()
            tw, th = top.winfo_width(), top.winfo_height()
            sx = top.winfo_screenwidth()
            sy = top.winfo_screenheight()
            top.geometry(f"+{(sx - tw) // 2}+{(sy - th) // 2}")

            top.grab_set()
            top.focus_force()

        threading.Thread(target=popup, daemon=True).start()

    # ==================== 控件回调 ====================

    def start(self):
        """开始 / 继续计时"""
        if self.remaining <= 0:
            return  # 已结束，需要重置

        if self.running:
            return

        self.running = True
        self._last_tick = time.perf_counter()
        self._after_id = self.after(TIMER_TICK_MS, self._tick)

        self._update_button_states()
        self._update_title()

    def pause(self):
        """暂停计时"""
        if not self.running:
            return
        self.running = False
        if self._after_id:
            self.after_cancel(self._after_id)
            self._after_id = None
        self._update_button_states()
        self._update_title()

    def toggle(self):
        """开始 / 暂停切换（空格键）"""
        if self.running:
            self.pause()
        elif self.remaining > 0:
            self.start()

    def reset(self):
        """重置当前阶段"""
        self.running = False
        if self._after_id:
            self.after_cancel(self._after_id)
            self._after_id = None

        if self.is_work:
            self.total = self.work_sec
        elif self.pomodoros > 0 and self.pomodoros % POMODOROS_PER_ROUND == 0:
            self.total = self.long_break_sec
        else:
            self.total = self.short_break_sec

        self.remaining = self.total
        self._update_button_states()
        self._update_display()
        self._update_title()

    def skip(self):
        """跳过当前阶段"""
        self.running = False
        if self._after_id:
            self.after_cancel(self._after_id)
            self._after_id = None

        if self.is_work:
            self.pomodoros += 1
            self._update_dots()

        self._switch_phase()
        self._update_button_states()
        self._update_display()
        self._update_title()

    # ==================== 显示更新 ====================

    def _update_display(self):
        """刷新计时器文字 & 进度条"""
        secs = int(math.ceil(self.remaining))
        mins, secs = divmod(secs, 60)
        self.timer_var.set(f"{mins:02d}:{secs:02d}")

        if self.total > 0:
            progress_pct = (self.total - self.remaining) / self.total * 100
            self.progress["value"] = progress_pct
        else:
            self.progress["value"] = 0

        self._update_title()

    def _update_dots(self):
        """刷新番茄计数"""
        done = self.pomodoros % POMODOROS_PER_ROUND
        if done == 0 and self.pomodoros > 0:
            done = POMODOROS_PER_ROUND

        dots = "● " * done + "○ " * (POMODOROS_PER_ROUND - done)
        self.dots_var.set(dots.strip())
        self.count_label.config(text=f"已完成 {self.pomodoros} 个番茄")

    def _update_button_states(self):
        """根据运行状态启用/禁用按钮"""
        if self.running:
            self.start_btn.config(state=tk.DISABLED)
            self.pause_btn.config(state=tk.NORMAL)
        else:
            self.start_btn.config(
                state=tk.NORMAL if self.remaining > 0 else tk.DISABLED
            )
            self.pause_btn.config(state=tk.DISABLED)

    def _update_title(self):
        """窗口标题显示剩余时间"""
        mins, secs = divmod(int(math.ceil(self.remaining)), 60)
        phase = "🍅" if self.is_work else "☕"
        status = "▶" if self.running else "⏸"
        self.title(f"{phase} {mins:02d}:{secs:02d} {status}  番茄钟")

    def _update_progressbar_color(self):
        """根据阶段切换进度条颜色"""
        style = ttk.Style(self)
        if not self.is_work:
            if self.pomodoros > 0 and self.pomodoros % POMODOROS_PER_ROUND == 0:
                color = COLOR_LONG_BREAK
            else:
                color = COLOR_BREAK
        else:
            color = COLOR_ACCENT
        style.configure(
            "Pomodoro.Horizontal.TProgressbar",
            background=color, lightcolor=color, darkcolor=color
        )

    def _toggle_topmost(self):
        self.attributes("-topmost", self.topmost_var.get())


# ==================== 入口 ====================
if __name__ == "__main__":
    app = PomodoroApp()
    app.mainloop()
