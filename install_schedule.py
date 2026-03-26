from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from config import Settings


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="安装每日自动发布仅自己可见笔记的 launchd 任务")
    parser.add_argument("--time", default="09:00", help="每天执行时间，默认 09:00")
    parser.add_argument("--name", default="com.donglingxiang.xhs-book-draft", help="launchd 任务名")
    parser.add_argument("--output-subdir", default="drafts", help="输出子目录，默认 drafts")
    return parser


def _parse_time(raw: str) -> tuple[int, int]:
    parts = raw.split(":")
    if len(parts) != 2:
        raise RuntimeError("--time 格式必须是 HH:MM")
    hour = int(parts[0])
    minute = int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise RuntimeError("--time 超出范围")
    return hour, minute


def _render_plist(label: str, python_path: Path, script_path: Path, working_dir: Path, stdout_path: Path, stderr_path: Path, hour: int, minute: int, output_subdir: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
  <dict>
    <key>Label</key>
    <string>{label}</string>
    <key>ProgramArguments</key>
    <array>
      <string>{python_path}</string>
      <string>{script_path}</string>
      <string>--output-subdir</string>
      <string>{output_subdir}</string>
    </array>
    <key>WorkingDirectory</key>
    <string>{working_dir}</string>
    <key>StartCalendarInterval</key>
    <dict>
      <key>Hour</key>
      <integer>{hour}</integer>
      <key>Minute</key>
      <integer>{minute}</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>{stdout_path}</string>
    <key>StandardErrorPath</key>
    <string>{stderr_path}</string>
    <key>RunAtLoad</key>
    <false/>
  </dict>
</plist>
"""


def main() -> None:
    args = _build_parser().parse_args()
    hour, minute = _parse_time(args.time)
    settings = Settings.from_env()
    logs_dir = settings.project_root / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    python_path = settings.project_root / ".venv" / "bin" / "python"
    script_path = settings.project_root / "save_to_draft.py"
    if not python_path.exists():
        raise RuntimeError(f"没有找到 Python 虚拟环境: {python_path}")

    launch_agents = Path.home() / "Library" / "LaunchAgents"
    launch_agents.mkdir(parents=True, exist_ok=True)
    plist_path = launch_agents / f"{args.name}.plist"
    plist_text = _render_plist(
        label=args.name,
        python_path=python_path,
        script_path=script_path,
        working_dir=settings.project_root,
        stdout_path=logs_dir / "schedule.log",
        stderr_path=logs_dir / "schedule.err.log",
        hour=hour,
        minute=minute,
        output_subdir=args.output_subdir,
    )
    plist_path.write_text(plist_text, encoding="utf-8")

    subprocess.run(["launchctl", "unload", str(plist_path)], check=False)
    subprocess.run(["launchctl", "load", str(plist_path)], check=True)

    print(f"已安装: {plist_path}")
    print(f"执行时间: {hour:02d}:{minute:02d}")
    print(f"日志: {logs_dir / 'schedule.log'}")
    print("执行策略: 自动跳过已发布的书，按书单顺序继续，仅自己可见")


if __name__ == "__main__":
    main()
