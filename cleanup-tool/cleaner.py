"""清理执行器 - 按清理方法分发，容错处理"""

import os
import shutil
import ctypes
import subprocess
from targets import ScanResult


def clean_one(result: ScanResult) -> ScanResult:
    """清理单个扫描结果，返回更新后的结果"""
    target = result.target

    try:
        if target.clean_method == "empty_recycle":
            _empty_recycle_bin()
            result.size = 0  # 回收站已清空
            return result

        elif target.clean_method == "command":
            if target.command:
                _run_command(target.command)
            return result

        elif target.clean_method == "delete_dir":
            failed = []
            for p in result.found_paths:
                if os.path.isdir(p):
                    failed.extend(_clear_dir_contents(p))
                elif os.path.isfile(p):
                    if not _delete_file(p):
                        failed.append(p)
            if failed:
                result.error = f"部分文件无法删除 ({len(failed)} 个)"
            return result

        elif target.clean_method == "delete_files":
            failed = [p for p in result.found_paths if not _delete_file(p)]
            if failed:
                result.error = f"部分文件无法删除 ({len(failed)} 个)"
            return result

        else:
            result.error = f"未知清理方法: {target.clean_method}"
            return result

    except PermissionError:
        result.error = "权限不足，请以管理员身份运行"
    except OSError as e:
        result.error = f"系统错误: {e}"
    except Exception as e:
        result.error = f"清理失败: {e}"

    return result


def clean_selected(selected: list[ScanResult], progress_callback=None) -> list[ScanResult]:
    """清理选中的项目列表，返回清理报告"""
    total = len(selected)
    cleaned = []

    for i, result in enumerate(selected):
        if progress_callback:
            progress_callback(i, total, f"清理: {result.target.name}")

        # 清理前复验路径是否存在
        if result.target.clean_method not in ("empty_recycle", "command"):
            existing = [p for p in result.found_paths if os.path.exists(p)]
            if not existing:
                result.error = "已不存在（可能已被外部删除）"
                cleaned.append(result)
                continue
            result.found_paths = existing

        cleaned.append(clean_one(result))

    if progress_callback:
        progress_callback(total, total, "清理完成")

    return cleaned


def _clear_dir_contents(path: str) -> list[str]:
    """清空目录内容（保留目录本身），返回无法删除的路径列表"""
    failed = []
    if not os.path.isdir(path):
        return failed
    # 长路径前缀
    abs_path = f"\\\\?\\{os.path.abspath(path)}" if not path.startswith("\\\\?\\") else path
    for entry in os.scandir(abs_path):
        try:
            if entry.is_dir(follow_symlinks=False):
                shutil.rmtree(entry.path, ignore_errors=False, onerror=_on_rm_error)
            else:
                if not _delete_file(entry.path):
                    failed.append(entry.path)
        except (OSError, PermissionError):
            failed.append(entry.path)
    return failed


def _delete_file(path: str) -> bool:
    """删除文件，处理只读属性。返回 True 表示成功"""
    abs_path = f"\\\\?\\{os.path.abspath(path)}" if not path.startswith("\\\\?\\") else path
    try:
        os.chmod(abs_path, 0o777)
    except OSError:
        pass
    try:
        os.remove(abs_path)
        return True
    except OSError:
        return False


def _on_rm_error(func, path, exc_info):
    """shutil.rmtree 错误回调：尝试改权限后重试"""
    try:
        os.chmod(path, 0o777)
        func(path)
    except OSError:
        pass


def _empty_recycle_bin():
    """清空回收站（所有驱动器）"""
    try:
        # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7)
    except Exception:
        raise PermissionError("清空回收站失败")


def _run_command(cmd: str):
    """执行系统命令"""
    try:
        r = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=120,
            creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        )
        if r.returncode != 0:
            raise OSError(r.stderr.strip() or f"命令返回码: {r.returncode}")
    except subprocess.TimeoutExpired:
        raise OSError("命令执行超时")
    except FileNotFoundError:
        raise OSError(f"命令未找到: {cmd}")


def get_cleanup_report(cleaned: list[ScanResult]) -> str:
    """生成清理报告"""
    success = [r for r in cleaned if not r.error]
    failed = [r for r in cleaned if r.error]
    total_freed = sum(r.size for r in success)

    from scanner import format_size

    lines = [
        "=" * 40,
        "清理报告",
        "=" * 40,
        f"成功: {len(success)} 项",
        f"失败: {len(failed)} 项",
        f"释放空间: {format_size(total_freed)}",
        "",
    ]

    if success:
        lines.append("✅ 成功清理:")
        for r in success:
            lines.append(f"  - {r.target.name}: {format_size(r.size)}")

    if failed:
        lines.append("")
        lines.append("❌ 清理失败:")
        for r in failed:
            lines.append(f"  - {r.target.name}: {r.error}")

    return "\n".join(lines)