from __future__ import annotations

import os
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from git_preflight import run_git_preflight
from github_publisher import PublishError, PublishOptions, publish_to_github
from main import severity_label, title_label
from workflow import apply_plan, build_preview

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:
    DND_FILES = None
    TkinterDnD = None


class SafePublisherApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("GitHub 安全发布助手")
        self.root.geometry("1280x800")
        self.ctx = None
        self.plan = None
        self.report_paths: tuple[str, str, str] | None = None
        self.busy = False

        self.project_var = tk.StringVar(value="尚未选择项目文件夹")
        self.repo_name_var = tk.StringVar(value="")
        self.github_token_var = tk.StringVar(value="")
        self.auth_mode_var = tk.StringVar(value="gh")
        self.visibility_var = tk.StringVar(value="private")
        self.status_var = tk.StringVar(value="请选择或拖拽一个项目文件夹。扫描预览不会修改任何文件。")

        self.build_ui()
        self.setup_drop()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(3, weight=1)

        header = ttk.Frame(self.root, padding=16)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        ttk.Label(header, text="GitHub 安全发布助手", font=("Microsoft YaHei UI", 18, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Button(header, text="选择文件夹", command=self.choose_folder).grid(row=0, column=2, padx=(12, 0))

        self.drop_label = tk.Label(
            self.root,
            text="把项目文件夹拖到这里，或点击“选择文件夹”\n拖入后只扫描该文件夹内部，预览阶段不会写入文件",
            bg="#eef4ff",
            fg="#22324d",
            height=5,
            relief="ridge",
            bd=1,
            font=("Microsoft YaHei UI", 12),
        )
        self.drop_label.grid(row=1, column=0, sticky="ew", padx=16)

        publish_bar = ttk.Frame(self.root, padding=(16, 10, 16, 0))
        publish_bar.grid(row=2, column=0, sticky="ew")
        publish_bar.columnconfigure(1, weight=1)
        publish_bar.columnconfigure(3, weight=1)
        ttk.Label(publish_bar, text="仓库名：").grid(row=0, column=0, sticky="w")
        ttk.Entry(publish_bar, textvariable=self.repo_name_var, width=32).grid(row=0, column=1, sticky="w")
        ttk.Label(publish_bar, text="GitHub Token：").grid(row=0, column=2, padx=(18, 4), sticky="w")
        ttk.Entry(publish_bar, textvariable=self.github_token_var, width=34, show="*").grid(row=0, column=3, sticky="w")
        ttk.Label(publish_bar, text="认证：").grid(row=0, column=4, padx=(18, 4), sticky="w")
        ttk.Combobox(
            publish_bar,
            textvariable=self.auth_mode_var,
            values=("使用本机 gh 登录记录", "仅使用本次输入 Token"),
            state="readonly",
            width=20,
        ).grid(row=0, column=5, sticky="w")
        self.auth_mode_var.set("使用本机 gh 登录记录")
        ttk.Label(publish_bar, text="可见性：").grid(row=0, column=6, padx=(18, 4))
        ttk.Radiobutton(publish_bar, text="Private", variable=self.visibility_var, value="private").grid(row=0, column=7)
        ttk.Radiobutton(publish_bar, text="Public", variable=self.visibility_var, value="public").grid(row=0, column=8)
        ttk.Button(publish_bar, text="首次上传 GitHub", command=self.publish_first_project).grid(row=0, column=9, padx=(18, 0))
        ttk.Button(publish_bar, text="更新项目到 GitHub", command=self.update_current_project).grid(row=0, column=10, padx=(8, 0))

        body = ttk.Frame(self.root, padding=16)
        body.grid(row=3, column=0, sticky="nsew")
        body.columnconfigure(0, weight=2)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(1, weight=1)

        info = ttk.Frame(body)
        info.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        info.columnconfigure(1, weight=1)
        ttk.Label(info, text="当前项目：").grid(row=0, column=0, sticky="w")
        ttk.Label(info, textvariable=self.project_var).grid(row=0, column=1, sticky="ew")

        controls = ttk.Frame(info)
        controls.grid(row=0, column=2, sticky="e")
        buttons = [
            ("扫描预览", self.scan_preview),
            ("预览模板内容", self.preview_template),
            ("预览 .gitignore", self.preview_gitignore),
            ("预览 README", self.preview_readme),
            ("Git 提交检查", self.git_check),
            ("生成安全模板", self.apply_current_plan),
            ("打开报告", self.open_report),
        ]
        for index, (label, command) in enumerate(buttons):
            ttk.Button(controls, text=label, command=command).grid(row=0, column=index, padx=3)

        left = ttk.Frame(body)
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 12))
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)

        columns = ("severity", "path", "location", "title", "recommendation")
        self.findings = ttk.Treeview(left, columns=columns, show="headings")
        for key, text, width in (
            ("severity", "级别", 70),
            ("path", "文件", 300),
            ("location", "位置", 90),
            ("title", "问题", 170),
            ("recommendation", "建议", 360),
        ):
            self.findings.heading(key, text=text)
            self.findings.column(key, width=width, anchor="center" if key in {"severity", "location"} else "w")
        self.findings.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(left, orient="vertical", command=self.findings.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.findings.configure(yscrollcommand=scrollbar.set)

        right = ttk.Frame(body)
        right.grid(row=1, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        right.rowconfigure(3, weight=1)
        right.rowconfigure(5, weight=1)

        ttk.Label(right, text="识别到的项目模块", font=("Microsoft YaHei UI", 10, "bold")).grid(row=0, column=0, sticky="w")
        self.modules = tk.Listbox(right, height=5)
        self.modules.grid(row=1, column=0, sticky="nsew", pady=(4, 12))

        ttk.Label(right, text="计划生成的模板文件", font=("Microsoft YaHei UI", 10, "bold")).grid(row=2, column=0, sticky="w")
        self.templates = tk.Listbox(right, height=8)
        self.templates.grid(row=3, column=0, sticky="nsew", pady=(4, 12))

        ttk.Label(right, text="计划追加到 .gitignore", font=("Microsoft YaHei UI", 10, "bold")).grid(row=4, column=0, sticky="w")
        self.gitignore = tk.Listbox(right, height=8)
        self.gitignore.grid(row=5, column=0, sticky="nsew", pady=(4, 0))

        footer = ttk.Frame(self.root, padding=(16, 0, 16, 14))
        footer.grid(row=4, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.status_var).grid(row=0, column=0, sticky="w")

    def setup_drop(self) -> None:
        if DND_FILES and hasattr(self.drop_label, "drop_target_register"):
            self.drop_label.drop_target_register(DND_FILES)
            self.drop_label.dnd_bind("<<Drop>>", self.handle_drop)
        else:
            self.drop_label.configure(text=self.drop_label.cget("text") + "\n提示：当前未安装 tkinterdnd2，拖拽不可用，但可以点击选择文件夹。")

    def choose_folder(self) -> None:
        path = filedialog.askdirectory(title="选择要检查的项目文件夹")
        if path:
            self.load_project(path)

    def handle_drop(self, event) -> None:
        raw = event.data.strip()
        path = self.root.tk.splitlist(raw)[0] if raw else ""
        self.load_project(path)

    def load_project(self, path: str) -> None:
        self.project_var.set(path)
        self.repo_name_var.set(Path(path).name)
        self.report_paths = None
        self.scan_preview()

    def scan_preview(self) -> None:
        if self.busy:
            return
        path = self.project_var.get()
        if not path or path == "尚未选择项目文件夹":
            messagebox.showinfo("请选择文件夹", "请先选择或拖入一个项目文件夹。")
            return
        self.set_busy("正在扫描项目，请稍候。预览阶段不会写入文件。")
        threading.Thread(target=self.scan_preview_worker, args=(path,), daemon=True).start()

    def scan_preview_worker(self, path: str) -> None:
        try:
            ctx, plan = build_preview(path)
        except Exception as exc:
            self.root.after(0, lambda error=exc: self.scan_failed(error))
            return
        self.root.after(0, lambda: self.scan_finished(ctx, plan))

    def scan_failed(self, exc: Exception) -> None:
        self.set_idle("扫描失败。")
        messagebox.showerror("扫描失败", str(exc))

    def scan_finished(self, ctx, plan) -> None:
        self.ctx = ctx
        self.plan = plan
        self.set_idle("扫描完成。")
        self.render_plan()

    def render_plan(self) -> None:
        assert self.plan is not None
        self.findings.delete(*self.findings.get_children())
        for box in (self.modules, self.templates, self.gitignore):
            box.delete(0, tk.END)

        for item in self.plan.modules:
            self.modules.insert(tk.END, f"{item.path}：{item.type}（{item.marker}）")
        if not self.plan.modules:
            self.modules.insert(tk.END, "未识别到明确的项目模块")

        for item in self.plan.findings:
            self.findings.insert(
                "",
                tk.END,
                values=(severity_label(item.severity), item.path, location_label(item.line), title_label(item.title), chinese_recommendation(item.recommendation)),
            )
        if not self.plan.findings:
            self.findings.insert("", tk.END, values=("信息", "-", "-", "未发现敏感风险", "仍建议检查生成计划和项目配置。"))

        for item in self.plan.templates_to_create:
            self.templates.insert(tk.END, f"{item.target}  <-  {item.source}")
        if not self.plan.templates_to_create:
            self.templates.insert(tk.END, "没有计划生成模板文件")

        for entry in self.plan.gitignore_entries_to_add:
            self.gitignore.insert(tk.END, entry)
        if not self.plan.gitignore_entries_to_add:
            self.gitignore.insert(tk.END, "没有计划新增规则")

        self.status_var.set(
            f"预览完成：识别 {len(self.plan.modules)} 个模块，扫描 {self.plan.scanned_files} 个文件，"
            f"发现 {len(self.plan.findings)} 个风险，计划生成 {len(self.plan.templates_to_create)} 个模板。此时尚未修改项目。"
        )

    def preview_template(self) -> None:
        if self.plan is None or not self.plan.templates_to_create:
            messagebox.showinfo("没有模板预览", "当前没有计划生成的模板文件。")
            return
        selection = self.templates.curselection()
        index = selection[0] if selection else 0
        if index >= len(self.plan.templates_to_create):
            index = 0
        item = self.plan.templates_to_create[index]
        self.show_text_preview(f"模板预览：{item.target}", f"来源：{item.source}\n目标：{item.target}\n原因：{item.reason}\n\n{item.preview}")

    def preview_gitignore(self) -> None:
        if self.plan is None:
            messagebox.showinfo("没有预览方案", "请先扫描预览。")
            return
        self.show_text_preview(".gitignore 将追加的内容", self.plan.gitignore_preview)

    def preview_readme(self) -> None:
        if self.plan is None:
            messagebox.showinfo("没有预览方案", "请先扫描预览。")
            return
        self.show_text_preview("README.md 将追加的内容", self.plan.readme_preview)

    def git_check(self) -> None:
        if self.ctx is None or self.plan is None:
            messagebox.showinfo("没有预览方案", "请先扫描预览。")
            return
        self.show_text_preview("Git 提交前检查", run_git_preflight(self.ctx, self.plan).to_text())

    def show_text_preview(self, title: str, content: str) -> None:
        window = tk.Toplevel(self.root)
        window.title(title)
        window.geometry("920x640")
        ttk.Label(window, text=title, padding=10).pack(anchor="w")
        text = tk.Text(window, wrap="none")
        text.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        text.insert("1.0", content or "没有可预览内容。")
        text.configure(state="disabled")

    def apply_current_plan(self) -> None:
        if self.busy:
            return
        if self.ctx is None or self.plan is None:
            messagebox.showinfo("没有预览方案", "请先扫描预览，再生成安全模板。")
            return
        ok = messagebox.askyesno(
            "确认生成",
            "即将在当前项目文件夹内生成模板文件，并更新 .gitignore / README。\n\n不会删除任何文件，也不会上传 GitHub。\n\n是否继续？",
        )
        if not ok:
            return
        self.set_busy("正在生成安全模板和报告，请稍候。")
        threading.Thread(target=self.apply_worker, daemon=True).start()

    def apply_worker(self) -> None:
        try:
            result, self.report_paths = apply_plan(self.ctx, self.plan)
        except Exception as exc:
            self.root.after(0, lambda error=exc: self.apply_failed(error))
            return
        self.root.after(0, lambda: self.apply_finished(result, self.report_paths))

    def apply_failed(self, exc: Exception) -> None:
        self.set_idle("生成失败。")
        messagebox.showerror("生成失败", str(exc))

    def apply_finished(self, result, report_paths) -> None:
        self.set_idle("已生成安全模板和报告。请复查后再进入 GitHub 发布流程。")
        messagebox.showinfo("生成完成", f"已生成 {len(result.generated_files)} 个模板文件。\n中文报告：{report_paths[0]}\nHTML 报告：{report_paths[2]}")
        self.scan_preview()

    def publish_first_project(self) -> None:
        self.publish_current_project("first")

    def update_current_project(self) -> None:
        self.publish_current_project("update")

    def publish_current_project(self, publish_mode: str) -> None:
        if self.busy:
            return
        if self.ctx is None or self.plan is None:
            messagebox.showinfo("没有预览方案", "请先扫描预览。")
            return
        repo_name = self.repo_name_var.get().strip()
        visibility = self.visibility_var.get().strip()
        github_token = self.github_token_var.get().strip()
        auth_mode = self.selected_auth_mode()
        if not repo_name:
            messagebox.showinfo("缺少仓库名", "请填写 GitHub 仓库名。")
            return
        if auth_mode == "token" and not github_token:
            messagebox.showinfo("缺少 GitHub Token", "当前认证模式要求输入 GitHub Token。")
            return
        preview = self.publish_confirmation_text(repo_name, visibility, publish_mode)
        title = "确认首次上传 GitHub" if publish_mode == "first" else "确认更新项目到 GitHub"
        ok = messagebox.askyesno(title, preview)
        if not ok:
            return
        action = "首次上传" if publish_mode == "first" else "更新项目"
        self.set_busy(f"正在生成安全模板并{action}到 GitHub，请稍候。")
        threading.Thread(target=self.publish_worker, args=(repo_name, visibility, github_token, auth_mode, publish_mode), daemon=True).start()

    def publish_confirmation_text(self, repo_name: str, visibility: str, publish_mode: str) -> str:
        templates = "\n".join(f"- {item.target} <- {item.source}" for item in self.plan.templates_to_create) or "- 没有计划生成模板文件"
        ignored_sources = sorted({item.source for item in self.plan.templates_to_create}.union(self.plan.sensitive_sources_to_ignore))
        ignored = "\n".join(f"- {item}" for item in ignored_sources) or "- 没有额外敏感源文件"
        return (
            f"仓库名：{repo_name}\n"
            f"可见性：{visibility}\n\n"
            f"认证模式：{self.auth_mode_var.get()}\n\n"
            f"发布模式：{'首次上传：要求远端仓库不存在' if publish_mode == 'first' else '更新项目：要求远端仓库已存在'}\n\n"
            "将先生成安全模板、更新 .gitignore / README，再执行 GitHub 上传。\n\n"
            f"模板文件：\n{templates}\n\n"
            f"真实敏感文件将被忽略：\n{ignored}\n\n"
            "如果 GitHub CLI 未安装、token 无效/未登录，或敏感文件已被 Git 跟踪，流程会停止。是否继续？"
        )

    def selected_auth_mode(self) -> str:
        return "token" if self.auth_mode_var.get() == "仅使用本次输入 Token" else "gh"

    def publish_worker(self, repo_name: str, visibility: str, github_token: str, auth_mode: str, publish_mode: str) -> None:
        try:
            apply_plan(self.ctx, self.plan)
            fresh_ctx, fresh_plan = build_preview(str(self.ctx.root))
            result = publish_to_github(
                fresh_ctx,
                fresh_plan,
                PublishOptions(
                    repo_name=repo_name,
                    visibility=visibility,
                    github_token=github_token,
                    auth_mode=auth_mode,
                    publish_mode=publish_mode,
                ),
            )
        except Exception as exc:
            self.root.after(0, lambda error=exc: self.publish_failed(error))
            return
        self.root.after(0, lambda: self.publish_finished(result))

    def publish_failed(self, exc: Exception) -> None:
        self.set_idle("上传失败。")
        title = "上传失败"
        message = str(exc)
        if isinstance(exc, PublishError):
            title = "安全上传已停止"
        messagebox.showerror(title, message)
        self.scan_preview()

    def publish_finished(self, result) -> None:
        self.set_idle("GitHub 上传完成。")
        url = result.repository_url or "未能从 gh 输出中解析仓库地址"
        messagebox.showinfo("上传完成", f"仓库已创建/更新并推送完成。\n\n{url}\n\n下载后请复制 example/template 文件为真实配置文件，并替换个人敏感信息。")
        self.scan_preview()

    def open_report(self) -> None:
        if self.ctx is None:
            messagebox.showinfo("没有报告", "请先选择项目并生成安全模板。")
            return
        report = self.ctx.safe_path("safe-publish-report.html")
        if not report.exists():
            messagebox.showinfo("没有报告", "还没有生成 HTML 报告。请先点击“生成安全模板”。")
            return
        os.startfile(str(report))

    def set_busy(self, text: str) -> None:
        self.busy = True
        self.status_var.set(text)
        self.root.configure(cursor="watch")

    def set_idle(self, text: str) -> None:
        self.busy = False
        self.status_var.set(text)
        self.root.configure(cursor="")

    def on_close(self) -> None:
        self.github_token_var.set("")
        self.root.destroy()


def chinese_recommendation(text: str) -> str:
    mapping = {
        "Keep the real file local, add it to .gitignore, and provide a safe example/template file when needed.": "真实文件保留在本地，加入 .gitignore；需要运行配置时生成安全模板。",
        "Move the value into a local-only config file and publish only a placeholder example.": "真实值放到本地配置中，公开仓库只保留占位符模板。",
        "Avoid committing large generated assets or data files. Consider Git LFS, Releases, or external storage.": "避免提交大型产物或数据，可考虑 Git LFS、Releases 或外部存储。",
    }
    return mapping.get(text, text)


def location_label(line: int | None) -> str:
    return "文件级" if line is None else f"第 {line} 行"


def main() -> int:
    root_cls = TkinterDnD.Tk if TkinterDnD else tk.Tk
    root = root_cls()
    SafePublisherApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
