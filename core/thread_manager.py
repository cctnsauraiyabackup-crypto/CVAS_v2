from PySide6.QtCore import QThread, Signal


class WorkerThread(QThread):
    progress = Signal(int)
    message = Signal(str)
    error = Signal(str)
    finished_success = Signal(object)

    def __init__(self, worker_function, *args, **kwargs):
        super().__init__()
        self.worker_function = worker_function
        self.args = args
        self.kwargs = kwargs

    def run(self):
        try:
            result = self.worker_function(
                *self.args,
                progress_callback=self.progress.emit,
                message_callback=self.message.emit,
                error_callback=self.error.emit,
                **self.kwargs
            )
            self.finished_success.emit(result)
        except Exception as e:
            self.error.emit(str(e))