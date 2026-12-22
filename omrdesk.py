"""OMRDesk — Always-On-Top Digital OMR Sheet for Board & SQP Prep by Valyriancipher.

Zero external dependencies (Python 3.8–3.14+ standard library).
Designed to sit cleanly beside or float on top of your SQP PDF viewer while
you solve MCQs, with an exam timer, review flags, instant answer-key checking,
optional negative marking, and local score history tracking.
"""

from __future__ import annotations

import json
import re
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_TITLE = "OMRDesk — Digital OMR Sheet"
HISTORY_PATH = Path.home() / ".omrdesk_history.json"
OPTIONS = ("A", "B", "C", "D")


def parse_answer_key(raw: str, q_numbers: list[int]) -> dict[int, str]:
    """Parse flexible answer key formats:
    - '1:A, 2:C, 3:B' or '1-A 2-C 3-B' or '1. A  2. C'
    - 'A B C D A B' or 'ABCDAB' (mapped sequentially to q_numbers)
    """
    text = raw.strip().upper()
    if not text:
        return {}

    # Try explicit numbered pairs first: e.g. 6:C, 7-C, 8.A, 9) B
    pairs = re.findall(r"(\d+)\s*[:.\-)\s]\s*([ABCD])\b", text)
    if pairs:
        key_map: dict[int, str] = {}
        q_set = set(q_numbers)
        for num_s, opt in pairs:
            num = int(num_s)
            if num in q_set:
                key_map[num] = opt
        if key_map:
            return key_map

    # Otherwise extract sequential A/B/C/D letters
    letters = re.findall(r"[ABCD]", text)
    return {q: opt for q, opt in zip(q_numbers, letters)}


def grade_sheet(
    answers: dict[int, str],
    key: dict[int, str],
    q_numbers: list[int],
    marks_correct: float = 1.0,
    marks_wrong: float = 0.0,
) -> dict:
    """Grade answers against key and return detailed metrics."""
    correct = 0
    wrong = 0
    skipped = 0
    unkeyed = 0
    details: dict[int, dict[str, str]] = {}

    for q in q_numbers:
        user_ans = answers.get(q, "")
        right_ans = key.get(q, "")
        if not right_ans:
            unkeyed += 1
            details[q] = {"status": "unkeyed", "user": user_ans, "key": ""}
            continue
        if not user_ans:
            skipped += 1
            details[q] = {"status": "skipped", "user": "", "key": right_ans}
        elif user_ans == right_ans:
            correct += 1
            details[q] = {"status": "correct", "user": user_ans, "key": right_ans}
        else:
            wrong += 1
            details[q] = {"status": "wrong", "user": user_ans, "key": right_ans}

    keyed_total = correct + wrong + skipped
    max_score = keyed_total * marks_correct
    score = correct * marks_correct - wrong * marks_wrong
    attempted = correct + wrong
    accuracy = (correct / attempted * 100.0) if attempted else 0.0

    return {
        "correct": correct,
        "wrong": wrong,
        "skipped": skipped,
        "unkeyed": unkeyed,
        "total": keyed_total,
        "score": round(score, 2),
        "max_score": round(max_score, 2),
        "accuracy": round(accuracy, 1),
        "details": details,
    }


def load_history(path: Path = HISTORY_PATH) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def save_history_entry(entry: dict, path: Path = HISTORY_PATH) -> None:
    hist = load_history(path)
    hist.insert(0, entry)
    path.write_text(json.dumps(hist[:100], indent=2), encoding="utf-8")


