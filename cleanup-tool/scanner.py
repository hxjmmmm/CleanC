"""双层扫描引擎 - 已知目标 + 启发式发现"""

import os
import re
import glob
import ctypes
from targets import (
    KNOWN_TARGETS, HEURISTIC_RULES, HEURISTIC_EXCLUDE,
    ScanTarget, ScanResult, SAFE_TARGETS, CAUTION_TARGETS, DANGER_TARGETS,
)


def expand_path(template: str) -> list[str]:
    """展开路径模板，返回实际存在的路径列表"""
    expanded = os.path.expandvars(os.path.expanduser(template))
    # 如果包含通配符，做 glob 匹配
    if "*" in expanded or "?" in expanded:
        try:
            return glob.glob(expanded)
        except Exception:
            return []
    return [expanded]


def _parse_conda_dry_run(output: str) -> int:
    """从 conda clean --all --dry-run 输出中估算可释放空间（字节）"""
    total_bytes = 0
    # 匹配 "X MB", "X.XXGB", "X KB", "will free X B" 等
    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(TB|GB|MB|KB|B)', output, re.IGNORECASE):
        val = float(m.group(1))
        unit = m.group(2).upper()
        multipliers = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3, "TB": 1024 ** 4}
        total_bytes += int(val * multipliers.get(unit, 1))
    return total_bytes


def calc_dir_size(path: str) -> int:
    """计算目录大小（字节），os.scandir 递归"""
    total = 0
    try:
        # 长路径前缀
        abs_path = f"\\\\?\\{os.path.abspath(path)}" if not path.startswith("\\\\?\\") else path
        with os.scandir(abs_path) as it:
            for entry in it:
                try:
                    if entry.is_file(follow_symlinks=False):
                        total += entry.stat().st_size
                    elif entry.is_dir(follow_symlinks=False):
                        total += calc_dir_size(entry.path)
                except OSError:
                    continue
    except (OSError, PermissionError, FileNotFoundError):
        pass
    return total


def calc_file_size(path: str) -> int:
    """计算单个文件大小"""
    try:
        abs_path = f"\\\\?\\{os.path.abspath(path)}" if not path.startswith("\\\\?\\") else path
        return os.path.getsize(abs_path)
    except (OSError, FileNotFoundError):
        return 0


def calc_size(paths: list[str]) -> tuple[int, int]:
    """计算路径列表的总大小，返回 (bytes, file_count)"""
    total = 0
    count = 0
    for p in paths:
        if os.path.isfile(p):
            total += calc_file_size(p)
            count += 1
        elif os.path.isdir(p):
            total += calc_dir_size(p)
            # 粗略计数
            try:
                for _ in os.scandir(p):
                    count += 1
            except OSError:
                pass
    return total, count


def format_size(size_bytes: int) -> str:
    """格式化文件大小"""
    if size_bytes == 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    size = float(size_bytes)
    while size >= 1024 and i < len(units) - 1:
        size /= 1024
        i += 1
    return f"{size:.1f} {units[i]}" if i > 0 else f"{int(size)} B"


def is_admin() -> bool:
    """检查是否以管理员权限运行"""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def scan_known_targets(progress_callback=None) -> list[ScanResult]:
    """第一层：扫描已知目标"""
    results = []
    total = len(KNOWN_TARGETS)

    for i, target in enumerate(KNOWN_TARGETS):
        if progress_callback:
            progress_callback(i, total, f"扫描: {target.name}")

        # 特殊处理：回收站通过系统 API，不需要路径
        if target.clean_method == "empty_recycle":
            result = ScanResult(
                target=target,
                found_paths=[],
                exists=True,
                size=estimate_recycle_bin_size(),
                checked=True,
            )
            results.append(result)
            continue

        # 特殊处理：conda 命令
        if target.clean_method == "command" and target.command.startswith("conda"):
            try:
                import subprocess
                r = subprocess.run("conda clean --all --dry-run", shell=True,
                                   capture_output=True, text=True, timeout=30)
                if r.returncode == 0:
                    # 从 dry-run 输出中解析可释放空间
                    size = _parse_conda_dry_run(r.stdout + r.stderr)
                    result = ScanResult(
                        target=target, found_paths=[], exists=True,
                        size=size, checked=True,
                    )
                    results.append(result)
                else:
                    results.append(ScanResult(target=target, error="conda 未安装或不可用"))
            except Exception:
                results.append(ScanResult(target=target, error="conda 不可用"))
            continue

        # 展开路径
        all_paths = []
        for template in target.paths:
            all_paths.extend(expand_path(template))

        # 过滤存在的路径
        existing = [p for p in all_paths if os.path.exists(p)]

        if existing:
            size, count = calc_size(existing)
            result = ScanResult(
                target=target,
                found_paths=existing,
                exists=True,
                size=size,
                checked=(target.safety == "safe"),
            )
            if target.require_admin and not is_admin():
                result.error = "需要管理员权限"
                result.checked = False
        else:
            result = ScanResult(
                target=target,
                error="未安装" if target.paths else "需要管理员权限" if target.require_admin else "",
            )
            if target.safety == "danger":
                result.error = "需要管理员权限" if not is_admin() else ""

        results.append(result)

    return results


