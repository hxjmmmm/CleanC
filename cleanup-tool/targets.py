"""扫描目标定义 - 第一层已知目标 + 第二层启发式规则"""

import os
import re
from dataclasses import dataclass, field

# ── 数据模型 ──────────────────────────────────────────

@dataclass
class ScanTarget:
    """扫描目标定义"""
    id: str                     # 唯一标识
    name: str                   # 显示名
    paths: list[str]            # 路径模板（支持 %VAR%、* glob）
    safety: str                 # "safe" / "caution" / "danger"
    category: str               # 分类：系统/浏览器/开发工具/应用/Windows
    description: str            # 清理说明
    clean_method: str = "delete_dir"  # delete_dir / delete_files / command / empty_recycle
    command: str = ""           # clean_method=="command" 时使用
    source: str = "known"       # "known" / "heuristic"
    require_admin: bool = False # 是否需要管理员权限

@dataclass
class ScanResult:
    """扫描结果"""
    target: ScanTarget
    found_paths: list[str] = field(default_factory=list)  # 实际发现的路径
    size: int = 0               # 字节
    exists: bool = False        # 是否存在
    checked: bool = False       # 是否勾选（默认安全项勾选）
    error: str = ""             # 扫描错误信息


# ── 第一层：已知目标 ──────────────────────────────────

# 🟢 安全目标
SAFE_TARGETS = [
    ScanTarget(
        id="user_temp", name="用户临时文件", category="系统",
        paths=[r"%TEMP%"], safety="safe",
        description="系统和应用产生的临时文件，可安全清理",
        clean_method="delete_dir",
    ),
    ScanTarget(
        id="system_temp", name="系统临时文件", category="系统",
        paths=[r"C:\Windows\Temp"], safety="safe",
        description="Windows 系统临时目录，部分文件可能被锁定",
        clean_method="delete_dir",
    ),
    ScanTarget(
        id="recycle", name="回收站", category="系统",
        paths=[], safety="safe",
        description="清空回收站",
        clean_method="empty_recycle",
    ),
    ScanTarget(
        id="pip_cache", name="pip 缓存", category="开发工具",
        paths=[r"%LOCALAPPDATA%\pip\cache"], safety="safe",
        description="pip 下载的包缓存，清理后重装需重新下载",
    ),
    ScanTarget(
        id="npm_cache", name="npm 缓存", category="开发工具",
        paths=[r"%APPDATA%\npm-cache", r"%LOCALAPPDATA%\npm-cache"], safety="safe",
        description="npm 包缓存，清理后 npm install 变慢",
    ),
    ScanTarget(
        id="pnpm_cache", name="pnpm 缓存", category="开发工具",
        paths=[r"%LOCALAPPDATA%\pnpm-cache"], safety="safe",
        description="pnpm 包缓存，清理后需重新下载",
    ),
    ScanTarget(
        id="uv_cache", name="uv 缓存", category="开发工具",
        paths=[r"%LOCALAPPDATA%\uv\cache"], safety="safe",
        description="uv 包管理器缓存",
    ),
    ScanTarget(
        id="yarn_cache", name="yarn 缓存", category="开发工具",
        paths=[r"%LOCALAPPDATA%\Yarn\cache"], safety="safe",
        description="yarn 包缓存，清理后需重新下载",
    ),
    ScanTarget(
        id="cargo_cache", name="cargo 缓存", category="开发工具",
        paths=[r"%USERPROFILE%\.cargo\registry\cache"], safety="safe",
        description="Rust cargo 包缓存",
    ),
    ScanTarget(
        id="conda_cache", name="Conda 包缓存", category="开发工具",
        paths=[], safety="safe",
        description="conda 下载的包缓存和索引，可安全清理",
        clean_method="command",
        command="conda clean --all --yes",
    ),
    ScanTarget(
        id="win_update", name="Windows 更新缓存", category="Windows",
        paths=[r"C:\Windows\SoftwareDistribution\Download"], safety="safe",
        description="已下载的 Windows 更新文件，删除后下次更新需重新下载",
    ),
    ScanTarget(
        id="delivery_opt", name="Windows 传递优化", category="Windows",
        paths=[r"C:\Windows\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache"],
        safety="safe",
        description="Windows 更新分发缓存，可安全清理",
    ),
    ScanTarget(
        id="dx_shader", name="DirectX 着色器缓存", category="Windows",
        paths=[r"%LOCALAPPDATA%\D3DSCache"], safety="safe",
        description="显卡着色器缓存，清理后游戏首次加载变慢",
    ),
    ScanTarget(
        id="wer", name="Windows 错误报告", category="Windows",
        paths=[r"%LOCALAPPDATA%\Microsoft\Windows\WER"], safety="safe",
        description="程序崩溃的错误报告，可安全清理",
    ),
]

