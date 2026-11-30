"""
UZEX MACRO - công cụ tự viết (Windows).
Chức năng:
  F5  Ghi macro (bấm lại để dừng ghi)
  F6  Phát lại macro (lặp theo số lần nhập)
  F7  Auto rùa+mực (nhấn phím A/S/D khi pixel ở vạch đánh đổi màu)
  F8  Auto enzo+long điếu hải (giữ chuột để con trỏ xanh dương nằm trong vùng xanh lá)
  F9  Dừng tất cả
  F10 Thêm điểm lane (rhythm) tại vị trí chuột, theo thứ tự A, S, D
  F11 Đặt vùng thanh slider (bấm 2 lần: góc trên-trái, rồi góc dưới-phải)
  Xóa cấu hình: nút "Xóa calib"

Cài đặt:  pip install mss numpy pynput pywin32
Chạy:     python roblox_helper.py
Đóng gói: pip install pyinstaller && pyinstaller --onefile --noconsole roblox_helper.py
"""
import json
import threading
import time
import tkinter as tk
from tkinter import filedialog
from pathlib import Path

import mss
import numpy as np
import win32gui
from pynput import keyboard, mouse

CFG_FILE = Path(__file__).with_name("helper_config.json")
LANE_KEYS = ["a", "s", "d"]
HOTKEYS = {keyboard.Key.f5, keyboard.Key.f6, keyboard.Key.f7, keyboard.Key.f8,
           keyboard.Key.f9, keyboard.Key.f10, keyboard.Key.f11}

kb = keyboard.Controller()
ms = mouse.Controller()


BG, PANEL, FG, DIM, LINE = "#0a0a0a", "#151515", "#ffffff", "#8a8a8a", "#2a2a2a"
CW, CH = 128, 112
MODES = [("rm", "Rùa + mực", "F7 · Chạy"),
         ("el", "Enzo + Long\nĐiếu Hải", "F8 · Chạy"),
         ("mc", "Ghi / Phát", "F5 ghi · F6 phát")]
DESC = {
    "rm": "Quét pixel ở vạch đánh của 3 lane rồi tự nhấn A, S, D. Rê chuột tới từng vạch và bấm F10 để calib.",
    "el": "Theo dõi thanh trượt và giữ chuột để con trỏ xanh dương nằm trong vùng xanh lá. Bấm F11 hai lần để chọn vùng.",
    "mc": "Ghi thao tác chuột và phím rồi phát lại đúng nhịp. Chỉnh số vòng và thời gian nghỉ ở bên dưới.",
}


def ser_key(k):
    if isinstance(k, keyboard.KeyCode):
        return {"c": k.char} if k.char else {"v": k.vk}
    return {"k": k.name}


def de_key(d):
    if "c" in d:
        return keyboard.KeyCode.from_char(d["c"])
    if "v" in d:
        return keyboard.KeyCode.from_vk(d["v"])
    return keyboard.Key[d["k"]]


def load_cfg():
    try:
        return json.loads(CFG_FILE.read_text())
    except Exception:
        return {"lanes": [], "slider": None, "threshold": 40, "deadzone": 6}


def save_cfg(cfg):
    CFG_FILE.write_text(json.dumps(cfg))


def find_roblox():
    found = []

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd).strip() == "Roblox":
            found.append(hwnd)
    win32gui.EnumWindows(cb, None)
    return found[0] if found else None


def focus_roblox():
    hwnd = find_roblox()
    if not hwnd:
        return False
    try:
        win32gui.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def draw_turtle(cv, x, y, fg, bg):
    cv.create_oval(x + 2, y + 30, x + 12, y + 40, fill=fg, outline=fg)
    cv.create_oval(x + 28, y + 30, x + 38, y + 40, fill=fg, outline=fg)
    cv.create_oval(x + 2, y + 6, x + 12, y + 16, fill=fg, outline=fg)
    cv.create_oval(x + 28, y + 6, x + 38, y + 16, fill=fg, outline=fg)
    cv.create_polygon(x, y + 22, x + 8, y + 18, x + 8, y + 26, fill=fg, outline=fg)
    cv.create_oval(x + 34, y + 16, x + 48, y + 30, fill=fg, outline=fg)
    cv.create_oval(x + 40, y + 19, x + 43, y + 22, fill=bg, outline=bg)
    cv.create_oval(x + 6, y + 8, x + 38, y + 38, fill=fg, outline=fg)
    cv.create_oval(x + 16, y + 17, x + 28, y + 29, outline=bg, width=2)
    for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        cv.create_line(x + 22 + sx * 6, y + 23 + sy * 6, x + 22 + sx * 11, y + 23 + sy * 11, fill=bg, width=2)


