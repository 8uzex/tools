"""
UZEX Macro 1.0 - Game macro cho mini game Heavyweight Fishing.
Cài đặt khi chạy từ source: python -m pip install pynput mss numpy
Chạy: python uzex_macro.py

Giữ cơ chế nhận diện màn hình của ToolAuto:
- Rùa: nhận diện nốt ở 3 làn A/S/D và bỏ qua nốt đỏ.
- Enzo + Long Điếu Hải: nhận diện vạch xanh, click khi vào vùng xanh lá và tránh vùng đỏ.

F8 = Bật macro, F9 = Tắt macro.
Macro đã lưu gồm chế độ và vùng nhận diện đã chọn.
"""
import ctypes
import json
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np
import mss
from pynput import keyboard, mouse

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

kb = keyboard.Controller()
ms = mouse.Controller()

APP_DIR = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__
))
CFG_FILE = os.path.join(APP_DIR, "uzex_macro_config.json")

MODES = {
    "turtle": ("Rùa", "Phím A / S / D"),
    "boss": ("Enzo + Long Điếu Hải", "Chuột trái"),
}


def pick_region(root, prompt):
    """Kéo chuột khoanh vùng trên màn hình. Trả về dict mss hoặc None."""
    result = {}
    top = tk.Toplevel(root)
    top.attributes("-fullscreen", True)
    top.attributes("-alpha", 0.3)
    top.attributes("-topmost", True)
    top.configure(bg="black")
    canvas = tk.Canvas(top, bg="black", highlightthickness=0, cursor="crosshair")
    canvas.pack(fill="both", expand=True)
    canvas.create_text(
        top.winfo_screenwidth() // 2, 60,
        text=prompt + "  (Esc = hủy)",
        fill="white", font=("Segoe UI", 18, "bold")
    )
    state = {}

    def down(event):
        state["x0"], state["y0"] = event.x_root, event.y_root
        state["rect"] = canvas.create_rectangle(
            event.x, event.y, event.x, event.y, outline="red", width=2
        )

    def move(event):
        if "rect" in state:
            canvas.coords(
                state["rect"], state["x0"], state["y0"], event.x_root, event.y_root
            )

    def up(event):
        x0, x1 = sorted((state["x0"], event.x_root))
        y0, y1 = sorted((state["y0"], event.y_root))
        if x1 - x0 > 3 and y1 - y0 > 3:
            result.update(left=x0, top=y0, width=x1 - x0, height=y1 - y0)
        top.destroy()

    canvas.bind("<ButtonPress-1>", down)
    canvas.bind("<B1-Motion>", move)
    canvas.bind("<ButtonRelease-1>", up)
    top.bind("<Escape>", lambda _event: top.destroy())
    top.focus_force()
    root.wait_window(top)
    return result or None


def grab(sct, region):
    return np.asarray(sct.grab(region))[:, :, :3].astype(np.int16)


