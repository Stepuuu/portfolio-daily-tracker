"""What a process that runs own code is kept from, how much memory it may have, and what is cleared away behind it.

    guard = Guard(); guard.on()       from now on this process opens no files, connections or programs (sandbox_child.py, before the source runs)
    Kept().restore()                  what a run left in numpy, pandas and the like is taken out again
    share(), places()                 the memory for one strategy, and how many run at a time, as this machine or container allows
    descendants(pid), end(pids)       the processes that a strategy started, whatever groups they are in
    family()                          and for all the processes that one run may have at a time
    folder(), sweep()                 the folder of a child, named after its server, and those that servers left behind that are gone

Standard library only, so that a child has it before anything else. These are guards against accidents, not a wall: code that wants to get round
them can. They are why a strategy that reads tomorrow's prices from a file is stopped, and not praised."""
from __future__ import annotations

import contextlib
import os
import re
import shutil
import signal
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

GIGABYTE = 1024 ** 3
MOST = 2 * GIGABYTE                    # for one strategy, however large the machine is
LEAST = GIGABYTE // 4                  # below that nothing useful runs
PREFIX = "backtest-child-"


# ------------------------------------------------------------------ #
#  Files, connections, programs
# ------------------------------------------------------------------ #

#: Audit events of Python by what they do. Those that end with "." stand for all that begin so.
_FILES = ("open", "os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.link", "os.symlink", "os.truncate", "os.chmod", "os.chown", "os.utime", "os.listdir",
          "os.scandir", "os.walk", "os.fwalk", "shutil.", "tempfile.", "glob.", "pathlib.", "sqlite3.", "mmap.", "fcntl.")
_NET = ("socket.", "urllib.", "http.", "ftplib.", "smtplib.", "poplib.", "imaplib.", "nntplib.", "telnetlib.", "webbrowser.")
_PROGRAMS = ("subprocess.", "os.system", "os.exec", "os.fork", "os.forkpty", "os.posix_spawn", "os.spawn", "os.startfile", "os.kill", "os.killpg", "pty.",
             "signal.pthread_kill", "ctypes.")
#: Of these the ones that only look are allowed where Python and this application are.
_LOOKING = ("open", "os.listdir", "os.scandir")
_WRITING = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
#: What libraries read besides their own files.
_SYSTEM = ("/dev/null", "/dev/urandom", "/dev/random", "/usr/share/zoneinfo", "/usr/lib/zoneinfo", "/etc/localtime", "/etc/timezone")


class Guard:
    """Refuses what a strategy has no business with, as a StrategyError in the line that asked for it, whichever name or library it came through."""

    def __init__(self):
        self.active, self.hooked = False, False
        here = Path(__file__).resolve().parent
        roots = {sys.prefix, sys.base_prefix, sys.exec_prefix, os.path.dirname(os.__file__), str(here), str(here.parent / "core"), *_SYSTEM}
        roots |= {os.path.dirname(os.path.dirname(os.path.abspath(module.__file__))) for name in ("numpy", "pandas")
                  if (module := sys.modules.get(name)) is not None and getattr(module, "__file__", None)}
        self.roots = tuple({form for root in roots for form in (os.path.abspath(root), os.path.realpath(root))})
        #: The folder of the person's own strategies, when it is the usual one: a table that lies beside them is no part of the application.
        self.own = tuple({form(str(here / "strategies" / "custom")) for form in (os.path.abspath, os.path.realpath)})
        self.known: Dict[str, Optional[str]] = {}

    def on(self) -> None:
        """From now on. The hook itself cannot be taken away again, only be made to look away."""
        self.active = True
        if not self.hooked:
            self.hooked = True
            sys.addaudithook(self._asked)

    @contextlib.contextmanager
    def off(self):
        """For what this application itself has to do."""
        before, self.active = self.active, False
        try:
            yield
        finally:
            self.active = before

    def _asked(self, event: str, args: Tuple[Any, ...]) -> None:
        if not self.active:
            return
        try:
            kind = self.known[event]
        except KeyError:
            kind = self.known[event] = _kind(event)
        if kind is not None and not (event in _LOOKING and self._harmless(event, args)):
            raise _refusal(kind)

    def _harmless(self, event: str, args: Tuple[Any, ...]) -> bool:
        path = args[0] if args else None
        if isinstance(path, int):
            return True                                                    # a stream that is open already
        if event == "open":
            mode, flags = args[1] if len(args) > 1 else None, args[2] if len(args) > 2 else 0
            if isinstance(mode, str) and set(mode) & set("wax+") or isinstance(flags, int) and flags & _WRITING:
                return path in ("/dev/null", os.devnull)
        if path is None:
            return False
        full = os.path.realpath(os.fsdecode(path))
        inside = lambda folders: any(full == one or full.startswith(one.rstrip(os.sep) + os.sep) for one in folders)                     # noqa: E731
        return inside(self.roots) and not inside(self.own)


