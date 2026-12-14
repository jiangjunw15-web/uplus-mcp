# MCP 客户端接入配置

本服务以 stdio 方式运行，兼容所有支持 Model Context Protocol 的桌面客户端。首次使用前先完成「安装依赖 → 启动附加浏览器并登录 → 配置客户端」三步；分步剧本见仓库根目录 [`rename.md`](../rename.md)。

> 下文 `<安装目录>` 指包含 `pyproject.toml` 的项目根目录绝对路径。Windows JSON 配置里反斜杠要写成 `\\`。

## 0. 一键注册（推荐先做这一步）

包只装在项目虚拟环境里（`pip install -e .`），而**客户端的 MCP 配置里默认没有
`uplus` 条目**——这就是「MCP 未注册、只能用本地 CLI」的由来：服务端本身能正常
握手，但没有任何客户端知道要启动它。

先跑一次注册脚本，它会把正确的 `mcpServers.uplus` 写进本机已装的客户端：

```powershell
# Windows
python scripts\register_mcp.py
```

```bash
# macOS / Linux
python3 scripts/register_mcp.py
```

常用参数：

| 参数 | 作用 |
| --- | --- |
| （无） | 注册全部检测到的客户端：Claude Desktop、Cursor、Claude Code |
| `--dry-run` | 只打印将要写入的内容，不修改任何文件 |
| `--client claude-desktop` | 只注册 Claude Desktop（可选值还有 `cursor`、`claude-code`） |
| `--use-console-script` | 优先使用 `uplus-mcp` 控制台入口（需要 venv 在 PATH 或已激活） |

脚本会：按**绝对路径**定位虚拟环境解释器（找不到就如实报告）、设置 `cwd` 与
`UPLUS_CONFIG`、**保留你已有的每一个配置项**、遇到解析不了的 JSON 只跳过不覆盖，
并且可以重复执行（结果一致）。

写完**重启对应客户端**，工具列表里就会出现 `uplus_*` / `browse_*`。

验证是否真的注册成功：

```bash
python scripts/register_mcp.py --dry-run
```

若某个客户端显示「已是最新」，说明配置已经在位；重启客户端即可。

## 0.1 准备工作

**从 GitHub Release 附件 wheel 安装（推荐，无需克隆源码）：**

