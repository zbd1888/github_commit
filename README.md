# Safe GitHub Publisher

Safe GitHub Publisher 是一个本地安全发布准备工具，用来在上传 GitHub 前检查项目目录里的敏感信息，并在用户确认后生成安全模板文件。

它的原则是：

- 只操作用户选择或拖入的项目文件夹内部。
- 预览阶段不写入任何文件。
- 用户确认后才生成模板、更新 `.gitignore` 和 README。
- 不删除用户文件。
- 当前阶段不上传 GitHub。
- 报告中只展示脱敏摘录，避免报告本身泄露密钥。

## 可视化使用

运行：

```powershell
.\scripts\safe-publish-gui.ps1
```

界面会让你选择项目文件夹。第一步只做扫描预览，不会写入任何文件。

常用按钮：

- `扫描预览`：扫描风险、模块、模板生成计划。
- `预览模板内容`：查看将要生成的 example/template 文件内容。
- `预览 .gitignore`：查看将要追加的忽略规则。
- `预览 README`：查看将要追加的本地配置说明。
- `Git 提交检查`：只读检查敏感源文件是否已被 `.gitignore` 忽略、是否已经被 Git 跟踪。
- `生成安全模板`：用户确认后才真正写入模板、`.gitignore`、README 和报告。

如果安装了 `tkinterdnd2`，界面支持拖拽文件夹；未安装时可以点击 `选择文件夹`。

## 命令行使用

只扫描预览，不写入文件：

```powershell
python -B src\main.py "D:\path\to\your-project"
```

只读运行 Git 提交前检查：

```powershell
python -B src\main.py "D:\path\to\your-project" --git-check
```

确认后应用修改：

```powershell
python -B src\main.py "D:\path\to\your-project" --apply
```

也可以把项目文件夹拖到：

```text
scripts\safe-publish.ps1
```

## 当前能力

工具会在目标项目文件夹内：

1. 识别多模块项目，例如 Maven 后端、Node/Vue 前端。
2. 扫描敏感文件名、私钥文件、数据库文件、常见 API Key、数据库连接字符串。
3. 标出风险文件、具体行号和脱敏摘录。
4. 检测大文件风险。
5. 预览将要生成的安全模板，例如 `.env.example`、`application.example.yml`。
6. 预览并追加保守的 `.gitignore` 规则。
7. 预览并追加 README 本地运行说明。
8. 生成中文 Markdown、HTML、JSON 报告。
9. 只读检查 Git 状态，提示敏感源文件是否仍可能被提交。

## 安全边界

每次读写文件前，工具都会把路径解析到用户选择的项目根目录下。路径如果越过项目根目录，会被拒绝。

当前已经支持通过 GitHub CLI 创建仓库、commit 和 push。上传前仍会先执行安全模板生成与提交前检查。

## GitHub 安全上传

第一版上传功能依赖 GitHub CLI。使用前请先安装 `gh`，并在终端执行：

```powershell
gh auth login
```

发布演练，不写入 GitHub：

```powershell
python -B src\main.py "D:\path\to\your-project" --dry-run-publish --visibility private
```

安全上传到 GitHub：

```powershell
python -B src\main.py "D:\path\to\your-project" --publish --visibility private
```

也可以指定仓库名：

```powershell
python -B src\main.py "D:\path\to\your-project" --publish --repo-name my-safe-project --visibility private
```

PowerShell 包装脚本：

```powershell
.\scripts\safe-publish-to-github.ps1 "D:\path\to\your-project" -Visibility private
```

上传流程会先生成安全模板、更新 `.gitignore` 和 README，再检查 Git 状态。若发现真实敏感文件已经被 Git 跟踪，工具会停止发布，并提示你人工处理；它不会自动删除文件、不会递归删除目录，也不会自动清理 Git 历史。
<!-- safe-github-publisher:setup -->
## Local Setup

This repository does not include real secrets or local-only credentials.

### Install
- Install this project's dependencies according to its package or framework documentation.

### Configure
- Create any required local config files from the examples in this repository.

Never commit real API keys, passwords, private keys, database files, or local session files.