def _kind(event: str) -> Optional[str]:
    for kind, names in (("files", _FILES), ("net", _NET), ("programs", _PROGRAMS)):
        if any(event == name or name.endswith(".") and event.startswith(name) for name in names):
            return kind
    return None


def _refusal(kind: str):
    from backtesting.contracts import StrategyError
    from core.texts import msg
    said = {"files": msg("策略里不能读写文件"), "net": msg("策略里不能用网络"), "programs": msg("策略里不能启动或结束别的程序")}[kind]
    return StrategyError(said, kind="refused", hint=msg("行情用 self.data 或 bars，要记的内容用 self.log(…)。"))


class Kept:
    """The names in the modules a strategy may import, as they are before it runs for the first time."""

    def __init__(self, names: Iterable[str]):
        self.modules = [(module, dict(vars(module))) for name in names if (module := sys.modules.get(name)) is not None]

    def restore(self) -> None:
        """What was hung on them or exchanged since is undone: one run leaves nothing for the next. Modules loaded later stay."""
        kind = type(sys)
        for module, before in self.modules:
            now = vars(module)
            for name in [name for name in now if name not in before and not isinstance(now[name], kind)]:
                del now[name]
            for name, value in before.items():
                if now.get(name, now) is not value:
                    now[name] = value


# ------------------------------------------------------------------ #
#  Memory
# ------------------------------------------------------------------ #

