import sys
import os
import re
import subprocess
import threading
import urllib.request
import winsound
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import ttkbootstrap as tb
from ttkbootstrap.constants import *

# ---------------- Console-less Safety ----------------
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# ---------------- Constants & Paths ----------------
YTDLP_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent
    FFMPEG_PATH = Path(sys._MEIPASS) / "ffmpeg.exe"
else:
    BASE_DIR = Path(__file__).parent
    FFMPEG_PATH = BASE_DIR / "ffmpeg.exe"

YTDLP_PATH = BASE_DIR / "yt-dlp.exe"
DOWNLOAD_DIR = BASE_DIR / "download"
DOWNLOAD_DIR.mkdir(exist_ok=True)

# ---------------- App ----------------
app = tb.Window(
    title="YouTube Audio Downloader",
    themename="darkly",
    size=(620, 380),
    resizable=(False, False)
)

# ---------------- UI helpers ----------------
def set_dl_progress(v): dl_bar["value"] = v
def set_cv_progress(v): cv_bar["value"] = v
def start_cv_anim(): cv_bar.start(10)
def stop_cv_anim(): cv_bar.stop()
def set_percent(t): percent_label.config(text=t)
def set_speed(t): speed_label.config(text=f"速度: {t}")
def set_status(t): status_label.config(text=t)
def set_btn_state(state): download_btn.config(state=state)

# ---------------- yt-dlp Auto Setup / Update ----------------
def ensure_ytdlp():
    """起動時に yt-dlp.exe の存在確認・自動ダウンロード・自動更新を行う"""
    def worker():
        try:
            if not YTDLP_PATH.exists():
                app.after(0, set_status, "yt-dlp.exe を初回ダウンロード中…")
                tmp_path = YTDLP_PATH.with_suffix(".exe.tmp")
                req = urllib.request.Request(
                    YTDLP_URL,
                    headers={"User-Agent": "Mozilla/5.0"}
                )
                with urllib.request.urlopen(req, timeout=30) as res, open(tmp_path, "wb") as f:
                    total = int(res.headers.get("Content-Length", 0))
                    downloaded = 0
                    while True:
                        chunk = res.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = downloaded / total * 100
                            app.after(0, set_dl_progress, pct)
                            app.after(0, set_percent, f"{pct:.1f} %")
                tmp_path.replace(YTDLP_PATH)
                app.after(0, set_dl_progress, 0)
                app.after(0, set_percent, "0 %")
                app.after(0, set_status, "準備完了（yt-dlp を取得しました）")
            else:
                app.after(0, set_status, "yt-dlp.exe の更新を確認中…")
                subprocess.run(
                    [str(YTDLP_PATH), "-U"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW,
                    timeout=30
                )
                app.after(0, set_status, "準備完了")

            app.after(0, set_btn_state, NORMAL)

        except Exception as e:
            err_msg = f"yt-dlp.exe の準備に失敗しました:\n{e}"
            app.after(0, set_status, "準備エラー")
            app.after(0, lambda: messagebox.showerror("エラー", err_msg))
            if YTDLP_PATH.exists():
                app.after(0, set_btn_state, NORMAL)

    threading.Thread(target=worker, daemon=True).start()

# ---------------- Download & Convert Logic ----------------
def download_audio():
    url = url_entry.get().strip()
    if not url:
        messagebox.showerror("エラー", "YouTubeのURLを入力してください")
        return

    if not YTDLP_PATH.exists():
        messagebox.showerror("エラー", "yt-dlp.exe が見つかりません。アプリを再起動してください。")
        return

    fmt = format_var.get()
    set_btn_state(DISABLED)
    set_dl_progress(0)
    stop_cv_anim()
    set_cv_progress(0)
    set_percent("0 %")
    set_speed("-- MB/s")
    set_status("動画情報を取得中…")

    def task():
        try:
            cmd = [
                str(YTDLP_PATH),
                "-f", "bestaudio/best",
                "-x",
                "--audio-format", fmt,
                "-o", str(DOWNLOAD_DIR / "%(playlist_index|)s%(title)s.%(ext)s"),
                "--newline",
                "--no-color",
                "--progress-template", "DL_PROGRESS|%(progress._percent_str)s|%(progress._speed_str)s",
                url,
            ]

            # ffmpeg.exe が存在すれば場所を明示指定
            if FFMPEG_PATH.exists():
                cmd.extend(["--ffmpeg-location", str(FFMPEG_PATH)])

            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW
            )

            error_lines = []
            current_item = ""

            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue

                # プレイリストの現在位置
                m_item = re.search(r"Downloading item (\d+) of (\d+)", line)
                if m_item:
                    current_item = f"({m_item.group(1)}/{m_item.group(2)}) "
                    app.after(0, set_dl_progress, 0)
                    app.after(0, stop_cv_anim)
                    app.after(0, set_cv_progress, 0)
                    app.after(0, set_status, f"{current_item}ダウンロード中…")
                    continue

                # ダウンロード進捗
                if line.startswith("DL_PROGRESS|"):
                    parts = line.split("|")
                    if len(parts) >= 3:
                        pct_str = parts[1].strip().replace("%", "")
                        spd_str = parts[2].strip()
                        try:
                            pct = float(pct_str)
                            app.after(0, set_dl_progress, pct)
                            app.after(0, set_percent, f"{pct:.1f} %")
                        except ValueError:
                            pass
                        if spd_str and spd_str != "N/A":
                            app.after(0, set_speed, spd_str)
                        app.after(0, set_status, f"{current_item}ダウンロード中…")
                    continue

                # ffmpeg による変換フェーズ
                if "[ExtractAudio]" in line or "[Fixup" in line:
                    app.after(0, set_dl_progress, 100)
                    app.after(0, start_cv_anim)
                    app.after(0, set_status, f"{current_item}{fmt} へ変換中…")
                    continue

                # エラー行を保持
                if "ERROR:" in line:
                    error_lines.append(line)

            ret = proc.wait()

            app.after(0, stop_cv_anim)
            if ret == 0:
                app.after(0, set_dl_progress, 100)
                app.after(0, set_cv_progress, 100)
                app.after(0, set_percent, "100 %")
                app.after(0, set_status, "完了")
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            else:
                err_msg = "\n".join(error_lines[-3:]) if error_lines else f"終了コード: {ret}"
                app.after(0, set_status, "エラーが発生しました")
                app.after(0, lambda: messagebox.showerror("ダウンロードエラー", err_msg))

        except Exception as e:
            err_msg = str(e)
            app.after(0, stop_cv_anim)
            app.after(0, set_status, "エラーが発生しました")
            app.after(0, lambda: messagebox.showerror("エラー", err_msg))
        finally:
            app.after(0, set_btn_state, NORMAL)

    threading.Thread(target=task, daemon=True).start()

