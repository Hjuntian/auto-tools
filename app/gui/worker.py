from threading import Event

from PySide6.QtCore import QObject, QRunnable, Signal, Slot


class WorkerSignals(QObject):
    done = Signal(object)
    error = Signal(str)
    progress = Signal(object)
    mapping_required = Signal(object)


class Worker(QRunnable):
    def __init__(self, function):
        super().__init__()
        self.function = function
        self.signals = WorkerSignals()
        self.cancel = Event()

    @Slot()
    def run(self):
        try: self.signals.done.emit(self.function(self))
        except Exception as exc:
            from app.core.importer import MappingRequired
            if isinstance(exc, MappingRequired): self.signals.mapping_required.emit(exc)
            else: self.signals.error.emit(str(exc))