def _number(path: str) -> Optional[int]:
    try:
        value = int(Path(path).read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None                                                        # not there, or "max"
    return value if 0 < value < 2 ** 60 else None


def machine_memory() -> Optional[int]:
    """Bytes of the machine, or of the container (cgroup) this process is in when that has less; None when the system does not say."""
    known = []
    with contextlib.suppress(ValueError, OSError, AttributeError):
        known.append(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    with contextlib.suppress(OSError):
        for line in Path("/proc/self/cgroup").read_text().splitlines():
            number, controllers, own = line.split(":", 2)
            root, name = ("/sys/fs/cgroup", "memory.max") if number == "0" else ("/sys/fs/cgroup/memory", "memory.limit_in_bytes")
            if number != "0" and "memory" not in controllers.split(","):
                continue
            place = Path(own)
            for part in (place, *place.parents):
                known.append(_number(f"{root}{str(part).rstrip('/')}/{name}"))
    known = [value for value in known if value]
    return min(known) if known else None


def share(total: Optional[int] = None) -> int:
    """How much memory one strategy may have: a quarter of what there is, at most 2 GB."""
    total = machine_memory() if total is None else total
    return MOST if not total else int(min(max(total // 4, LEAST), MOST))


def places(total: Optional[int] = None, most: int = 4) -> int:
    """How many strategies may run at a time: four, and fewer where four shares would leave too little for the server and the system."""
    total = machine_memory() if total is None else total
    if not total or total >= 10 * GIGABYTE:
        return most
    return min(most, 3 if total >= 3.5 * GIGABYTE else 2 if total >= 1.5 * GIGABYTE else 1)


def family(total: Optional[int] = None) -> int:
    """How much memory all the processes of one run may have together while it is checked (the look-ahead dates run beside each other): as many runs as
    there are places leave a quarter of the machine free. At least what one of them may have."""
    total = machine_memory() if total is None else total
    return 4 * MOST if not total else max(int(total * 0.75 / places(total)), share(total))


def in_use() -> Tuple[int, int]:
    """(address space, memory) of this process in bytes; (0, 0) when the system does not say."""
    try:
        with open("/proc/self/statm", "rb") as file:
            size, resident = file.read().split()[:2]
        page = os.sysconf("SC_PAGE_SIZE")
        return int(size) * page, int(resident) * page
    except (OSError, ValueError):
        return 0, 0


def goes_first() -> None:
    """When the machine runs out of memory, the system is to end this process and not the server."""
    with contextlib.suppress(OSError):
        with open("/proc/self/oom_score_adj", "w") as file:
            file.write("900")


# ------------------------------------------------------------------ #
#  Processes
# ------------------------------------------------------------------ #

def adopt() -> bool:
    """Processes that lose their parent among the descendants of this one become its own children, so that ``descendants`` finds them. Linux."""
    if not sys.platform.startswith("linux"):
        return False
    try:
        import ctypes
        return ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) == 0               # PR_SET_CHILD_SUBREAPER
    except (OSError, AttributeError):
        return False


def _parents() -> Dict[int, int]:
    """{process: its parent} of the whole system."""
    out = {}
    for name in os.listdir("/proc"):
        if name.isdigit():
            with contextlib.suppress(OSError, ValueError, IndexError):
                with open(f"/proc/{name}/stat", "rb") as file:
                    out[int(name)] = int(file.read().rsplit(b")", 1)[1].split()[1])
    return out


def _children(pid: int) -> Optional[List[int]]:
    """None when the system keeps no such list."""
    out: List[int] = []
    try:
        for task in os.listdir(f"/proc/{pid}/task"):
            with open(f"/proc/{pid}/task/{task}/children", "rb") as file:
                out += [int(child) for child in file.read().split()]
    except FileNotFoundError:
        return None if os.path.isdir(f"/proc/{pid}") else out
    except OSError:
        return out
    return out


def descendants(pid: int) -> List[int]:
    """The processes that ``pid`` started and those that these started; [] where there is no /proc."""
    if not os.path.isdir("/proc/self"):
        return []
    found, waiting, parents = [], [pid], None
    while waiting:
        one = waiting.pop()
        theirs = _children(one)
        if theirs is None:
            parents = _parents() if parents is None else parents
            theirs = [child for child, parent in parents.items() if parent == one]
        new = [child for child in theirs if child not in found and child != pid]
        found += new
        waiting += new
    return found


def end(pids: Iterable[int]) -> None:
    for pid in pids:
        with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
            os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))


def end_family(pid: int) -> None:
    """Everything that ``pid`` started. Asked again until nothing is left, as one of them may start another meanwhile."""
    for _ in range(20):
        left = descendants(pid)
        if not left:
            return
        end(left)
        if pid == os.getpid():
            with contextlib.suppress(ChildProcessError, OSError):
                while os.waitpid(-1, os.WNOHANG)[0]:
                    pass


# ------------------------------------------------------------------ #
#  Folders
# ------------------------------------------------------------------ #

def folder() -> str:
    """A new folder for one child. Its name holds the number of this server, see ``sweep``."""
    return tempfile.mkdtemp(prefix=f"{PREFIX}{os.getpid()}-")


def _runs(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True                                                       # it is somebody else's
    return True


def sweep() -> int:
    """Remove the folders that servers left which were killed, or stopped with a child alive; how many. Only own ones, only empty of a running
    server, and those of earlier versions (without a number) after a day."""
    import time
    count = 0
    with contextlib.suppress(OSError):
        for entry in os.scandir(tempfile.gettempdir()):
            named = re.fullmatch(re.escape(PREFIX) + r"(?:(\d+)-)?\w+", entry.name)
            if named is None or not entry.is_dir(follow_symlinks=False):
                continue
            with contextlib.suppress(OSError):
                about = entry.stat(follow_symlinks=False)
                if hasattr(os, "getuid") and about.st_uid != os.getuid():
                    continue
                gone = not _runs(int(named[1])) if named[1] else time.time() - about.st_mtime > 86_400
                if gone:
                    shutil.rmtree(entry.path, ignore_errors=True)
                    count += 1
    return count