class App:
    def __init__(self, root):
        self.root = root
        root.title("UZEX Macro")
        root.geometry("560x560")
        root.minsize(520, 520)
        root.configure(bg="#f4f4f8")
        root.attributes("-topmost", True)

        self.mode = tk.StringVar(value="turtle")
        self.running = False
        self.cfg = {}
        self.hotkeys = None

        if os.path.exists(CFG_FILE):
            try:
                with open(CFG_FILE, "r", encoding="utf-8") as file:
                    self.cfg = json.load(file)
            except (OSError, json.JSONDecodeError):
                self.cfg = {}

        self.cfg.setdefault("macros", {})

        head = tk.Frame(root, bg="#f4f4f8")
        head.pack(fill="x", padx=20, pady=(14, 0))
        tk.Label(
            head, text="UZEX Macro", font=("Segoe UI", 22, "bold"),
            bg="#f4f4f8"
        ).pack(side="left")
        tk.Label(head, text="1.0", bg="#f4f4f8", fg="#666").pack(side="right")
        tk.Label(
            root, text="Game Macro • Heavyweight Fishing",
            bg="#f4f4f8", fg="#666"
        ).pack(anchor="w", padx=20)

        cards = tk.Frame(root, bg="#f4f4f8")
        cards.pack(fill="x", padx=16, pady=12)
        self.cards = {}
        for index, (key, (name, sub)) in enumerate(MODES.items()):
            card = tk.Frame(
                cards, bg="white", highlightthickness=2,
                highlightbackground="#ddd", cursor="hand2"
            )
            card.grid(row=0, column=index, padx=6, sticky="nsew")
            cards.columnconfigure(index, weight=1)
            tk.Label(
                card, text=name, font=("Segoe UI", 13, "bold"), bg="white"
            ).pack(pady=(20, 2))
            tk.Label(card, text=sub, bg="white", fg="#777").pack(pady=(0, 18))
            for widget in [card] + list(card.winfo_children()):
                widget.bind("<Button-1>", lambda _e, k=key: self.select(k))
            self.cards[key] = card

        self.lbl_status = tk.Label(
            root, text="Macro đang tắt", fg="#b32d3f",
            font=("Segoe UI", 14, "bold"), bg="#f4f4f8"
        )
        self.lbl_status.pack(pady=(4, 2))
        self.lbl_hint = tk.Label(
            root, bg="#f4f4f8", fg="#777", wraplength=520,
            justify="center"
        )
        self.lbl_hint.pack(padx=16)

        calibrate_row = tk.Frame(root, bg="#f4f4f8")
        calibrate_row.pack(pady=(10, 5))
        tk.Button(
            calibrate_row, text="Chọn vùng nhận diện",
            command=self.calibrate
        ).pack(side="left", padx=5)

        # Lưu / tải macro profile (chế độ + vùng đã hiệu chỉnh).
        profile = tk.LabelFrame(
            root, text="Macro đã lưu", bg="#f4f4f8",
            padx=10, pady=8, fg="#333"
        )
        profile.pack(fill="x", padx=20, pady=6)
        profile_row = tk.Frame(profile, bg="#f4f4f8")
        profile_row.pack(fill="x")
        self.profile_name = tk.StringVar()
        tk.Entry(
            profile_row, textvariable=self.profile_name,
            font=("Segoe UI", 10)
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))
        tk.Button(profile_row, text="Lưu macro", command=self.save_macro).pack(side="left")
        tk.Button(profile_row, text="Tải macro", command=self.load_macro).pack(side="left", padx=(6, 0))
        self.profile_list = ttk.Combobox(profile, state="readonly")
        self.profile_list.pack(fill="x", pady=(8, 0))
        self.refresh_profiles()

        buttons = tk.Frame(root, bg="#f4f4f8")
        buttons.pack(fill="x", padx=16, pady=10)
        self.btn_toggle = tk.Button(
            buttons, text="BẬT MACRO (F8)",
            font=("Segoe UI", 12, "bold"), command=self.toggle,
            height=2, bg="#168348", fg="white"
        )
        self.btn_toggle.pack(side="left", expand=True, fill="x", padx=6)
        tk.Button(
            buttons, text="TẮT MACRO (F9)",
            font=("Segoe UI", 12, "bold"), command=self.stop,
            height=2, bg="#b32d3f", fg="white"
        ).pack(side="left", expand=True, fill="x", padx=6)

        self.hotkeys = keyboard.GlobalHotKeys({
            "<f8>": lambda: root.after(0, self.start),
            "<f9>": lambda: root.after(0, self.stop),
        })
        self.hotkeys.start()
        self.select("turtle")
        root.protocol("WM_DELETE_WINDOW", self.close)

    def select(self, key):
        if self.running:
            return
        self.mode.set(key)
        for card_key, card in self.cards.items():
            card.configure(
                highlightbackground="#1a73e8" if card_key == key else "#ddd"
            )
        if hasattr(self, "lbl_hint"):
            hint = (
                "Rùa dùng A/S/D. Chọn vùng nhận diện: khoanh 3 dải mỏng "
                "ngay trên vạch đánh của làn A, S và D."
                if key == "turtle" else
                "Enzo + Long Điếu Hải: khoanh toàn bộ thanh ngang có vạch "
                "xanh dương, vùng xanh lá và vùng đỏ."
            )
            self.lbl_hint.config(text=hint)

    def persist(self):
        temp_file = CFG_FILE + ".tmp"
        with open(temp_file, "w", encoding="utf-8") as file:
            json.dump(self.cfg, file, ensure_ascii=False, indent=2)
        os.replace(temp_file, CFG_FILE)

    def refresh_profiles(self):
        names = sorted(self.cfg.get("macros", {}).keys())
        self.profile_list["values"] = names
        if names and self.profile_list.get() not in names:
            self.profile_list.set(names[0])
        elif not names:
            self.profile_list.set("")

    def save_macro(self):
        if self.running:
            messagebox.showinfo("UZEX Macro", "Hãy tắt macro trước khi lưu.")
            return
        name = self.profile_name.get().strip()
        if not name:
            messagebox.showwarning("UZEX Macro", "Nhập tên macro trước khi lưu.")
            return
        key = self.mode.get()
        if key not in self.cfg:
            messagebox.showwarning(
                "UZEX Macro", "Bạn cần chọn vùng nhận diện trước khi lưu macro."
            )
            return
        self.cfg.setdefault("macros", {})[name] = {
            "mode": key,
            "region": self.cfg[key]
        }
        try:
            self.persist()
            self.refresh_profiles()
            self.profile_list.set(name)
            messagebox.showinfo("UZEX Macro", f"Đã lưu macro: {name}")
        except OSError as error:
            messagebox.showerror("UZEX Macro", f"Không thể lưu macro:\n{error}")

    def load_macro(self):
        if self.running:
            messagebox.showinfo("UZEX Macro", "Hãy tắt macro trước khi tải.")
            return
        name = self.profile_list.get()
        saved = self.cfg.get("macros", {}).get(name)
        if not saved:
            messagebox.showwarning("UZEX Macro", "Chưa chọn macro hợp lệ.")
            return
        key = saved.get("mode")
        if key not in MODES or "region" not in saved:
            messagebox.showerror("UZEX Macro", "Dữ liệu macro không hợp lệ.")
            return
        self.cfg[key] = saved["region"]
        self.select(key)
        try:
            self.persist()
            messagebox.showinfo("UZEX Macro", f"Đã tải macro: {name}")
        except OSError as error:
            messagebox.showerror("UZEX Macro", f"Không thể cập nhật cấu hình:\n{error}")

    def calibrate(self):
        if self.running:
            return
        self.root.withdraw()
        self.root.update()
        time.sleep(0.25)
        try:
            if self.mode.get() == "turtle":
                lanes = {}
                for lane in "ASD":
                    region = pick_region(
                        self.root, f"Khoanh dải vạch đánh của làn {lane}"
                    )
                    if not region:
                        return
                    lanes[lane] = region
                self.cfg["turtle"] = lanes
            else:
                region = pick_region(
                    self.root, "Khoanh thanh ngang của boss (vạch + vùng xanh/đỏ)"
                )
                if not region:
                    return
                self.cfg["boss"] = region
            self.persist()
        except OSError as error:
            messagebox.showerror("UZEX Macro", f"Không thể lưu vùng:\n{error}")
        finally:
            self.root.deiconify()

    def toggle(self):
        if self.running:
            self.stop()
        else:
            self.start()

    def start(self):
        if self.running:
            return
        key = self.mode.get()
        if key not in self.cfg:
            messagebox.showinfo(
                "UZEX Macro", "Bấm 'Chọn vùng nhận diện' trước."
            )
            return
        self.running = True
        self.lbl_status.config(text="MACRO ĐANG BẬT", fg="#168348")
        self.btn_toggle.config(text="MACRO ĐANG BẬT", bg="#777")
        target = self.turtle_loop if key == "turtle" else self.boss_loop
        threading.Thread(target=self.run_worker, args=(target,), daemon=True).start()

    def run_worker(self, target):
        try:
            target()
        except Exception as error:
            self.running = False
            self.root.after(0, lambda err=error: self.worker_failed(err))

    def worker_failed(self, error):
        self.lbl_status.config(text="Macro gặp lỗi", fg="#b32d3f")
        self.btn_toggle.config(text="BẬT MACRO (F8)", bg="#168348")
        messagebox.showerror("UZEX Macro", f"Macro đã dừng do lỗi:\n{error}")

    def stop(self):
        self.running = False
        if hasattr(self, "lbl_status"):
            self.lbl_status.config(text="MACRO ĐANG TẮT", fg="#b32d3f")
            self.btn_toggle.config(text="BẬT MACRO (F8)", bg="#168348")

    def turtle_loop(self):
        lanes = self.cfg["turtle"]
        base = {}
        active = {lane: False for lane in lanes}
        last = {lane: 0.0 for lane in lanes}
        with mss.mss() as sct:
            while self.running:
                now = time.perf_counter()
                for lane, region in lanes.items():
                    img = grab(sct, region)
                    if lane not in base:
                        base[lane] = img.copy()
                        continue
                    diff = np.abs(img - base[lane]).sum(axis=2) > 90
                    changed = diff.sum()
                    has_note = changed > diff.size * 0.10
                    if has_note:
                        pixels = img[diff]
                        blue, green, red = (
                            pixels[:, 0].mean(),
                            pixels[:, 1].mean(),
                            pixels[:, 2].mean()
                        )
                        is_trap = (
                            red > 165 and red > green * 1.5 and red > blue * 1.5
                        )
                        if (
                            not active[lane] and not is_trap
                            and now - last[lane] >= 0.12
                        ):
                            key = lane.lower()
                            kb.press(key)
                            time.sleep(0.025)
                            kb.release(key)
                            last[lane] = now
                        active[lane] = True
                    else:
                        active[lane] = False
                        base[lane] = (base[lane] * 0.9 + img * 0.1).astype(np.int16)
                time.sleep(0.005)

    def boss_loop(self):
        region = self.cfg["boss"]
        locked, lock_time, last_hit = False, 0.0, 0.0
        previous_x, previous_time = None, 0.0
        with mss.mss() as sct:
            while self.running:
                img = grab(sct, region)
                blue_channel, green_channel, red_channel = (
                    img[..., 0], img[..., 1], img[..., 2]
                )
                height = img.shape[0]
                blue = (
                    (blue_channel > 150) & (blue_channel > red_channel + 80)
                    & (blue_channel > green_channel + 20)
                )
                green = (
                    (green_channel > 90) & (green_channel > red_channel + 40)
                    & (green_channel > blue_channel + 30)
                )
                red = (
                    (red_channel > 140) & (red_channel > green_channel + 60)
                    & (red_channel > blue_channel + 50)
                )

                def columns(mask, fraction):
                    indices = np.where(mask.sum(axis=0) > height * fraction)[0]
                    return (indices.min(), indices.max()) if indices.size else None

                blue_range = columns(blue, 0.5)
                green_range = columns(green, 0.2)
                red_range = columns(red, 0.2)
                now = time.perf_counter()
                if blue_range and green_range:
                    x = (blue_range[0] + blue_range[1]) / 2
                    if previous_x is not None and now > previous_time:
                        x += (x - previous_x) / (now - previous_time) * 0.04
                    previous_x, previous_time = (
                        (blue_range[0] + blue_range[1]) / 2, now
                    )
                    padding = (green_range[1] - green_range[0]) * 0.2
                    in_green = (
                        green_range[0] - padding <= x <= green_range[1] + padding
                    )
                    in_red = (
                        bool(red_range)
                        and red_range[0] - 3 <= x <= red_range[1] + 3
                    )
                    if locked and (not in_green or now - lock_time > 0.6):
                        locked = False
                    if in_green and not in_red and not locked and now - last_hit >= 0.035:
                        ms.click(mouse.Button.left)
                        locked, lock_time, last_hit = True, now, now
                time.sleep(0.004)

    def close(self):
        self.stop()
        if self.hotkeys:
            try:
                self.hotkeys.stop()
            except Exception:
                pass
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    App(window)
    window.mainloop()
