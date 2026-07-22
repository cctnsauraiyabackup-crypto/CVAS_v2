from __future__ import annotations

import importlib
import inspect
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from PySide6.QtCore import QObject, Signal, Slot


@dataclass
class AutomationTask:
    task_id: str
    name: str
    factory_path: Optional[str] = None
    method_name: Optional[str] = None
    constructor_args: tuple = field(default_factory=tuple)
    constructor_kwargs: Dict[str, Any] = field(default_factory=dict)
    method_args: tuple = field(default_factory=tuple)
    method_kwargs: Dict[str, Any] = field(default_factory=dict)
    callable_target: Optional[Callable] = None


class AutomationWorker(QObject):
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
        self._stop_requested = False
        self._active_task: Optional[AutomationTask] = None
        self._active_manager: Any = None

    @property
    def is_busy(self) -> bool:
        return self._busy

    @staticmethod
    def _import_object(dotted_path: str):
        module_name, sep, attribute_name = dotted_path.rpartition(".")
        if not sep:
            raise ValueError("factory_path must be in 'module.ClassName' format")
        return getattr(importlib.import_module(module_name), attribute_name)

    def _set_busy(self, value: bool):
        value = bool(value)
        if self._busy != value:
            self._busy = value
            self.busy_changed.emit(value)

    def _emit_message(self, text: Any):
        self.message.emit(str(text))

    def _emit_progress(self, current: int, total: int):
        self.progress.emit(int(current or 0), int(total or 0))

    def _emit_current_item(self, item: Any):
        self.current_item.emit(str(item))

    def _inject_callbacks(self, target: Callable, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(kwargs)
        try:
            parameters = inspect.signature(target).parameters
            accepts_kwargs = any(
                p.kind == inspect.Parameter.VAR_KEYWORD
                for p in parameters.values()
            )
        except (TypeError, ValueError):
            return result

        callback_map = {
            "progress_callback": self._emit_progress,
            "message_callback": self._emit_message,
            "log_callback": self._emit_message,
            "current_item_callback": self._emit_current_item,
            "stop_callback": lambda: self._stop_requested,
            "is_stop_requested": lambda: self._stop_requested,
        }

        for name, callback in callback_map.items():
            if name not in result and (accepts_kwargs or name in parameters):
                result[name] = callback

        return result

    def _build_target(self, task: AutomationTask) -> Callable:
        if task.callable_target is not None:
            self._active_manager = getattr(task.callable_target, "__self__", None)
            return task.callable_target

        if not task.factory_path:
            raise ValueError("factory_path is required")

        factory = self._import_object(task.factory_path)
        manager = factory(*task.constructor_args, **task.constructor_kwargs)
        self._active_manager = manager

        if not task.method_name:
            if callable(manager):
                return manager
            raise ValueError("method_name is required")

        target = getattr(manager, task.method_name)
        if not callable(target):
            raise TypeError(f"{task.method_name!r} is not callable")
        return target

    def _cleanup_active_manager(self):
        manager = self._active_manager
        self._active_manager = None
        if manager is None:
            return

        for method_name in ("close", "shutdown", "cleanup"):
            method = getattr(manager, method_name, None)
            if callable(method):
                try:
                    method()
                except Exception as exc:
                    self._emit_message(f"Cleanup warning: {exc}")
                break

    @Slot(object)
    def run_task(self, task: AutomationTask):
        if self._busy:
            self.task_failed.emit(task.task_id, task.name, "Automation worker is already busy.")
            return

        self._active_task = task
        self._stop_requested = False
        self._set_busy(True)
        self.task_started.emit(task.task_id, task.name)

        try:
            target = self._build_target(task)
            kwargs = self._inject_callbacks(target, task.method_kwargs)
            result = target(*task.method_args, **kwargs)

            if self._stop_requested:
                self.task_stopped.emit(task.task_id, task.name)
            else:
                self.task_finished.emit(task.task_id, task.name, result)

        except Exception:
            self.task_failed.emit(task.task_id, task.name, traceback.format_exc())

        finally:
            self._cleanup_active_manager()
            self._active_task = None
            self._stop_requested = False
            self._set_busy(False)

    @Slot()
    def request_stop(self):
        self._stop_requested = True
        manager = self._active_manager

        if manager is None:
            self._emit_message("Stop request registered.")
            return

        stop_method = getattr(manager, "stop", None)
        if callable(stop_method):
            try:
                stop_method()
                self._emit_message("Stop request sent to the active manager.")
            except Exception as exc:
                self._emit_message(f"Stop request warning: {exc}")
        else:
            self._emit_message("Stop request registered.")