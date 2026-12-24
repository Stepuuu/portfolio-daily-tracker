#!/usr/bin/env python3
"""Portfolio Scheduler — runs daily tasks on a timer.

For systems without cron (containers, shared compute, etc.).
Runs as a long-lived background process.

Usage:
    # Start scheduler (background)
    nohup python3 portfolio_scheduler.py &

    # Or with specific times (Beijing time, like the dates it uses, whatever the machine's time zone)
    python3 portfolio_scheduler.py --notify-time 18:00 --pipeline-time 19:00

    # Optional: run the daily scripts inside a conda environment
    CONDA_ENV=myenv python3 portfolio_scheduler.py

The daily scripts run with the interpreter that started the scheduler unless
CONDA_ENV is set (then ``conda run -n $CONDA_ENV python3``; CONDA_EXE selects
the conda executable).
"""

import os, sys, time, signal, argparse, json
from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import threading

BASE_DIR = Path(__file__).parent
PID_FILE = BASE_DIR.parent / "logs" / "scheduler.pid"
LOG_DIR = BASE_DIR.parent / "logs"
from portfolio_daily_update import python_command
from portfolio_accounting import SHANGHAI_ZONE

# Track what we've done today to avoid re-running
daily_state = {
    "notified_date": None,
    "pipeline_date": None,
}

running = True


def log(msg):
    now = datetime.now(SHANGHAI_ZONE)
    line = f"[{now:%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    try:
        log_file = LOG_DIR / f"scheduler-{now:%Y%m%d}.log"
        with open(log_file, "a") as f:
            f.write(line + "\n")
    except:
        pass


CLOSED_EXIT = 3      # ``--is-trading-day`` of a day without a session; every other failure has another code


def is_trading_day(now=None):
    """Whether the mainland exchanges trade on a day (default: today in Beijing), by the application's calendar."""
    now = now or datetime.now(SHANGHAI_ZONE)
    import ledger_bridge  # noqa: F401  (puts the dashboard package, or the image's core/, on the path)
    from core.market.calendar import CN, SessionClock
    return SessionClock().is_trading_day(CN, now.date())


def run_action(action, date_str=None):
    """Run a portfolio action via the update script."""
    if date_str is None:
        date_str = datetime.now(SHANGHAI_ZONE).strftime("%Y-%m-%d")
    
    script = str(BASE_DIR / "portfolio_daily_update.py")
    # Current interpreter by default; ``conda run -n $CONDA_ENV`` when CONDA_ENV is set.
    cmd = [*python_command(), script, "--action", action, "--date", date_str]
    
    log(f"执行: {action} (日期: {date_str})")
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=180,
            cwd=str(BASE_DIR)
        )
        if result.stdout:
            for line in result.stdout.strip().split('\n'):
                log(f"  {line}")
        if result.returncode != 0 and result.stderr:
            log(f"  ⚠️ stderr: {result.stderr[:300]}")
        return result.returncode == 0
    except Exception as e:
        log(f"  ❌ 异常: {e}")
        return False


def check_and_run(notify_hour, notify_min, pipeline_hour, pipeline_min):
    """Check the current Beijing time and run the actions due (dates and times are Beijing's: the trading day)."""
    now = datetime.now(SHANGHAI_ZONE)
    today = now.strftime("%Y-%m-%d")
    
    if not is_trading_day(now):
        return
    
    current_time = now.hour * 60 + now.minute
    notify_time = notify_hour * 60 + notify_min
    pipeline_time = pipeline_hour * 60 + pipeline_min
    
    # Window: from 2 minutes before to 2 minutes after the target time, inclusive
    # (each task still runs at most once per day).
    if abs(current_time - notify_time) <= 2 and daily_state["notified_date"] != today:
        log(f"⏰ 触发通知任务 ({notify_hour:02d}:{notify_min:02d})")
        daily_state["notified_date"] = today
        run_action("notify", today)
    
    if abs(current_time - pipeline_time) <= 2 and daily_state["pipeline_date"] != today:
        log(f"⏰ 触发自动管道 ({pipeline_hour:02d}:{pipeline_min:02d})")
        daily_state["pipeline_date"] = today
        run_action("auto-pipeline", today)


def signal_handler(sig, frame):
    global running
    log("收到停止信号，正在退出...")
    running = False


def main():
    parser = argparse.ArgumentParser(description="Portfolio daily scheduler")
    parser.add_argument("--notify-time", default="18:00",
                        help="Notify time (HH:MM, Beijing time)")
    parser.add_argument("--pipeline-time", default="19:00",
                        help="Auto-pipeline time (HH:MM, Beijing time)")
    parser.add_argument("--check-interval", type=int, default=60, help="Check interval in seconds")
    parser.add_argument("--is-trading-day", metavar="YYYY-MM-DD",
                        help=f"Only tell whether the mainland exchanges trade on that day (exit code 0, or {CLOSED_EXIT} if not)")
    args = parser.parse_args()
    if args.is_trading_day:
        sys.exit(0 if is_trading_day(datetime.strptime(args.is_trading_day, "%Y-%m-%d")) else CLOSED_EXIT)
    
    notify_h, notify_m = map(int, args.notify_time.split(":"))
    pipeline_h, pipeline_m = map(int, args.pipeline_time.split(":"))
    
    # Write PID file
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    log(f"🚀 Portfolio Scheduler 启动")
    log(f"   通知时间: {args.notify_time} | 自动管道: {args.pipeline_time}")
    log(f"   检查间隔: {args.check_interval}s | PID: {os.getpid()}")
    
    while running:
        try:
            check_and_run(notify_h, notify_m, pipeline_h, pipeline_m)
        except Exception as e:
            log(f"❌ 调度异常: {e}")
        
        # Sleep in small intervals so we can respond to signals
        for _ in range(args.check_interval):
            if not running:
                break
            time.sleep(1)
    
    # Cleanup
    if PID_FILE.exists():
        PID_FILE.unlink()
    log("Scheduler 已停止")


if __name__ == "__main__":
    main()