打开仓库 [Releases 页面](https://github.com/jiangjunw15-web/uplus-mcp/releases)，下载最新版本附带的 `uplus_mcp-<版本>-py3-none-any.whl`，然后：

```bash
pip install <下载路径>/uplus_mcp-0.5.0-py3-none-any.whl
```

安装后直接使用 `uplus-mcp` 控制台入口即可，可跳到下方对应客户端章节。

**源码安装（开发或最新未发布代码）：**

**Windows PowerShell：**

```powershell
cd <安装目录>
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
```

**macOS / Linux：**

```bash
cd <安装目录>
python3 -m venv .venv
.venv/bin/python -m pip install -e .
```

复制个人配置（gitignored，不会进入仓库）。示例配置随包发布，位于 `uplus_mcp/courses.example.json`：

**Windows（源码安装）：**

```powershell
Copy-Item src\uplus_mcp\courses.example.json config\courses.json
```

**macOS / Linux（源码安装）：**

```bash
cp src/uplus_mcp/courses.example.json config/courses.json
```

**从 wheel 安装：**示例文件在已安装的包目录内，可用
`python -c "import pathlib,uplus_mcp;print(pathlib.Path(uplus_mcp.__file__).parent/'courses.example.json')"` 定位。

### 登录（三窗口问答，不预设方式，调用 `uplus_login` 后按顺序问）

- **窗口一：谁登录**（返回 `stage="owner"`）：自己登录 / 代别人登录。
- **窗口二：怎么登**（返回 `stage="method"`）：学号·工号登录 / 短信验证码登录 / 手机号·账号密码登录。
- **窗口三：填信息**（返回 `stage="credentials"`）：学号·工号方式要学校、账号、密码；手机号·账号密码方式只要账号与密码。结果里会标出仍缺哪几项，字段不齐时工具不提交。
- 信息给全后，学号·工号与手机号密码两种方式由工具自动填表、提交并校验会话；短信验证码方式只把浏览器停在短信页签（`stage="manual_sms"`），手机号与验证码由用户本人填写。
- 凭据仅用于当次调用，不写入配置、报告或日志，也不会在工具结果里回显。

调试端口未监听时，先调用 `browse_launch_edge`：它复制专用 profile 副本并带 9333 端口启动浏览器（备选 9222），登录态随 profile 保留。该工具名为兼容历史版本保留，实际按配置启动 Edge 或 Chrome。

## 1. 工具清单

### U+ 业务工具

| 工具 | 作用 |
| --- | --- |
| `uplus_login` | 三窗口问答登录：谁登录 → 登录方式 → 登录信息；学号·工号与手机号密码自动填表提交，短信验证码交用户本人 |
| `uplus_check_login` | 检查登录态是否有效 |
| `uplus_list_courses` | 列出账号下当前学期课程（已截止课程默认跳过） |
| `uplus_list_homeworks` | 列出课程作业与状态；`refresh_page_state=true` 时打开页面复核按钮文案 |
| `uplus_list_experiments` | 列出课程实验，返回 `exp_id` / `stu_exp_id` 与已提交 / 未提交 / 状态未知三态 |
| `uplus_read_experiment_detail` | 只读实验详情：要求、提交物、截止时间与已提交文件 |
| `uplus_download_experiment_materials` | 下载实验附件，并在课程「资料」（含子文件夹）中找并下载「实验报告模板」（只读） |

> 实验部分**只做检索与查看**：服务端读取实验列表、详情并下载要求/模板；实验报告的填写、上传与提交由本人完成。
| `uplus_inspect_homework` | 读取作业状态与题目审题包，供客户端模型作答 |
| `uplus_answer_homework` | 按 `{question_id: answer}` 填写客观题；题目未答完或出错时自动暂缓提交，`force_submit=true` 可人工强制提交 |
| `uplus_repair_homework` | 对已提交待批改的作业执行「撤回 → 补齐漏答/漏选 → 重新提交」；撤回前必须备齐所有已知缺口答案，已出分作业拒绝撤回 |
| `uplus_upload_attachment` | 上传附件到指定作业 |
| `uplus_patrol` | 全量巡检并生成 Markdown 报告；默认核查已提交作业的漏答/多选漏选，返回待答审题包、补交清单与待接管清单 |
| `uplus_close` | 关闭本进程浏览器会话 |

### 通用浏览器工具（`browse_*`）

单步工具：`browse_launch_edge`（兼容名，启动 Edge/Chrome）、`browse_open`、`browse_snapshot`、`browse_get_text`、`browse_click`、`browse_fill`、`browse_type`、`browse_press`、`browse_scroll`、`browse_select_option`、`browse_upload`、`browse_screenshot`、`browse_eval_js`、`browse_wait_for`、`browse_tabs`、`browse_switch_tab`、`browse_back`。

`browse_act_batch`：一次提交一小段串行动作（点击、填表、按键、悬停、滚动、等待、提取、导航、后退），失败或发生导航即停，返回 completed / remaining / failure / navigated 回执；`observe="summary"` 跳过动作后的快照回读；密码框取值一律不回显。

## 2. Claude Desktop

配置文件位置：

- Windows：`%APPDATA%\Claude\claude_desktop_config.json`
- macOS：`~/Library/Application Support/Claude/claude_desktop_config.json`
- Linux：`~/.config/Claude/claude_desktop_config.json`

**Windows：**

```json
{
  "mcpServers": {
    "uplus": {
      "command": "<安装目录>\\.venv\\Scripts\\python.exe",
      "args": ["-m", "uplus_mcp.server"],
      "cwd": "<安装目录>",
      "env": { "UPLUS_CONFIG": "config/courses.json" }
    }
  }
}
```

**macOS / Linux：**

```json
{
  "mcpServers": {
    "uplus": {
      "command": "<安装目录>/.venv/bin/python",
      "args": ["-m", "uplus_mcp.server"],
      "cwd": "<安装目录>",
      "env": { "UPLUS_CONFIG": "config/courses.json" }
    }
  }
}
```

已通过 Release wheel 或 editable 源码安装后，也可直接调用控制台入口：

```json
{
  "mcpServers": {
    "uplus": {
      "command": "uplus-mcp",
      "cwd": "<安装目录>",
      "env": { "UPLUS_CONFIG": "config/courses.json" }
    }
  }
}
```

重启 Claude Desktop 后，在对话中让它「巡检 U+ 未完成作业」即可触发 `uplus_patrol`。

## 3. Cursor / VS Code（MCP 插件）

`.cursor/mcp.json`（Cursor）或 VS Code MCP 配置：

**Windows：**

```json
{
  "mcpServers": {
    "uplus": {
      "command": "<安装目录>\\.venv\\Scripts\\python.exe",
      "args": ["-m", "uplus_mcp.server"],
      "cwd": "<安装目录>",
      "env": { "UPLUS_CONFIG": "config/courses.json" }
    }
  }
}
```

**macOS / Linux：**

```json
{
  "mcpServers": {
    "uplus": {
      "command": "<安装目录>/.venv/bin/python",
      "args": ["-m", "uplus_mcp.server"],
      "cwd": "<安装目录>",
      "env": { "UPLUS_CONFIG": "config/courses.json" }
    }
  }
}
```

## 4. 其他 MCP 兼容客户端

按 stdio 方式注册同一命令即可：

- `command`：虚拟环境解释器绝对路径，或安装后的 `uplus-mcp` 入口。
  - Windows：`<安装目录>\.venv\Scripts\python.exe`
  - macOS / Linux：`<安装目录>/.venv/bin/python`
- `args`：`["-m", "uplus_mcp.server"]`（安装后也可直接调用入口 `uplus-mcp`）。
- `cwd`：`<安装目录>`。
- `env.UPLUS_CONFIG`：可选，指向个人课程配置文件。

### 4.1 豆包（Doubao 桌面端）

豆包桌面端不读本地 `mcp.json`，连接器在客户端界面里登记，配置随账号保存。
入口二选一：

- 左侧「插件 · 技能」→ 右上角「添加」→「新建自定义连接器」；
- 左下角「设置」→「插件 · 技能 · 连接器」→「连接器」标签 →「添加」。

在弹窗里按下表填写（传输类型选 **STDIO**）：

| 字段 | 填写内容 |
| --- | --- |
| 服务器名称 | `uplus` |
| 命令 | `<安装目录>\.venv\Scripts\python.exe`（Windows）；本机示例 `D:\u+小助手\.venv\Scripts\python.exe` |
| 参数（每行一个） | 第一行 `-m`；第二行 `uplus_mcp.server` |
| 环境变量（可选） | 名称 `UPLUS_CONFIG`，值 `config/courses.json` |

保存后在「连接器」→「个人」下确认 `uplus` 开关为开启状态。新登记的工具只在
客户端启动时加载，**重启豆包后在新对话里**才会出现 `uplus_*` / `browse_*`；
当前已打开的对话不会热更新。

## 5. 定时巡检（不依赖 MCP 对话）

CLI 只巡检、出报告、导出待答审题包，**不会自动提交作业**；自动提交由 MCP 会话在模型给出答案后执行。

**Windows：**

```powershell
cd <安装目录>
.venv\Scripts\python.exe -m uplus_mcp.daily_patrol
```

**macOS / Linux：**

```bash
cd <安装目录>
.venv/bin/python -m uplus_mcp.daily_patrol
```

### 接入系统定时任务

- **Windows 任务计划程序**：创建基本任务，触发器「每天」`21:30`；操作「启动程序」，程序为 `.venv\Scripts\python.exe`，参数 `-m uplus_mcp.daily_patrol`，起始于 `<安装目录>`。
- **Linux cron**：`crontab -e` 加入一行（按实际路径替换）：
  ```cron
  30 21 * * * cd <安装目录> && .venv/bin/python -m uplus_mcp.daily_patrol
  ```
- **macOS launchd**：在 `~/Library/LaunchAgents` 下写 `Label`、`ProgramArguments`、`StartCalendarInterval`（Hour 21、Minute 30）的 plist 后 `launchctl load`。

登录态过期时退出码为 `2`，可在脚本外层记录告警；运行时故障退出码为 `1`。

## 6. 常见问题

**Q: 客户端工具列表里没有 `uplus_*` / `browse_*`（MCP 未注册）？**
A: 客户端配置里没有 `uplus` 条目。先跑 `python scripts/register_mcp.py`
（见「0. 一键注册」），**然后重启客户端**——新工具只在启动时加载。若仍不出现：
用 `--dry-run` 确认写入的是哪个文件；确认配置里的 `command` 指向一个真实存在的
解释器（注册脚本会自动填虚拟环境的绝对路径）；确认 JSON 合法（Windows 反斜杠
要写成 `\\`）。

**Q: 手动填的配置报 `ModuleNotFoundError: No module named 'uplus_mcp'`？**
A: `args: ["-m", "uplus_mcp.server"]` 必须搭配**装了包的解释器**。全局解释器里
没有这个包，命令要写成 `<安装目录>\.venv\Scripts\python.exe`（macOS/Linux 为
`.venv/bin/python`），或直接用注册脚本自动填好。

**Q: 启动后提示登录态已过期？**
A: 再调一次 `uplus_login`，按三个窗口答一遍（谁登录 / 怎么登 / 填信息）即可；学号·工号与手机号密码两种方式工具会自动登录，短信验证码方式你自己在浏览器里填手机号和验证码。

**Q: 工具能看到课程但作业列表为空？**
A: 老师尚未发布作业时列表即为空，属于正常状态；「AI 练习」是自主练习工具，不计入必交作业。已截止课程默认不在巡检范围内（`include_expired_courses=true` 可放开）。

**Q: 为什么有些题被归到「需要人工接管」？**
A: 简答、编程、小组 PPT 与附件题（`qsnType=7`）需要本人原创内容或本地文件，服务端不会编造答案或上传伪造文件；实验状态无法从页面识别时归入「状态未知」，由本人人工复核。

**Q: 实验报告能自动生成吗？**
A: 不能。插件对实验只做检索与查看：列出实验、读取详情、下载手册/附件/模板到 `reports/experiment_materials/`，供你离线查阅。报告的填写、上传和提交必须由本人完成；服务端不会代写或代交实验报告。

**Q: 浏览器窗口是否可以后台运行？**
A: 本服务附加用户本机 Edge / Chrome 的可见会话，不另起独立无头内核；所有操作都在用户眼前的窗口里进行，便于人工接管登录、验证码与附件上传。

**Q: 本机既没 Edge 也没 Chrome 怎么办？**
A: 安装任一桌面浏览器后重启客户端；或在项目目录执行 `playwright install chromium`，并在 `config/courses.json` 里把 `"browser"` 设为 `"chromium"`。