def _path_covered(path: str, known_results: list[ScanResult]) -> bool:
    """检查路径是否已被第一层结果覆盖"""
    norm = os.path.normpath(path).lower()
    for r in known_results:
        for fp in r.found_paths:
            if os.path.normpath(fp).lower() == norm:
                return True
            # 检查父子关系
            if norm.startswith(os.path.normpath(fp).lower() + os.sep):
                return True
    return False


def scan_heuristic(progress_callback=None) -> list[ScanResult]:
    """第二层：启发式扫描 AppData 下的缓存目录"""
    results = []
    roots = []

    local = os.environ.get("LOCALAPPDATA", "")
    roaming = os.environ.get("APPDATA", "")

    if local and os.path.isdir(local):
        roots.append(local)
    if roaming and os.path.isdir(roaming):
        roots.append(roaming)

    seen = set()
    found_count = 0

    for root in roots:
        try:
            entries = list(os.scandir(root))
        except (OSError, PermissionError):
            continue

        # 先扫描一级子目录
        for entry in entries:
            if not entry.is_dir():
                continue
            name = entry.name
            if name in HEURISTIC_EXCLUDE:
                continue

            for pattern, safety, desc in HEURISTIC_RULES:
                if pattern.search(name) and name not in seen:
                    seen.add(name)
                    abs_path = os.path.join(root, name)
                    found_count += 1

                    if progress_callback:
                        progress_callback(0, 0, f"启发式发现: {name}")

                    # 计算大小
                    try:
                        size, count = calc_size([abs_path])
                    except Exception:
                        size, count = 0, 0

                    if size < 1024 * 1024:  # 小于 1MB 跳过
                        continue

                    # 确定父应用名
                    parent_name = os.path.basename(root)  # "Local" or "Roaming"
                    # 尝试从父目录推断应用名
                    grandparent = os.path.basename(os.path.dirname(root))  # "AppData"

                    target = ScanTarget(
                        id=f"heuristic_{name.lower().replace(' ', '_')}",
                        name=f"{name} (自动发现)",
                        paths=[abs_path],
                        safety=safety,
                        category=f"自动发现",
                        description=f"{desc}，由启发式扫描自动发现",
                        source="heuristic",
                    )
                    result = ScanResult(
                        target=target,
                        found_paths=[abs_path],
                        exists=True,
                        size=size,
                        checked=False,  # 启发式发现默认不勾选
                    )
                    results.append(result)
                    break  # 匹配第一个规则即可

        # 再扫描二级子目录（处理深层缓存如 QQ\*\Image）
        for entry in entries:
            if not entry.is_dir() or entry.name in HEURISTIC_EXCLUDE:
                continue
            try:
                sub_entries = list(os.scandir(entry.path))
            except (OSError, PermissionError):
                continue

            for sub_entry in sub_entries:
                if not sub_entry.is_dir():
                    continue
                sub_name = sub_entry.name
                if sub_name in HEURISTIC_EXCLUDE:
                    continue

                for pattern, safety, desc in HEURISTIC_RULES:
                    if pattern.search(sub_name) and sub_name not in seen:
                        seen.add(sub_name)
                        abs_path = os.path.join(root, entry.name, sub_name)
                        found_count += 1

                        try:
                            size, count = calc_size([abs_path])
                        except Exception:
                            size, count = 0, 0

                        if size < 1024 * 1024:
                            continue

                        target = ScanTarget(
                            id=f"heuristic_{entry.name}_{sub_name.lower()}",
                            name=f"{entry.name}/{sub_name} (自动发现)",
                            paths=[abs_path],
                            safety=safety,
                            category=f"自动发现",
                            description=f"{desc}，位于 {entry.name} 下，由启发式扫描发现",
                            source="heuristic",
                        )
                        result = ScanResult(
                            target=target,
                            found_paths=[abs_path],
                            exists=True,
                            size=size,
                            checked=False,
                        )
                        results.append(result)
                        break

    return results


def estimate_recycle_bin_size() -> int:
    """估算回收站大小"""
    total = 0
    for drive in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        rb = f"{drive}:\\$Recycle.Bin"
        if os.path.isdir(rb):
            total += calc_dir_size(rb)
    return total


def scan_all(progress_callback=None) -> list[ScanResult]:
    """执行完整双层扫描"""
    if progress_callback:
        progress_callback(0, 100, "第一层: 扫描已知目标...")

    known_results = scan_known_targets(
        lambda i, t, msg: progress_callback(i, t, msg) if progress_callback else None
    )

    if progress_callback:
        progress_callback(0, 100, "第二层: 启发式发现...")

    heuristic_results = scan_heuristic(
        lambda i, t, msg: progress_callback(0, 0, msg) if progress_callback else None
    )

    # 去重：移除启发式结果中已被已知目标覆盖的
    filtered_heuristic = []
    for hr in heuristic_results:
        if not _path_covered(hr.found_paths[0], known_results):
            filtered_heuristic.append(hr)

    all_results = known_results + filtered_heuristic

    if progress_callback:
        progress_callback(100, 100, "扫描完成")

    return all_results


def get_disk_info() -> dict:
    """获取C盘信息"""
    import ctypes
    free_bytes = ctypes.c_ulonglong(0)
    total_bytes = ctypes.c_ulonglong(0)
    ctypes.windll.kernel32.GetDiskFreeSpaceExW(
        "C:\\", ctypes.byref(free_bytes), ctypes.byref(total_bytes), None
    )
    return {
        "total": total_bytes.value,
        "free": free_bytes.value,
        "used": total_bytes.value - free_bytes.value,
    }