class OMRDeskApp:
    BG = "#0f1117"
    CARD = "#171c28"
    BORDER = "#263047"
    TEXT = "#f1f5f9"
    MUTED = "#94a3b8"
    ACCENT = "#6366f1"
    FILL = "#818cf8"
    OK = "#22c55e"
    BAD = "#ef4444"
    WARN = "#f59e0b"

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("410x720")
        self.root.minsize(360, 540)
        self.root.configure(bg=self.BG)

        self.q_numbers: list[int] = list(range(1, 21))
        self.answers: dict[int, str] = {}
        self.flagged: set[int] = set()
        self.graded_result: dict | None = None
        self.row_widgets: dict[int, dict] = {}

        # Timer state
        self.timer_running = False
        self.timer_total_sec = 30 * 60
        self.timer_rem_sec = self.timer_total_sec
        self.elapsed_sec = 0
        self.timer_job = None

        self._build_ui()
        self._rebuild_bubbles()

    def _build_ui(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background=self.BG)
        style.configure("Card.TFrame", background=self.CARD)
        style.configure("TLabel", background=self.BG, foreground=self.TEXT, font=("Segoe UI", 9))
        style.configure("Card.TLabel", background=self.CARD, foreground=self.TEXT, font=("Segoe UI", 9))
        style.configure("Accent.TButton", background=self.ACCENT, foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(8, 4))
        style.map("Accent.TButton", background=[("active", "#818cf8")])

        # Top header bar
        top = tk.Frame(self.root, bg=self.BG, padx=12, pady=8)
        top.pack(fill="x")
        tk.Label(top, text="OMRDesk", bg=self.BG, fg="#f8fafc", font=("Segoe UI", 13, "bold")).pack(side="left")
        tk.Label(top, text="by Valyriancipher", bg=self.BG, fg=self.MUTED, font=("Segoe UI", 8)).pack(side="left", padx=6, pady=(3, 0))

        self.pin_var = tk.BooleanVar(value=True)
        self.root.attributes("-topmost", True)
        tk.Checkbutton(
            top, text="Always on Top", variable=self.pin_var, command=self._toggle_topmost,
            bg=self.BG, fg="#c7d2fe", selectcolor=self.CARD, activebackground=self.BG,
            activeforeground="#ffffff", font=("Segoe UI", 8, "bold")
        ).pack(side="right")

        # Test setup card
        setup = tk.Frame(self.root, bg=self.CARD, padx=10, pady=8, highlightbackground=self.BORDER, highlightthickness=1)
        setup.pack(fill="x", padx=12, pady=(0, 8))

        r1 = tk.Frame(setup, bg=self.CARD)
        r1.pack(fill="x", pady=(0, 6))
        tk.Label(r1, text="SQP / Test:", bg=self.CARD, fg=self.MUTED, font=("Segoe UI", 8)).pack(side="left")
        self.test_name_var = tk.StringVar(value="Class 10 Science SQP")
        tk.Entry(r1, textvariable=self.test_name_var, bg="#0d1017", fg=self.TEXT, insertbackground="#fff", relief="flat", font=("Segoe UI", 9)).pack(side="left", fill="x", expand=True, padx=(6, 0), ipady=2)

        r2 = tk.Frame(setup, bg=self.CARD)
        r2.pack(fill="x", pady=(0, 6))
        tk.Label(r2, text="Q#", bg=self.CARD, fg=self.MUTED, font=("Segoe UI", 8)).pack(side="left")
        self.start_q_var = tk.StringVar(value="1")
        tk.Entry(r2, textvariable=self.start_q_var, width=4, bg="#0d1017", fg=self.TEXT, insertbackground="#fff", relief="flat", justify="center").pack(side="left", padx=4, ipady=2)
        tk.Label(r2, text="to", bg=self.CARD, fg=self.MUTED, font=("Segoe UI", 8)).pack(side="left")
        self.end_q_var = tk.StringVar(value="20")
        tk.Entry(r2, textvariable=self.end_q_var, width=4, bg="#0d1017", fg=self.TEXT, insertbackground="#fff", relief="flat", justify="center").pack(side="left", padx=4, ipady=2)
        tk.Label(r2, text="Min:", bg=self.CARD, fg=self.MUTED, font=("Segoe UI", 8)).pack(side="left", padx=(6, 0))
        self.mins_var = tk.StringVar(value="30")
        tk.Entry(r2, textvariable=self.mins_var, width=4, bg="#0d1017", fg=self.TEXT, insertbackground="#fff", relief="flat", justify="center").pack(side="left", padx=4, ipady=2)
        ttk.Button(r2, text="Apply", style="Accent.TButton", command=self._apply_sheet_config).pack(side="right")

        # Presets + Timer row
        r3 = tk.Frame(setup, bg=self.CARD)
        r3.pack(fill="x")
        for label, s_q, e_q, mins in (("CBSE 20", 1, 20, 30), ("40 Qs", 1, 40, 60), ("100 Qs", 1, 100, 90)):
            tk.Button(
                r3, text=label, bg="#202738", fg="#cbd5e1", relief="flat", font=("Segoe UI", 8), padx=6, pady=2,
                command=lambda a=s_q, b=e_q, m=mins: self._apply_preset(a, b, m)
            ).pack(side="left", padx=(0, 4))

        self.timer_lbl = tk.Label(r3, text="30:00", bg=self.CARD, fg="#a5b4fc", font=("Consolas", 11, "bold"))
        self.timer_lbl.pack(side="right", padx=(6, 0))
        self.timer_btn = tk.Button(r3, text="▶ Start", bg=self.ACCENT, fg="#fff", relief="flat", font=("Segoe UI", 8, "bold"), padx=8, pady=2, command=self._toggle_timer)
        self.timer_btn.pack(side="right")

        # Live stats bar
        self.stats_var = tk.StringVar(value="Answered: 0 / 20  ·  Flagged: 0  ·  Left: 20")
        tk.Label(self.root, textvariable=self.stats_var, bg=self.BG, fg=self.MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=14, pady=(0, 4))

        # Scrollable OMR Bubble Sheet
        sheet_wrap = tk.Frame(self.root, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1)
        sheet_wrap.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        self.canvas = tk.Canvas(sheet_wrap, bg=self.CARD, highlightthickness=0)
        scrollbar = ttk.Scrollbar(sheet_wrap, orient="vertical", command=self.canvas.yview)
        self.bubbles_frame = tk.Frame(self.canvas, bg=self.CARD)

        self.bubbles_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_win = self.canvas.create_window((0, 0), window=self.bubbles_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self.canvas_win, width=e.width))
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Bottom Actions
        bottom = tk.Frame(self.root, bg=self.BG, padx=12, pady=8)
        bottom.pack(fill="x")
        ttk.Button(bottom, text="✓ Check Answer Key", style="Accent.TButton", command=self._open_grader_dialog).pack(side="left")
        tk.Button(bottom, text="History", bg="#1e2536", fg=self.TEXT, relief="flat", font=("Segoe UI", 9), padx=10, pady=4, command=self._open_history_dialog).pack(side="left", padx=6)
        tk.Button(bottom, text="Export", bg="#1e2536", fg=self.TEXT, relief="flat", font=("Segoe UI", 9), padx=10, pady=4, command=self._export_report).pack(side="left")
        tk.Button(bottom, text="Reset", bg="#2a1b24", fg="#fca5a5", relief="flat", font=("Segoe UI", 9), padx=10, pady=4, command=self._reset_sheet).pack(side="right")

        # Score banner (shown after grading)
        self.score_banner = tk.Label(self.root, text="", bg="#11221a", fg="#86efac", font=("Segoe UI", 9, "bold"), pady=6)

    def _on_mousewheel(self, event) -> None:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _toggle_topmost(self) -> None:
        self.root.attributes("-topmost", self.pin_var.get())

    def _apply_preset(self, start_q: int, end_q: int, mins: int) -> None:
        self.start_q_var.set(str(start_q))
        self.end_q_var.set(str(end_q))
        self.mins_var.set(str(mins))
        self._apply_sheet_config()

    def _apply_sheet_config(self) -> None:
        try:
            s_q = max(1, int(self.start_q_var.get().strip()))
            e_q = max(s_q, min(s_q + 199, int(self.end_q_var.get().strip())))
            mins = max(1, min(300, int(self.mins_var.get().strip())))
        except ValueError:
            messagebox.showwarning("OMRDesk", "Enter valid numbers for Q# range and minutes.")
            return

        self.q_numbers = list(range(s_q, e_q + 1))
        self.answers = {q: v for q, v in self.answers.items() if q in self.q_numbers}
        self.flagged = {q for q in self.flagged if q in self.q_numbers}
        self.graded_result = None
        self.score_banner.pack_forget()

        self._stop_timer()
        self.timer_total_sec = mins * 60
        self.timer_rem_sec = self.timer_total_sec
        self.elapsed_sec = 0
        self._update_timer_label()
        self._rebuild_bubbles()

    def _rebuild_bubbles(self) -> None:
        for w in self.bubbles_frame.winfo_children():
            w.destroy()
        self.row_widgets.clear()

        for idx, q in enumerate(self.q_numbers):
            row_bg = "#141925" if idx % 2 == 0 else self.CARD
            row = tk.Frame(self.bubbles_frame, bg=row_bg, padx=10, pady=5)
            row.pack(fill="x")

            q_lbl = tk.Label(row, text=f"Q{q:>2}", width=4, anchor="w", bg=row_bg, fg="#e2e8f0", font=("Consolas", 10, "bold"))
            q_lbl.pack(side="left")

            btns: dict[str, tk.Button] = {}
            for opt in OPTIONS:
                b = tk.Button(
                    row, text=opt, width=3, relief="flat", cursor="hand2",
                    font=("Segoe UI", 9, "bold"),
                    command=lambda qn=q, op=opt: self._select_option(qn, op),
                )
                b.pack(side="left", padx=4)
                btns[opt] = b

            flag_btn = tk.Button(
                row, text="⚑", width=2, relief="flat", cursor="hand2",
                font=("Segoe UI", 9),
                command=lambda qn=q: self._toggle_flag(qn),
            )
            flag_btn.pack(side="left", padx=(8, 4))

            res_lbl = tk.Label(row, text="", bg=row_bg, fg=self.MUTED, font=("Segoe UI", 8, "bold"), anchor="e")
            res_lbl.pack(side="right", fill="x", expand=True)

            self.row_widgets[q] = {"row_bg": row_bg, "btns": btns, "flag": flag_btn, "res": res_lbl}
            self._paint_row(q)

        self._update_stats()

    def _paint_row(self, q: int) -> None:
        info = self.row_widgets[q]
        selected = self.answers.get(q, "")
        detail = self.graded_result["details"].get(q) if self.graded_result else None

        for opt, btn in info["btns"].items():
            bg = "#202738"
            fg = "#cbd5e1"
            if detail and detail["status"] != "unkeyed":
                if opt == detail["key"] and detail["status"] == "correct":
                    bg, fg = self.OK, "#052e16"
                elif opt == detail["user"] and detail["status"] == "wrong":
                    bg, fg = self.BAD, "#ffffff"
                elif opt == detail["key"] and detail["status"] in ("wrong", "skipped"):
                    bg, fg = "#14532d", "#86efac"
            elif opt == selected:
                bg, fg = self.FILL, "#0f172a"
            btn.configure(bg=bg, fg=fg, activebackground=bg, activeforeground=fg)

        is_flag = q in self.flagged
        info["flag"].configure(
            bg=self.WARN if is_flag else info["row_bg"],
            fg="#0f172a" if is_flag else "#475569",
        )

        if detail and detail["status"] == "correct":
            info["res"].configure(text="✓", fg=self.OK)
        elif detail and detail["status"] == "wrong":
            info["res"].configure(text=f"✗ ({detail['key']})", fg=self.BAD)
        elif detail and detail["status"] == "skipped":
            info["res"].configure(text=f"— ({detail['key']})", fg=self.WARN)
        else:
            info["res"].configure(text="", fg=self.MUTED)

    def _select_option(self, q: int, opt: str) -> None:
        if self.answers.get(q) == opt:
            self.answers.pop(q, None)
        else:
            self.answers[q] = opt
        if self.graded_result:
            self.graded_result = None
            self.score_banner.pack_forget()
            for qn in self.q_numbers:
                self._paint_row(qn)
        else:
            self._paint_row(q)
        self._update_stats()

    def _toggle_flag(self, q: int) -> None:
        if q in self.flagged:
            self.flagged.remove(q)
        else:
            self.flagged.add(q)
        self._paint_row(q)
        self._update_stats()

    def _update_stats(self) -> None:
        total = len(self.q_numbers)
        ans = len(self.answers)
        flg = len(self.flagged)
        self.stats_var.set(f"Answered: {ans} / {total}  ·  Flagged: {flg}  ·  Left: {total - ans}")

    def _toggle_timer(self) -> None:
        if self.timer_running:
            self._stop_timer()
        else:
            self.timer_running = True
            self.timer_btn.configure(text="⏸ Pause", bg="#475569")
            self._tick_timer()

    def _stop_timer(self) -> None:
        self.timer_running = False
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None
        self.timer_btn.configure(text="▶ Start", bg=self.ACCENT)

    def _tick_timer(self) -> None:
        if not self.timer_running:
            return
        self.elapsed_sec += 1
        if self.timer_rem_sec > 0:
            self.timer_rem_sec -= 1
            self._update_timer_label()
            if self.timer_rem_sec == 0:
                self._stop_timer()
                messagebox.showinfo("OMRDesk", "Time's up! Click 'Check Answer Key' to grade your OMR sheet.")
                return
        self.timer_job = self.root.after(1000, self._tick_timer)

    def _update_timer_label(self) -> None:
        m, s = divmod(self.timer_rem_sec, 60)
        color = self.WARN if self.timer_rem_sec <= 300 else "#a5b4fc"
        self.timer_lbl.configure(text=f"{m:02d}:{s:02d}", fg=color)

    def _reset_sheet(self) -> None:
        if self.answers and not messagebox.askyesno("Reset OMR", "Clear all marked bubbles and reset the timer?"):
            return
        self.answers.clear()
        self.flagged.clear()
        self.graded_result = None
        self.score_banner.pack_forget()
        self._stop_timer()
        self.timer_rem_sec = self.timer_total_sec
        self.elapsed_sec = 0
        self._update_timer_label()
        for q in self.q_numbers:
            self._paint_row(q)
        self._update_stats()

    def _open_grader_dialog(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Check Answer Key")
        win.geometry("400x360")
        win.configure(bg=self.BG)
        win.attributes("-topmost", True)

        tk.Label(win, text="Paste Answer Key", bg=self.BG, fg=self.TEXT, font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=14, pady=(12, 2))
        tk.Label(win, text="Accepts: 'A B C D ...' or 'ABCD...' or '1:A, 2:C, 3:B'", bg=self.BG, fg=self.MUTED, font=("Segoe UI", 8)).pack(anchor="w", padx=14)

        key_box = tk.Text(win, height=7, bg=self.CARD, fg=self.TEXT, insertbackground="#fff", relief="flat", font=("Consolas", 10), padx=8, pady=8)
        key_box.pack(fill="both", expand=True, padx=14, pady=8)

        scheme_row = tk.Frame(win, bg=self.BG)
        scheme_row.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(scheme_row, text="Marks (+):", bg=self.BG, fg=self.MUTED, font=("Segoe UI", 9)).pack(side="left")
        pos_var = tk.StringVar(value="1")
        tk.Entry(scheme_row, textvariable=pos_var, width=4, bg=self.CARD, fg=self.TEXT, relief="flat", justify="center").pack(side="left", padx=4)
        tk.Label(scheme_row, text="Negative (-):", bg=self.BG, fg=self.MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(10, 0))
        neg_var = tk.StringVar(value="0")
        tk.Entry(scheme_row, textvariable=neg_var, width=4, bg=self.CARD, fg=self.TEXT, relief="flat", justify="center").pack(side="left", padx=4)
        tk.Label(scheme_row, text="(0 for CBSE)", bg=self.BG, fg=self.MUTED, font=("Segoe UI", 8)).pack(side="left", padx=4)

        def run_check() -> None:
            parsed = parse_answer_key(key_box.get("1.0", "end"), self.q_numbers)
            if not parsed:
                messagebox.showwarning("OMRDesk", "No valid A/B/C/D answers found.", parent=win)
                return
            try:
                pos = float(pos_var.get().strip())
                neg = float(neg_var.get().strip())
            except ValueError:
                pos, neg = 1.0, 0.0

            self._stop_timer()
            res = grade_sheet(self.answers, parsed, self.q_numbers, pos, neg)
            self.graded_result = res
            for q in self.q_numbers:
                self._paint_row(q)

            em, es = divmod(self.elapsed_sec, 60)
            summary = f"Score: {res['score']}/{res['max_score']}  ·  ✓ {res['correct']}  ✗ {res['wrong']}  — {res['skipped']}  ·  Acc: {res['accuracy']}%"
            self.score_banner.configure(text=summary)
            self.score_banner.pack(fill="x", padx=12, pady=(0, 8))

            save_history_entry({
                "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "test": self.test_name_var.get().strip() or "Untitled SQP",
                "range": f"Q{self.q_numbers[0]}-Q{self.q_numbers[-1]}",
                "score": res["score"],
                "max_score": res["max_score"],
                "correct": res["correct"],
                "wrong": res["wrong"],
                "skipped": res["skipped"],
                "accuracy": res["accuracy"],
                "time": f"{em:02d}:{es:02d}",
            })
            win.destroy()

        ttk.Button(win, text="Grade OMR Sheet", style="Accent.TButton", command=run_check).pack(anchor="e", padx=14, pady=(0, 12))

    def _open_history_dialog(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Past SQP Scores")
        win.geometry("540x360")
        win.configure(bg=self.BG)
        win.attributes("-topmost", True)

        hist = load_history()
        cols = ("date", "test", "score", "acc", "time")
        tree = ttk.Treeview(win, columns=cols, show="headings")
        for cid, label, w in (("date", "Date", 115), ("test", "Test / SQP", 185), ("score", "Score", 80), ("acc", "Accuracy", 75), ("time", "Time", 60)):
            tree.heading(cid, text=label)
            tree.column(cid, width=w)
        for item in hist:
            tree.insert("", "end", values=(
                item.get("date", ""),
                f"{item.get('test', '')} ({item.get('range', '')})",
                f"{item.get('score', 0)}/{item.get('max_score', 0)}",
                f"{item.get('accuracy', 0)}%",
                item.get("time", ""),
            ))
        tree.pack(fill="both", expand=True, padx=12, pady=12)

    def _export_report(self) -> None:
        out = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text Report", "*.txt")], initialfile=f"OMR_{datetime.now().strftime('%Y%m%d_%H%M')}.txt")
        if not out:
            return
        lines = [
            f"OMRDesk Report — {self.test_name_var.get()}",
            f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            f"Questions: Q{self.q_numbers[0]}–Q{self.q_numbers[-1]}",
            "",
        ]
        if self.graded_result:
            r = self.graded_result
            lines.append(f"Score: {r['score']} / {r['max_score']}  |  Correct: {r['correct']}  |  Wrong: {r['wrong']}  |  Skipped: {r['skipped']}  |  Accuracy: {r['accuracy']}%")
            lines.append("")
        for q in self.q_numbers:
            ans = self.answers.get(q, "-")
            flg = " [FLAGGED]" if q in self.flagged else ""
            extra = ""
            if self.graded_result:
                d = self.graded_result["details"].get(q, {})
                if d.get("key"):
                    extra = f"  | Key: {d['key']} ({d['status'].upper()})"
            lines.append(f"Q{q:>2}: {ans}{extra}{flg}")
        Path(out).write_text("\n".join(lines), encoding="utf-8")
        messagebox.showinfo("Exported", f"Saved report to {out}")


def main() -> None:
    root = tk.Tk()
    OMRDeskApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