def draw_squid(cv, x, y, fg, bg):
    cv.create_polygon(x + 22, y, x + 36, y + 20, x + 8, y + 20, fill=fg, outline=fg)
    cv.create_polygon(x + 4, y + 12, x + 14, y + 14, x + 12, y + 22, fill=fg, outline=fg)
    cv.create_polygon(x + 40, y + 12, x + 30, y + 14, x + 32, y + 22, fill=fg, outline=fg)
    cv.create_oval(x + 8, y + 16, x + 36, y + 30, fill=fg, outline=fg)
    cv.create_oval(x + 14, y + 20, x + 19, y + 25, fill=bg, outline=bg)
    cv.create_oval(x + 25, y + 20, x + 30, y + 25, fill=bg, outline=bg)
    for dx in (10, 17, 27, 34):
        cv.create_line(x + dx, y + 28, x + dx + (dx - 22) // 4, y + 36, x + dx - (dx - 22) // 6, y + 46,
                       fill=fg, width=3, smooth=True)


class App:
    def __init__(self):
        self.cfg = load_cfg()
        self.stop = threading.Event()
        self.worker = None
        self.events = []          # macro: (t, kind, data)
        self.recording = False
        self.rec_start = 0.0
        self.slider_pts = []

        self.mode = "rm"
        self.v_loops, self.v_gap = 1, 500
        self.v_thr = self.cfg.get("threshold", 40)
        self.v_dz = self.cfg.get("deadzone", 6)
        self.sv = {}
        self.root = tk.Tk()
        self.root.title("UZEX MACRO - Izen x Nghia")
        self.root.geometry("460x700")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        self.root.attributes("-topmost", True)

        tk.Label(self.root, text="Izen x Nghia", bg=BG, fg=FG, anchor="w",
                 font=("Segoe UI", 11, "bold")).pack(fill="x", padx=24, pady=(14, 0))
        head = tk.Frame(self.root, bg=BG)
        head.pack(fill="x", padx=24)
        tk.Label(head, text="UZEX MACRO", bg=BG, fg=FG, font=("Segoe UI", 22, "bold")).pack(side="left")
        tk.Label(head, text="v1.0", bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(side="right", anchor="n", pady=8)
        tk.Label(self.root, text="Mỗi chế độ có một tab riêng. Chọn tab rồi bấm Bắt đầu hoặc dùng phím tắt.",
                 bg=BG, fg=DIM, anchor="w", justify="left", wraplength=410,
                 font=("Segoe UI", 10)).pack(fill="x", padx=24, pady=(0, 10))

        cards = tk.Frame(self.root, bg=BG)
        cards.pack()
        self.card_cv = {}
        for i, (key, _t, _s) in enumerate(MODES):
            cv = tk.Canvas(cards, width=CW, height=CH, highlightthickness=0, cursor="hand2", bg=BG)
            cv.grid(row=0, column=i, padx=4)
            self.card_cv[key] = cv
            cv.bind("<Button-1>", lambda e, k=key: self.select_mode(k))
            cv.bind("<Enter>", lambda e, k=key: self.paint_card(k, True))
            cv.bind("<Leave>", lambda e, k=key: self.paint_card(k, False))
        self.paint_all()

        card = tk.Frame(self.root, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="x", padx=24, pady=(12, 0))
        self.status = tk.StringVar(value="Sẵn sàng")
        tk.Label(card, textvariable=self.status, bg=PANEL, fg=FG,
                 font=("Segoe UI", 14, "bold")).pack(pady=12)

        tk.Label(self.root, text="F5 ghi · F6 phát · F7 Rùa+mực · F8 Enzo+Long · F9 dừng · F10 lane · F11 vùng slider",
                 bg=BG, fg=DIM, wraplength=410, justify="left",
                 font=("Segoe UI", 8)).pack(side="bottom", padx=24, pady=(0, 12), anchor="w")

        def flat_btn(parent, text, fn, primary=False):
            n_bg, n_fg = (FG, BG) if primary else (PANEL, FG)
            h_bg = "#d9d9d9" if primary else "#232323"
            b = tk.Button(parent, text=text, command=fn, bg=n_bg, fg=n_fg, activebackground=h_bg,
                          activeforeground=n_fg, relief="flat", bd=0, cursor="hand2",
                          highlightbackground=LINE, highlightthickness=0 if primary else 1,
                          font=("Segoe UI", 10, "bold" if primary else "normal"), pady=8)
            b.bind("<Enter>", lambda e: b.config(bg=h_bg))
            b.bind("<Leave>", lambda e: b.config(bg=n_bg))
            return b

        self.page_box = tk.Frame(self.root, bg=BG)
        self.page_box.pack(fill="x", padx=24, pady=(14, 0))
        self.pages = {k: tk.Frame(self.page_box, bg=BG) for k in ("rm", "el", "mc")}
        self.info_vars = {k: tk.StringVar() for k in self.pages}

        def page_head(key):
            pg = self.pages[key]
            tk.Label(pg, text=DESC[key], bg=BG, fg=DIM, anchor="w", justify="left", wraplength=410,
                     font=("Segoe UI", 9)).pack(fill="x")
            tk.Label(pg, textvariable=self.info_vars[key], bg=BG, fg=FG, anchor="w",
                     font=("Segoe UI", 10, "bold")).pack(fill="x", pady=(8, 4))

        def spin_row(key, items):
            row = tk.Frame(self.pages[key], bg=BG)
            row.pack(fill="x", pady=(2, 6))
            for i, (label, name, init, lo, hi) in enumerate(items):
                f = tk.Frame(row, bg=BG)
                f.grid(row=0, column=i, padx=(0, 12), sticky="w")
                tk.Label(f, text=label, bg=BG, fg=DIM, font=("Segoe UI", 8)).pack(anchor="w")
                var = tk.StringVar(value=str(init))
                self.sv[name] = var
                var.trace_add("write", lambda *a: self.sync_vals())
                tk.Spinbox(f, from_=lo, to=hi, textvariable=var, width=14, bg=PANEL, fg=FG,
                           insertbackground=FG, buttonbackground=PANEL, relief="flat",
                           highlightbackground=LINE, highlightthickness=1,
                           font=("Segoe UI", 10)).pack(anchor="w", pady=(2, 0))

        def btn_row(key, items):
            row = tk.Frame(self.pages[key], bg=BG)
            row.pack(fill="x", pady=2)
            for c, (t, fn, prim) in enumerate(items):
                row.columnconfigure(c, weight=1, uniform="b")
                flat_btn(row, t, fn, prim).grid(row=0, column=c, sticky="ew", padx=(0 if c == 0 else 4, 0))

        def note(key, text):
            tk.Label(self.pages[key], text=text, bg=BG, fg=DIM, anchor="w", justify="left", wraplength=410,
                     font=("Segoe UI", 8)).pack(fill="x", pady=(8, 0))

        page_head("rm")
        spin_row("rm", [("Ngưỡng màu", "thr", self.v_thr, 5, 200)])
        btn_row("rm", [("BẮT ĐẦU (F7)", self.start_rhythm, True)])
        btn_row("rm", [("Dừng (F9)", self.stop_all, False), ("Xóa lane", self.clear_lanes, False)])
        note("rm", "Calib: rê chuột tới vạch đánh của lane A, rồi S, rồi D và bấm F10 ở mỗi vạch.")

        page_head("el")
        spin_row("el", [("Độ nhạy (px)", "dz", self.v_dz, 1, 50)])
        btn_row("el", [("BẮT ĐẦU (F8)", self.start_slider, True)])
        btn_row("el", [("Dừng (F9)", self.stop_all, False), ("Xóa vùng", self.clear_slider, False)])
        note("el", "Calib: rê chuột tới góc trên-trái thanh slider bấm F11, rồi góc dưới-phải bấm F11.")

        page_head("mc")
        spin_row("mc", [("Số vòng (0 = liên tục)", "loops", 1, 0, 9999),
                        ("Nghỉ giữa vòng (ms)", "gap", 500, 0, 60000)])
        btn_row("mc", [("Phát (F6)", self.play_macro, True)])
        btn_row("mc", [("Ghi macro (F5)", self.toggle_record, False), ("Dừng (F9)", self.stop_all, False)])
        btn_row("mc", [("Lưu tệp…", self.save_macro, False), ("Nạp tệp…", self.load_macro, False)])

        self.show_page("rm")
        self.sync_vals()
        self.refresh_info()

        self.hk = keyboard.GlobalHotKeys({
            "<f5>": lambda: (self.select_mode("mc"), self.toggle_record()),
            "<f6>": lambda: (self.select_mode("mc"), self.play_macro()),
            "<f7>": lambda: (self.select_mode("rm"), self.start_rhythm()),
            "<f8>": lambda: (self.select_mode("el"), self.start_slider()),
            "<f9>": self.stop_all,
            "<f10>": self.add_lane, "<f11>": self.add_slider_point})
        self.hk.start()
        self.k_listener = keyboard.Listener(on_press=self.rec_key_press, on_release=self.rec_key_release)
        self.m_listener = mouse.Listener(on_click=self.rec_click, on_move=self.rec_move)
        self.k_listener.start()
        self.m_listener.start()
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    # ---------- mode cards ----------
    def paint_all(self):
        for k in self.card_cv:
            self.paint_card(k)

    def paint_card(self, key, hover=False):
        cv = self.card_cv[key]
        sel = self.mode == key
        bg, fg = (FG, BG) if sel else (("#232323" if hover else PANEL), FG)
        cv.delete("all")
        cv.configure(bg=bg)
        if not sel:
            cv.create_rectangle(0, 0, CW - 1, CH - 1, outline=LINE)
        if key == "rm":
            draw_turtle(cv, 10, 10, fg, bg)
            draw_squid(cv, 72, 8, fg, bg)
        elif key == "el":
            cv.create_rectangle(18, 24, 110, 42, outline=fg, width=2)
            cv.create_rectangle(52, 28, 76, 38, fill=fg, outline=fg)
            cv.create_line(36, 16, 36, 50, fill=fg, width=3)
        else:
            cv.create_oval(20, 16, 52, 48, outline=fg, width=3)
            cv.create_oval(30, 26, 42, 38, fill=fg, outline=fg)
            cv.create_polygon(72, 16, 72, 48, 102, 32, fill=fg, outline=fg)
        title, sub = [(t, s2) for k, t, s2 in MODES if k == key][0]
        cv.create_text(CW // 2, 76, text=title, fill=fg, font=("Segoe UI", 10, "bold"), justify="center")
        cv.create_text(CW // 2, 100, text=sub, fill=fg if sel else DIM, font=("Segoe UI", 8))

    def show_page(self, key):
        for pg in self.pages.values():
            pg.pack_forget()
        self.pages[key].pack(fill="x")

    def select_mode(self, key):
        self.mode = key
        self.root.after(0, self.paint_all)
        self.root.after(0, lambda: self.show_page(key))

    def sync_vals(self):
        def num(name, default):
            try:
                return int(self.sv[name].get())
            except Exception:
                return default
        self.v_loops = max(0, num("loops", 1))
        self.v_gap = max(0, num("gap", 500))
        self.v_thr = min(200, max(5, num("thr", 40)))
        self.v_dz = min(50, max(1, num("dz", 6)))

    # ---------- save / load macro ----------
    def save_macro(self):
        if not self.events:
            self.set_status("Chưa có macro để lưu")
            return
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Macro UZEX", "*.json")])
        if not path:
            return
        out = []
        for t, kind, data in self.events:
            if kind in ("kd", "ku"):
                d = ser_key(data)
            elif kind == "mv":
                d = list(data)
            else:
                d = [data[0], data[1], data[2].name]
            out.append({"t": t, "kind": kind, "d": d})
        Path(path).write_text(json.dumps(out), encoding="utf-8")
        self.set_status(f"Đã lưu {len(out)} sự kiện")

    def load_macro(self):
        path = filedialog.askopenfilename(filetypes=[("Macro UZEX", "*.json")])
        if not path:
            return
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
            ev = []
            for r in raw:
                kind, d = r["kind"], r["d"]
                if kind in ("kd", "ku"):
                    data = de_key(d)
                elif kind == "mv":
                    data = (d[0], d[1])
                else:
                    data = (d[0], d[1], mouse.Button[d[2]])
                ev.append((float(r["t"]), kind, data))
            self.events = ev
            self.set_status(f"Đã nạp {len(ev)} sự kiện")
        except Exception:
            self.set_status("Tệp macro không hợp lệ")
        self.refresh_info()

    # ---------- UI helpers ----------
    def set_status(self, text):
        self.root.after(0, lambda: self.status.set(text))

    def refresh_info(self):
        def apply():
            self.info_vars["rm"].set(f"Lane đã calib: {len(self.cfg['lanes'])}/3  (F10)")
            self.info_vars["el"].set("Vùng slider: " + ("đã đặt" if self.cfg.get("slider") else "chưa đặt") + "  (F11)")
            self.info_vars["mc"].set(f"Macro hiện có: {len(self.events)} sự kiện")
        self.root.after(0, apply)

    def clear_lanes(self):
        self.cfg["lanes"] = []
        save_cfg(self.cfg)
        self.refresh_info()

    def clear_slider(self):
        self.cfg["slider"] = None
        self.slider_pts = []
        save_cfg(self.cfg)
        self.refresh_info()

    # ---------- calibration ----------
    def add_lane(self):
        if len(self.cfg["lanes"]) >= len(LANE_KEYS):
            self.cfg["lanes"] = []
        x, y = ms.position
        self.cfg["lanes"].append({"key": LANE_KEYS[len(self.cfg["lanes"])], "x": int(x), "y": int(y)})
        save_cfg(self.cfg)
        self.refresh_info()

    def add_slider_point(self):
        self.slider_pts.append([int(v) for v in ms.position])
        if len(self.slider_pts) == 2:
            (x1, y1), (x2, y2) = self.slider_pts
            self.cfg["slider"] = [min(x1, x2), min(y1, y2), abs(x2 - x1) or 1, abs(y2 - y1) or 1]
            self.slider_pts = []
            save_cfg(self.cfg)
        self.refresh_info()

    # ---------- macro record / play ----------
    def toggle_record(self):
        if self.recording:
            self.recording = False
            self.set_status(f"Đã ghi {len(self.events)} sự kiện")
        else:
            self.stop_all()
            self.events = []
            self.rec_start = time.perf_counter()
            self.recording = True
            self.set_status("Đang ghi... (F5 để dừng)")
        self.refresh_info()

    def _t(self):
        return time.perf_counter() - self.rec_start

    def rec_key_press(self, key):
        if self.recording and key not in HOTKEYS:
            self.events.append((self._t(), "kd", key))

    def rec_key_release(self, key):
        if self.recording and key not in HOTKEYS:
            self.events.append((self._t(), "ku", key))

    def rec_click(self, x, y, button, pressed):
        if self.recording:
            self.events.append((self._t(), "md" if pressed else "mu", (x, y, button)))

    def rec_move(self, x, y):
        if self.recording:
            if self.events and self.events[-1][1] == "mv" and self._t() - self.events[-1][0] < 0.02:
                return
            self.events.append((self._t(), "mv", (x, y)))

    def play_macro(self):
        if not self.events or self.recording:
            return
        self.stop_all()
        self._run(self._macro_loop, "Đang phát macro...")

    def _macro_loop(self):
        focus_roblox()
        total, gap, done = self.v_loops, self.v_gap / 1000.0, 0
        while total == 0 or done < total:
            t0 = time.perf_counter()
            for t, kind, data in self.events:
                while time.perf_counter() - t0 < t:
                    if self.stop.is_set():
                        return
                    time.sleep(0.001)
                if self.stop.is_set():
                    return
                if kind == "kd":
                    kb.press(data)
                elif kind == "ku":
                    kb.release(data)
                elif kind == "mv":
                    ms.position = data
                elif kind == "md":
                    ms.position = data[:2]
                    ms.press(data[2])
                elif kind == "mu":
                    ms.position = data[:2]
                    ms.release(data[2])
            done += 1
            end = time.perf_counter() + gap
            while time.perf_counter() < end:
                if self.stop.is_set():
                    return
                time.sleep(0.005)

    # ---------- auto rhythm ----------
    def start_rhythm(self):
        if not self.cfg["lanes"]:
            self.set_status("Chưa có lane: rê chuột tới vạch đánh, bấm F10")
            return
        self.stop_all()
        self.cfg["threshold"] = self.v_thr
        save_cfg(self.cfg)
        self._run(self._rhythm_loop, "Auto rùa+mực đang chạy")

    def _rhythm_loop(self):
        focus_roblox()
        lanes = self.cfg["lanes"]
        thr = self.v_thr
        with mss.mss() as sct:
            def lum(l):
                img = np.array(sct.grab({"left": l["x"] - 2, "top": l["y"] - 2, "width": 5, "height": 5}))
                return float(img[:, :, :3].mean())
            base = [np.median([lum(l) for _ in range(15)]) for l in lanes]
            last = [0.0] * len(lanes)
            while not self.stop.is_set():
                now = time.perf_counter()
                for i, l in enumerate(lanes):
                    if now - last[i] > 0.09 and abs(lum(l) - base[i]) > thr:
                        kb.press(l["key"])
                        time.sleep(0.03)
                        kb.release(l["key"])
                        last[i] = time.perf_counter()
                time.sleep(0.001)

    # ---------- auto slider ----------
    def start_slider(self):
        if not self.cfg.get("slider"):
            self.set_status("Chưa có vùng slider: F11 hai lần")
            return
        self.stop_all()
        self.cfg["deadzone"] = self.v_dz
        save_cfg(self.cfg)
        self._run(self._slider_loop, "Auto enzo+long điếu hải đang chạy")

    def _slider_loop(self):
        focus_roblox()
        x, y, w, h = self.cfg["slider"]
        dz = self.v_dz
        holding = False
        with mss.mss() as sct:
            while not self.stop.is_set():
                a = np.array(sct.grab({"left": x, "top": y, "width": w, "height": h}))[:, :, :3].astype(int)
                b, g, r = a[:, :, 0], a[:, :, 1], a[:, :, 2]
                cursor = (b > 150) & (r < 100) & (b - g > 40)       # con trỏ xanh dương
                zone = (g > 150) & (r < 130) & (b < 130)             # vùng xanh lá
                cx, zx = np.where(cursor.any(axis=0))[0], np.where(zone.any(axis=0))[0]
                if len(cx) and len(zx):
                    want = cx.mean() < zx.mean() - dz
                    if want and not holding:
                        ms.press(mouse.Button.left)
                        holding = True
                    elif not want and holding and cx.mean() > zx.mean() + dz:
                        ms.release(mouse.Button.left)
                        holding = False
                time.sleep(0.005)
        if holding:
            ms.release(mouse.Button.left)

    # ---------- run control ----------
    def _run(self, fn, text):
        self.stop.clear()
        self.set_status(text)

        def wrap():
            try:
                fn()
            finally:
                self.set_status("Đã dừng")
        self.worker = threading.Thread(target=wrap, daemon=True)
        self.worker.start()

    def stop_all(self):
        self.stop.set()
        self.recording = False
        for k in LANE_KEYS:
            kb.release(k)
        ms.release(mouse.Button.left)

    def quit(self):
        self.stop_all()
        self.hk.stop()
        self.k_listener.stop()
        self.m_listener.stop()
        self.root.destroy()


if __name__ == "__main__":
    App().root.mainloop()
