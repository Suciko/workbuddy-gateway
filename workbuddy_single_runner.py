"""Visible one-number WorkBuddy runner for this Windows machine."""

from __future__ import annotations

import json
import os
import queue
import threading
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

import upsert_channel

from workbuddy_runner.importer import AccountImporter
from workbuddy_runner.inspector import LocalAccountInspector
from workbuddy_runner.jiemaxiong import JiemaxiongClient
from workbuddy_runner.oauth import ConfirmationGate, PlaywrightOAuthDriver, validate_oauth_url
from workbuddy_runner.quota import get_available_credits
from workbuddy_runner.runner import SingleAccountRunner
from workbuddy_runner.secure_store import SecretStore, WindowsDpapi
from workbuddy_runner.server import ServerCredentialUploader
from workbuddy_runner.stats import FailureStats


WORKSPACE = Path(__file__).resolve().parent
APP_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "WorkBuddySingleRunner"
SETTINGS_PATH = APP_DIR / "settings.json"


class Application:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("WorkBuddy 单号试跑")
        self.root.resizable(False, False)
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.gate: ConfirmationGate | None = None
        self.running = False
        self.dpapi = WindowsDpapi()
        self.card_store = SecretStore(APP_DIR / "receiver-card.dpapi", self.dpapi.protect, self.dpapi.unprotect)
        self.server_store = SecretStore(APP_DIR / "server-key.dpapi", self.dpapi.protect, self.dpapi.unprotect)
        self._build()
        self._load_settings()
        self._create_desktop_shortcut()
        self.root.after(100, self._drain_events)

    def _build(self):
        outer = ttk.Frame(self.root, padding=16)
        outer.grid()
        self.card_var = tk.StringVar()
        # 默认填本机地址，由使用者自行改成自己的服务器；
        # 不要把具体服务器地址硬编码进公开仓库。
        self.server_url_var = tk.StringVar(
            value=os.environ.get("WORKBUDDY_SERVER_URL", "http://127.0.0.1:8001")
        )
        self.server_key_var = tk.StringVar()
        self.card_type_var = tk.StringVar(value="虚拟卡 (低价格, 高号量)")
        self.oauth_var = tk.StringVar()
        self.status_var = tk.StringVar(value="准备就绪：先在 WorkBuddy 点击登录，再粘贴 OAuth 链接。")
        self.stats_var = tk.StringVar()

        self._field(outer, 0, "接码熊卡密", self.card_var, show="•")
        self._field(outer, 1, "服务器地址", self.server_url_var)
        self._field(outer, 2, "服务器访问密钥", self.server_key_var, show="•")

        ttk.Label(outer, text="卡片类型").grid(row=3, column=0, sticky="w", pady=4)
        self.card_type_combo = ttk.Combobox(
            outer,
            textvariable=self.card_type_var,
            values=["虚拟卡 (低价格, 高号量)", "实体卡 (高价格, 高成功率)"],
            state="readonly",
            width=32
        )
        self.card_type_combo.grid(row=3, column=1, sticky="w", pady=4)

        self._field(outer, 4, "WorkBuddy OAuth 链接", self.oauth_var, width=58)
        ttk.Label(outer, text="不会读取浏览器 Cookie；链接必须由你在 WorkBuddy 本机登录页发起。", foreground="#555").grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(2, 10)
        )
        buttons = ttk.Frame(outer)
        buttons.grid(row=6, column=0, columnspan=2, sticky="w")
        self.save_button = ttk.Button(buttons, text="保存本机设置", command=self._save_settings)
        self.save_button.grid(row=0, column=0, padx=(0, 8))
        self.start_button = ttk.Button(buttons, text="开始试跑", command=self._start)
        self.start_button.grid(row=0, column=1, padx=(0, 8))
        self.confirm_button = ttk.Button(buttons, text="确认最终登录", command=self._confirm, state="disabled")
        self.confirm_button.grid(row=0, column=2)
        ttk.Separator(outer).grid(row=7, column=0, columnspan=2, sticky="ew", pady=12)
        ttk.Label(outer, textvariable=self.status_var, wraplength=520).grid(row=8, column=0, columnspan=2, sticky="w")
        ttk.Label(outer, textvariable=self.stats_var, foreground="#555", wraplength=520).grid(row=9, column=0, columnspan=2, sticky="w", pady=(6, 0))

    @staticmethod
    def _field(parent, row, label, variable, show=None, width=34):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=4)
        ttk.Entry(parent, textvariable=variable, width=width, show=show).grid(row=row, column=1, sticky="w", pady=4)

    def _load_settings(self):
        try:
            self.card_var.set(self.card_store.load() or "")
            self.server_key_var.set(self.server_store.load() or "")
            settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            self.server_url_var.set(settings.get("server_url") or self.server_url_var.get())
            self.card_type_var.set(settings.get("card_type") or self.card_type_var.get())
        except (OSError, ValueError):
            pass
        self._refresh_stats()

    def _create_desktop_shortcut(self):
        try:
            vbs_path = WORKSPACE / "start_workbuddy_single_runner.vbs"
            vbs_str = str(vbs_path.resolve())
            workspace_str = str(WORKSPACE.resolve())
            # 使用 PowerShell 脚本原生动态查询真实的 Desktop 特殊文件夹路径（处理非C盘目录重定向）
            ps_script = f'''
$Desktop = [System.Environment]::GetFolderPath([System.Environment+SpecialFolder]::Desktop)
$ShortcutPath = Join-Path $Desktop "WorkBuddy单号试跑.lnk"
if (-not (Test-Path $ShortcutPath)) {{
    $WshShell = New-Object -ComObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = "wscript.exe"
    $Shortcut.Arguments = '"{vbs_str}"'
    $Shortcut.WorkingDirectory = "{workspace_str}"
    $Shortcut.Save()
}}
'''
            import subprocess
            subprocess.run(["powershell", "-Command", ps_script], capture_output=True, check=True)
        except Exception:
            pass

    def _save_settings(self):
        card = self.card_var.get().strip()
        server_key = self.server_key_var.get().strip()
        server_url = self.server_url_var.get().strip().rstrip("/")
        card_type = self.card_type_var.get()
        if not card or not server_key or not server_url:
            messagebox.showerror("缺少设置", "请填写接码熊卡密、服务器地址和服务器访问密钥。")
            return False
        self.card_store.save(card)
        self.server_store.save(server_key)
        APP_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(json.dumps({"server_url": server_url, "card_type": card_type}, ensure_ascii=False), encoding="utf-8")
        self.status_var.set("设置已用 Windows 本机加密保存。")
        return True

    def _start(self):
        if self.running:
            return
        if not self._save_settings():
            return
        try:
            oauth_url = validate_oauth_url(self.oauth_var.get())
        except ValueError as exc:
            messagebox.showerror("OAuth 链接无效", str(exc))
            return

        # 在主线程安全读取配置，避免后台线程直接访问 StringVar 组件
        card = self.card_store.load() or ""
        server_url = self.server_url_var.get().strip().rstrip("/")
        server_key = self.server_store.load() or ""
        phone_type = 2 if "实体卡" in self.card_type_var.get() else 1

        self.running = True
        self.gate = ConfirmationGate()
        self.start_button.configure(state="disabled")
        self.save_button.configure(state="disabled")
        self.confirm_button.configure(state="disabled")
        self.status_var.set("正在打开 WorkBuddy 登录页并按默认条件取号…")
        threading.Thread(
            target=self._run,
            args=(oauth_url, card, server_url, server_key, phone_type),
            daemon=True
        ).start()

    def _run(self, oauth_url: str, card: str, server_url: str, server_key: str, phone_type: int):
        driver = None
        try:
            provider = JiemaxiongClient(card, phone_type=phone_type)
            driver = PlaywrightOAuthDriver(oauth_url, self.gate)
            importer = AccountImporter(
                workspace=WORKSPACE,
                channel_writer=upsert_channel.upsert,
                credit_lookup=get_available_credits,
                uploader=ServerCredentialUploader(server_url, server_key),
                restart=lambda: None,
            )
            stats = FailureStats(APP_DIR / "failure-stats.jsonl")
            runner = SingleAccountRunner(provider, driver, LocalAccountInspector(attempts=150), importer, on_stage=self._stage, stats=stats)
            driver.open()
            result = runner.run()
            if result.failure:
                try:
                    driver.save_screenshot(str(APP_DIR / "failure_screenshot.png"))
                except Exception:
                    pass
            self.events.put(("done", result))
        except Exception as exc:
            if driver is not None:
                try:
                    driver.save_screenshot(str(APP_DIR / "failure_screenshot.png"))
                except Exception:
                    pass
            self.events.put(("error", str(exc)))
        finally:
            if driver is not None:
                driver.close()

    def _stage(self, stage, detail=""):
        self.events.put(("stage", (stage.value, detail)))

    def _show_sms_alert(self, phone: str, code: str):
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            self.root.bell()

        alert = tk.Toplevel(self.root)
        alert.title("🎉 收到验证码！")
        alert.attributes("-topmost", True)
        alert.grab_set()
        alert.resizable(False, False)

        frame = ttk.Frame(alert, padding=20)
        frame.pack()

        title_label = ttk.Label(frame, text="已成功获取验证码！", font=("Arial", 16, "bold"), foreground="green")
        title_label.pack(pady=(0, 15))

        inst_label = ttk.Label(
            frame,
            text="请立即在您的默认浏览器（如 Edge）或 WorkBuddy 网页中输入以下内容登录：",
            wraplength=380,
            justify="center"
        )
        inst_label.pack(pady=(0, 15))

        phone_frame = ttk.Frame(frame)
        phone_frame.pack(fill="x", pady=5)
        ttk.Label(phone_frame, text="手机号：", font=("Arial", 12)).pack(side="left")

        phone_entry = ttk.Entry(phone_frame, font=("Arial", 14, "bold"), width=15)
        phone_entry.insert(0, phone)
        phone_entry.configure(state="readonly")
        phone_entry.pack(side="left", padx=5)

        def copy_phone():
            self.root.clipboard_clear()
            self.root.clipboard_append(phone)
            messagebox.showinfo("复制成功", "手机号已复制到剪贴板！", parent=alert)

        ttk.Button(phone_frame, text="复制号码", command=copy_phone).pack(side="left")

        code_frame = ttk.Frame(frame)
        code_frame.pack(fill="x", pady=5)
        ttk.Label(code_frame, text="验证码：", font=("Arial", 12)).pack(side="left")

        code_entry = ttk.Entry(code_frame, font=("Arial", 14, "bold"), width=15, foreground="red")
        code_entry.insert(0, code)
        code_entry.configure(state="readonly")
        code_entry.pack(side="left", padx=5)

        def copy_code():
            self.root.clipboard_clear()
            self.root.clipboard_append(code)
            messagebox.showinfo("复制成功", "验证码已复制到剪贴板！", parent=alert)

        ttk.Button(code_frame, text="复制验证码", command=copy_code).pack(side="left")

        ttk.Button(frame, text="我已手动填入，关闭提示", command=alert.destroy).pack(pady=(20, 0))

    def _confirm(self):
        if self.gate is not None:
            self.gate.confirm()
            self.confirm_button.configure(state="disabled")
            self.status_var.set("已确认，正在等待 WorkBuddy 写入本机登录信息。")

    def _drain_events(self):
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "stage":
                stage_val, detail = value
                if stage_val == "submitting_sms":
                    try:
                        phone, code = detail.split(":")
                        self._show_sms_alert(phone, code)
                        self.status_var.set(f"验证码已获取：{code}。请在默认浏览器/客户端中填入。")
                    except Exception:
                        self.status_var.set("验证码已填入。请在默认浏览器/客户端中填入。")
                else:
                    msg = "当前步骤：" + stage_val
                    if detail:
                        msg += f" {detail}"
                    self.status_var.set(msg)
            elif kind == "done":
                self.running = False
                self.start_button.configure(state="normal")
                self.save_button.configure(state="normal")
                if value.failure:
                    msg = f"本次未导入：{value.failure.value}"
                    if value.detail:
                        msg += f" ({value.detail})"
                    self.status_var.set(msg)
                else:
                    self.status_var.set("完成：账号已验额、备份并同步到服务器。")
                self._refresh_stats()
            elif kind == "error":
                self.running = False
                self.start_button.configure(state="normal")
                self.save_button.configure(state="normal")
                self.status_var.set("运行失败：" + str(value))
                self._refresh_stats()
        self.root.after(100, self._drain_events)

    def _refresh_stats(self):
        summary = FailureStats(APP_DIR / "failure-stats.jsonl").summary()
        if summary["total"]:
            details = "、".join(f"{code}: {count}" for code, count in sorted(summary["codes"].items()))
            self.stats_var.set(f"本机失败统计（不含完整手机号）：{summary['total']} 次；{details}")
        else:
            self.stats_var.set("本机失败统计：暂时没有失败记录。")


if __name__ == "__main__":
    root = tk.Tk()
    Application(root)
    root.mainloop()