# ---------------- Dynamic UI update ----------------
def update_texts(*_):
    fmt = format_var.get()
    download_btn.config(text=f"{fmt}でダウンロード")
    convert_label.config(text=f"音声 → {fmt} へ変換")

# ---------------- UI ----------------
tb.Label(app, text="YouTube URL をペースト", font=("Segoe UI", 12, "bold")).pack(pady=(8, 4))

url_entry = tb.Entry(app, width=65)
url_entry.pack(pady=(0, 8))

format_var = tk.StringVar(value="m4a")

seg = tb.Frame(app)
seg.pack(pady=(0, 10))

for f in ["m4a", "mp3", "ogg", "wav"]:
    tb.Radiobutton(
        seg,
        text=f.upper(),
        variable=format_var,
        value=f,
        bootstyle="toolbutton",
        padding=(14, 6)
    ).pack(side=LEFT, padx=4)

format_var.trace_add("write", update_texts)

download_btn = tb.Button(
    app,
    text="m4aでダウンロード",
    bootstyle="success-outline",
    width=32,
    command=download_audio,
    state=DISABLED  # yt-dlp の準備が終わるまで無効化
)
download_btn.pack(pady=(0, 10))

percent_label = tb.Label(app, text="0 %", font=("Segoe UI", 18, "bold"))
percent_label.pack()

speed_label = tb.Label(app, text="速度: -- MB/s", font=("Segoe UI", 11, "bold"))
speed_label.pack()

status_label = tb.Label(app, text="起動中…", font=("Segoe UI", 11, "bold"))
status_label.pack(pady=(2, 6))

# ---- ダウンロード ----
tb.Label(
    app,
    text="ダウンロード進捗",
    font=("Segoe UI", 11, "bold")
).pack(anchor="w", padx=16, pady=(4, 2))

dl_bar = tb.Progressbar(app, length=560, bootstyle="info-striped")
dl_bar.pack(pady=(0, 6))

# ---- 変換 ----
convert_label = tb.Label(
    app,
    text="音声 → m4a へ変換",
    font=("Segoe UI", 11, "bold")
)
convert_label.pack(anchor="w", padx=16, pady=(4, 2))

cv_bar = tb.Progressbar(
    app,
    length=560,
    bootstyle="warning-striped",
    mode="indeterminate"
)
cv_bar.pack(pady=(0, 6))

# 起動直後に yt-dlp.exe の準備を開始
app.after(100, ensure_ytdlp)

app.mainloop()