# 🟡 注意目标
CAUTION_TARGETS = [
    # 浏览器
    ScanTarget(
        id="chrome_cache", name="Chrome 缓存", category="浏览器",
        paths=[r"%LOCALAPPDATA%\Google\Chrome\User Data\*\Cache",
               r"%LOCALAPPDATA%\Google\Chrome\User Data\*\Code Cache",
               r"%LOCALAPPDATA%\Google\Chrome\User Data\*\Service Worker"],
        safety="caution",
        description="Chrome 浏览器缓存，清理前请关闭浏览器",
    ),
    ScanTarget(
        id="edge_cache", name="Edge 缓存", category="浏览器",
        paths=[r"%LOCALAPPDATA%\Microsoft\Edge\User Data\*\Cache",
               r"%LOCALAPPDATA%\Microsoft\Edge\User Data\*\Code Cache"],
        safety="caution",
        description="Edge 浏览器缓存，清理前请关闭浏览器",
    ),
    ScanTarget(
        id="firefox_cache", name="Firefox 缓存", category="浏览器",
        paths=[r"%APPDATA%\Mozilla\Firefox\Profiles\*\cache2"],
        safety="caution",
        description="Firefox 浏览器缓存，清理前请关闭浏览器",
    ),
    ScanTarget(
        id="360_cache", name="360极速浏览器缓存", category="浏览器",
        paths=[r"%LOCALAPPDATA%\360ChromeX\Chrome\User Data\*\Cache"],
        safety="caution",
        description="360浏览器缓存，清理前请关闭浏览器",
    ),
    ScanTarget(
        id="brave_cache", name="Brave 浏览器缓存", category="浏览器",
        paths=[r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\*\Cache"],
        safety="caution",
        description="Brave 浏览器缓存，清理前请关闭浏览器",
    ),

    # IDE / 编辑器
    ScanTarget(
        id="vscode_webstorage", name="VS Code 缓存", category="开发工具",
        paths=[r"%APPDATA%\Code\WebStorage"], safety="caution",
        description="VS Code UI 缓存，清理后扩展数据重建",
    ),
    ScanTarget(
        id="vscode_ext", name="VS Code 扩展缓存", category="开发工具",
        paths=[r"%APPDATA%\Code\CachedExtensionVSIXs"], safety="caution",
        description="VS Code 扩展安装包缓存，清理后重装扩展需重新下载",
    ),
    ScanTarget(
        id="trae_cache", name="Trae IDE 缓存", category="开发工具",
        paths=[r"%APPDATA%\TRAE SOLO CN\ModularData"], safety="caution",
        description="Trae IDE 缓存，清理后首次启动变慢",
    ),
    ScanTarget(
        id="qoder_cache", name="Qoder 缓存", category="开发工具",
        paths=[r"%APPDATA%\Qoder\WebStorage"], safety="caution",
        description="Qoder IDE 缓存",
    ),
    ScanTarget(
        id="cursor_cache", name="Cursor 缓存", category="开发工具",
        paths=[r"%APPDATA%\Cursor\WebStorage"], safety="caution",
        description="Cursor IDE 缓存",
    ),
    ScanTarget(
        id="windsurf_cache", name="Windsurf 缓存", category="开发工具",
        paths=[r"%APPDATA%\Windsurf\WebStorage"], safety="caution",
        description="Windsurf IDE 缓存",
    ),

    # 应用
    ScanTarget(
        id="wechat_cache", name="微信缓存", category="应用",
        paths=[r"%USERPROFILE%\Documents\WeChat Files\*\FileStorage\Cache",
               r"%USERPROFILE%\Documents\xwechat_files\*\FileStorage\Cache"],
        safety="caution",
        description="微信聊天图片/视频缓存，清理后聊天记录不受影响",
    ),
    ScanTarget(
        id="feishu_cache", name="飞书缓存", category="应用",
        paths=[r"%APPDATA%\LarkShell\aha", r"%APPDATA%\LarkShell\iron",
               r"%APPDATA%\LarkShell\sdk_storage"],
        safety="caution",
        description="飞书客户端缓存，清理后可能需要重新登录",
    ),
    ScanTarget(
        id="dingtalk_cache", name="钉钉缓存", category="应用",
        paths=[r"%APPDATA%\DingTalk\Cache", r"%LOCALAPPDATA%\DingTalk\Cache"],
        safety="caution",
        description="钉钉客户端缓存",
    ),
    ScanTarget(
        id="qq_cache", name="QQ 缓存", category="应用",
        paths=[r"%APPDATA%\Tencent\QQ\*\Image"], safety="caution",
        description="QQ 聊天图片缓存",
    ),
    ScanTarget(
        id="wps_cache", name="WPS Office 缓存", category="应用",
        paths=[r"%APPDATA%\kingsoft\wps\*\cache"], safety="caution",
        description="WPS 办公软件缓存",
    ),
    ScanTarget(
        id="claude_desktop", name="Claude Desktop 缓存", category="应用",
        paths=[r"%LOCALAPPDATA%\Claude-3p\vm_bundles"], safety="caution",
        description="Claude 桌面应用 VM 包，清理后可能需重新下载",
    ),
    ScanTarget(
        id="claude_code", name="Claude Code 缓存", category="开发工具",
        paths=[r"%USERPROFILE%\.claude\cache"], safety="caution",
        description="Claude Code CLI 缓存",
    ),
]

# 🔴 危险目标
DANGER_TARGETS = [
    ScanTarget(
        id="hiberfile", name="休眠文件 (hiberfil.sys)", category="Windows",
        paths=[r"C:\hiberfil.sys"], safety="danger",
        description="关闭系统休眠功能，释放约等于内存大小的空间。关闭后快速启动也会失效",
        clean_method="command",
        command="powercfg -h off",
        require_admin=True,
    ),
    ScanTarget(
        id="restore_points", name="系统还原点", category="Windows",
        paths=[], safety="danger",
        description="删除所有系统还原点，仅保留最新。操作不可恢复！",
        clean_method="command",
        command="vssadmin delete shadows /all /quiet",
        require_admin=True,
    ),
]

# 所有已知目标
KNOWN_TARGETS = SAFE_TARGETS + CAUTION_TARGETS + DANGER_TARGETS


# ── 第二层：启发式规则 ────────────────────────────────

# 格式: (正则, 安全等级, 描述)
HEURISTIC_RULES = [
    (re.compile(r"(?i)^cache|caches|_cache$"), "caution", "应用缓存"),
    (re.compile(r"(?i)^\.cache$"), "caution", "通用缓存"),
    (re.compile(r"(?i)^gpu.?cache$|^code.?cache$|^shader.?cache$"), "caution", "GPU/代码缓存"),
    (re.compile(r"(?i)^webstorage$"), "caution", "Electron 应用缓存"),
    (re.compile(r"(?i)^vm_bundles$"), "caution", "应用 VM 包"),
    (re.compile(r"(?i)^temp|tmp$"), "safe", "临时文件"),
    (re.compile(r"(?i)^logs?$"), "safe", "日志文件"),
    (re.compile(r"(?i)^crashpad|crash_reports|crash$"), "safe", "崩溃报告"),
    (re.compile(r"(?i)^d3dscache$"), "safe", "着色器缓存"),
    (re.compile(r"(?i)^thumbnails$"), "safe", "缩略图缓存"),
]

# 启发式扫描时排除的目录（系统目录、避免误删）
HEURISTIC_EXCLUDE = {
    "Microsoft", "Microsoft Help", "MicrosoftEdge", "MicrosoftEdgeDev",
    "MicrosoftEdgeBeta", "Windows", "WindowsApps", "Packages",
    "Temp",  # Temp 已在第一层处理
    "D3DSCache",  # 已在第一层处理
    "pip", "npm", "npm-cache", "pnpm-cache",  # 包管理器已在第一层
    "ConnectedDevicesPlatform", "Comms", "Diagnostics",
    "Speech", "Uninstall", "ElevatedDiagnostics",
    "OneDrive", "Publishers", "Programs",
    "Application Data", "History",
    "IdentityCRL", "Microsoft_Corporation",
    "PeerDistRepub", "PlaceholderTileLogoFolder",
    "PRICache", "Razer",
    "TokenBroker", "VirtualStore",
    "samba", "SquirrelTemp",
}