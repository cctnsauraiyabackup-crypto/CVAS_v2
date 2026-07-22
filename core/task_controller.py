from __future__ import annotations

import uuid
from typing import Any, Callable, Dict, Optional

from PySide6.QtCore import QObject, QThread, Signal, Slot

from core.automation_worker import AutomationTask, AutomationWorker


class TaskController(QObject):
    _run_requested = Signal(object)
    _stop_requested = Signal()

    task_started = Signal(str, str)
    task_finished = Signal(str, str, object)
    task_failed = Signal(str, str, str)
    task_stopped = Signal(str, str)
    message = Signal(str)
    progress = Signal(int, int)
    current_item = Signal(str)
    busy_changed = Signal(bool)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)

        self._busy = False
        self._current_task_id: Optional[str] = None

        self._thread = QThread(self)
        self._thread.setObjectName("CVAS-Automation-Thread")

        self._worker = AutomationWorker()
        self._worker.moveToThread(self._thread)

        self._run_requested.connect(self._worker.run_task)
        self._stop_requested.connect(self._worker.request_stop)

        self._worker.task_started.connect(self._on_task_started)
        self._worker.task_finished.connect(self._on_task_finished)
        self._worker.task_failed.connect(self._on_task_failed)
        self._worker.task_stopped.connect(self._on_task_stopped)

        self._worker.message.connect(self.message)
        self._worker.progress.connect(self.progress)
        self._worker.current_item.connect(self.current_item)
        self._worker.busy_changed.connect(self._on_busy_changed)

        self._thread.start()

    @property
    def is_busy(self) -> bool:
        return self._busy

    @property
    def current_task_id(self) -> Optional[str]:
        return self._current_task_id

    def _set_busy(self, value: bool):
        value = bool(value)
        if self._busy != value:
            self._busy = value
            self.busy_changed.emit(value)

    @staticmethod
    def _new_task_id() -> str:
        return uuid.uuid4().hex

    def start_manager_task(
        self,
        name: str,
        factory_path: str,
        method_name: str,
        *,
        constructor_args: tuple = (),
        constructor_kwargs: Optional[Dict[str, Any]] = None,
        method_args: tuple = (),
        method_kwargs: Optional[Dict[str, Any]] = None,
        task_id: Optional[str] = None,
    ) -> Optional[str]:
        if self._busy:
            self.message.emit("Another automation task is already running.")
            return None

        resolved_task_id = task_id or self._new_task_id()

        task = AutomationTask(
            task_id=resolved_task_id,
            name=name,
            factory_path=factory_path,
            method_name=method_name,
            constructor_args=tuple(constructor_args),
            constructor_kwargs=dict(constructor_kwargs or {}),
            method_args=tuple(method_args),
            method_kwargs=dict(method_kwargs or {}),
        )

        self._current_task_id = resolved_task_id
        self._set_busy(True)
        self._run_requested.emit(task)
        return resolved_task_id

    def start_callable_task(
        self,
        name: str,
        callable_target: Callable,
        *,
        args: tuple = (),
        kwargs: Optional[Dict[str, Any]] = None,
        task_id: Optional[str] = None,
    ) -> Optional[str]:
        if self._busy:
            self.message.emit("Another automation task is already running.")
            return None

        resolved_task_id = task_id or self._new_task_id()

        task = AutomationTask(
            task_id=resolved_task_id,
            name=name,
            callable_target=callable_target,
            method_args=tuple(args),
            method_kwargs=dict(kwargs or {}),
        )

        self._current_task_id = resolved_task_id
        self._set_busy(True)
        self._run_requested.emit(task)
        return resolved_task_id

    @Slot()
    def stop_current_task(self):
        if not self._busy:
            self.message.emit("No automation task is running.")
            return
        self.message.emit("Stopping the current task...")
        self._stop_requested.emit()

    @Slot(str, str)
    def _on_task_started(self, task_id: str, name: str):
        self._current_task_id = task_id
        self._set_busy(True)
        self.task_started.emit(task_id, name)

    @Slot(str, str, object)
    def _on_task_finished(self, task_id: str, name: str, result: object):
        self.task_finished.emit(task_id, name, result)
        self._finish_task(task_id)

    @Slot(str, str, str)
    def _on_task_failed(self, task_id: str, name: str, error: str):
        self.task_failed.emit(task_id, name, error)
        self._finish_task(task_id)

    @Slot(str, str)
    def _on_task_stopped(self, task_id: str, name: str):
        self.task_stopped.emit(task_id, name)
        self._finish_task(task_id)

    @Slot(bool)
    def _on_busy_changed(self, busy: bool):
        self._set_busy(busy)
        if not busy:
            self._current_task_id = None

    def _finish_task(self, task_id: str):
        if self._current_task_id == task_id:
            self._current_task_id = None
        self._set_busy(False)

    def shutdown(self, wait_ms: int = 5000) -> bool:
        if self._busy:
            self._stop_requested.emit()

        self._thread.quit()
        stopped = self._thread.wait(int(wait_ms))

        if not stopped:
            self.message.emit("Automation thread did not stop within the timeout.")

        return bool(stopped)

    def close(self):
        self.shutdown()