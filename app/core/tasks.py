"""把耗时操作（adb 通信、拉取）放到线程池里跑，避免卡死界面。

任务对象放在模块级集合里持有，防止窗口关闭时被 GC 回收导致
"Signal source has been deleted"。
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

_ACTIVE: set["Task"] = set()


class TaskSignals(QObject):
    progress = Signal(int, str)
    done = Signal(object)
    error = Signal(str)


class Task(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = TaskSignals()
        self.setAutoDelete(False)

    def run(self) -> None:
        _ACTIVE.add(self)
        try:
            result = self.fn(self.signals.progress.emit)
        except Exception as exc:  # noqa: BLE001
            message = str(exc).strip() or exc.__class__.__name__
            try:
                self.signals.error.emit(message)
            except RuntimeError:
                pass
        else:
            try:
                self.signals.done.emit(result)
            except RuntimeError:
                pass
        finally:
            _ACTIVE.discard(self)


class TaskRunner(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = QThreadPool.globalInstance()

    def run(self, fn, on_progress=None, on_done=None, on_error=None) -> Task:
        task = Task(fn)
        _ACTIVE.add(task)
        if on_progress is not None:
            task.signals.progress.connect(on_progress)
        if on_done is not None:
            task.signals.done.connect(on_done)
        if on_error is not None:
            task.signals.error.connect(on_error)
        self.pool.start(task)
        return task

    def wait(self, msec: int = 3000) -> bool:
        return self.pool.waitForDone(msec)
