<!--
类别：状态 · 决策层。读者：想知道「为什么不用另一种做法」的人和 AI。
决策被推翻时原地改写本文，被推翻的方案和失败的依据写进「备选方案」。不写状态和日期：仓库里的 ADR 都是当前有效的，时间看 git。
-->

# ADR-0016: 名称按使用场合分三层

## 背景

- 同一个项目在不同场合出现：给人看的界面和文档、文件系统和仓库地址、命令行和代码标识、已有用户的配置与更新数据。
- 这些场合的约束不同：显示名可以有空格；仓库名、可执行文件名、安装包名、包名和 Python 模块名不能有空格；命令、模块名和运行时数据的标识是已有用户、脚本、更新器和测试依赖的接口。

## 决策

1. **显示名用 `Video Agent`（带空格）**：窗口标题、托盘提示、`productName`、安装器界面和快捷方式、README 和文档正文、默认工作区 `Documents\Video Agent`、桌面程序的数据目录 `%APPDATA%\Video Agent`。
2. **文件系统和仓库名用 `VideoAgent`（不带空格）**：GitHub 仓库 `edsfod/VideoAgent`、本地项目目录 `VideoAgent`、安装包文件名 `VideoAgent-Setup-<版本>.exe`。这些名字出现在路径、URL 和脚本参数里，不带空格，按产品名连写。
3. **命令行、分发包和代码标识用 `video-agent` / `video_agent`**：CLI 命令 `video-agent`、Python 项目名和分发包名 `video-agent`、wheel 名 `video_agent-<版本>-py3-none-any.whl`、Python 包 `src/video_agent/`、`build/cli/video-agent/` 下的冻结命令行，以及安装器写进 `PATH` 的文件夹名。
4. **已有用户的运行时标识保持不变**：CLI 设置目录 `%APPDATA%\video-agent`、桌面程序更新缓存 `%LOCALAPPDATA%\video-agent-gui-updater`、凭据目标 `video-agent:<provider>`、默认输出目录 `video-agent-output` 和 `video-agent-downloads`、临时目录前缀 `video-agent-*`、字幕压缩标记 `video-agent compressed`、User-Agent 里的 `video-agent-gui`、注册表键 `HKCU\Software\Video Agent`、appId `com.edsfod.video-agent`。
5. **历史发布保持当时的写法**：`docs/releases/` 和 `docs/release-log.md` 里每次发布提到的安装包名和仓库地址不改。GitHub 对改名后的仓库保留旧地址的跳转，旧安装包链接和已装版本的更新检查照常到达。

## 备选方案

1. **所有场合统一成 `VideoAgent`**：显示名里挤在一起，不合英语写法；命令行要按大写输入，容易敲错；Python 包名不合小写约定。更重的代价是命令行名和运行时目录是兼容接口：已安装的命令行、用户脚本、保存的凭据和设置、更新缓存、已生成的工作区都按 `video-agent` 读取，逐一迁移才不失效。
2. **所有场合统一成 `Video Agent`**：仓库名不能有空格，命令行、包名和模块名不能有空格，路径和 URL 里的空格要转义或加引号。
3. **只在显示处用 `Video Agent`，仓库、本地目录和安装包保持 `video-agent`**：能工作，但仓库地址、项目文件夹和下载的安装包是用户最先看到的名称，和产品名对不上。这些名字不属于已安装用户的运行时接口，改它们只需同步本仓库的引用，旧仓库地址由 GitHub 跳转。
4. **安装包文件名保留 `Video-Agent-Setup-*.exe`**：更新器从 `latest.yml` 读安装包文件名，下载也不依赖这个文件名，改它不影响旧版本更新；保留它只省下发布脚本、测试和 README 的同步改动，下载处的写法和产品名分成两套。

## 影响

- 活跃代码、发布脚本、测试和文档里的仓库地址写 `https://github.com/edsfod/VideoAgent`，更新器的仓库常量指向新名。
- 界面文字、文档和新增文件名按上面三类取用；命令行命令和运行时标识不随显示名变化。
- 仓库改名后旧地址的跳转要保留：旧名下不建新仓库，已装版本的更新请求才能继续到达。
