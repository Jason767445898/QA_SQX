"""Pipeline orchestrator with signal-based state management."""

from __future__ import annotations

import logging

from PySide6.QtCore import (
    QObject,
    Signal,
    QThread,
    Slot,
)

from modules.gp_module import run_gp_evolution
from modules.strategy_generator import run_custom_generator
from modules.ai_translator import translate_strategy
from modules.compiler_checker import check_compilation
from modules.report_parser import parse_mt5_report
from modules.mc_tester import run_mc_test
from modules.decision_engine import evaluate
from modules.schemas import (
    DecisionResult,
    StrategyJSON,
    StrategyResult,
)

logger = logging.getLogger(__name__)

StateSignal = str


class _WorkerThread(QThread):
    """Generic worker thread for pipeline tasks."""
    finished = Signal(object)
    error = Signal(str)
    progress = Signal(str)

    def __init__(self, target, *args, **kwargs):
        super().__init__()
        self._target = target
        self._args = args
        self._kwargs = kwargs

    def run(self):
        try:
            result = self._target(*self._args, **self._kwargs)
            self.finished.emit(result)
        except Exception as e:
            logger.exception("Worker error")
            self.error.emit(str(e))


class PipelineStateMachine(QObject):
    """Pipeline orchestrator with manual state transitions (reliable across PySide6 versions)."""

    # Public signals (connected by UI)
    state_changed = Signal(StateSignal)
    progress_updated = Signal(str, int)
    pipeline_finished = Signal(DecisionResult)
    error_occurred = Signal(str)
    mq5_ready = Signal(str)
    report_ready = Signal(object)

    def __init__(self, config: dict, parent: QObject | None = None):
        super().__init__(parent)
        self._config = config
        self._strategy: StrategyJSON | None = None
        self._strategy_result: StrategyResult | None = None
        self._mq5_path: str = ""
        self._kpi = None
        self._equity: list = []
        self._mc_result = None
        self._html_path: str = ""
        self._current_state: str = "INIT"
        self._compilation_retries = 0
        self._max_compilation_retries = 2
        self._workers: list[_WorkerThread] = []
        self._cancelled = False

    def _set_state(self, state: str) -> None:
        self._current_state = state
        self.state_changed.emit(state)

    def _start_worker(self, target, on_finish, *args):
        worker = _WorkerThread(target, *args)
        self._workers.append(worker)
        worker.finished.connect(on_finish)
        worker.error.connect(self._on_worker_error)
        worker.progress.connect(lambda msg: self.progress_updated.emit(msg, 0))
        worker.finished.connect(lambda _result, w=worker: self._cleanup_worker(w))
        worker.error.connect(lambda _msg, w=worker: self._cleanup_worker(w))
        worker.start()
        return worker

    def _cleanup_worker(self, worker: _WorkerThread) -> None:
        if worker in self._workers:
            self._workers.remove(worker)
        worker.wait(2000)
        worker.deleteLater()

    @Slot()
    def start_pipeline(self) -> None:
        self._cancelled = False
        self._set_state("INIT")
        self._run_gp()

    # ── GP stage ──

    def _run_gp(self) -> None:
        self._set_state("GP_RUNNING")
        engine = self._config.get("stratevo", {}).get("engine", "custom")
        if engine == "stratevo":
            self.progress_updated.emit("Running Stratevo GP evolution...", 10)
            self._start_worker(run_gp_evolution, self._on_gp_finished, self._config)
        else:
            self.progress_updated.emit("Generating strategies (random search)...", 10)
            self._start_worker(run_custom_generator, self._on_gp_finished, self._config)

    def _on_gp_finished(self, result: StrategyJSON) -> None:
        if self._cancelled:
            return
        self._strategy = result
        if result.results:
            self._strategy_result = result.results[0]
        self.progress_updated.emit("GP evolution complete", 25)
        self._run_ai()

    # ── AI stage ──

    def _run_ai(self) -> None:
        self._set_state("AI_TRANSLATING")
        self.progress_updated.emit("Translating strategy via DeepSeek...", 30)
        self._start_worker(
            translate_strategy, self._on_ai_finished,
            self._strategy, self._config,
        )

    def _on_ai_finished(self, mq5_path: str) -> None:
        if self._cancelled:
            return
        self._mq5_path = mq5_path
        self.progress_updated.emit(f"EA generated: {mq5_path}", 50)
        self.mq5_ready.emit(mq5_path)
        self._run_compile()

    # ── Compile stage ──

    def _run_compile(self) -> None:
        self._set_state("COMPILING")
        self.progress_updated.emit("Compiling MQL5...", 55)
        ok, msg = check_compilation(self._mq5_path, self._config)
        if ok:
            self._on_compile_pass()
        elif self._compilation_retries < self._max_compilation_retries:
            self._compilation_retries += 1
            self._on_compile_retry()
        else:
            self._on_compile_fail()

    def _on_compile_pass(self) -> None:
        if self._cancelled:
            return
        self.progress_updated.emit("Compilation OK", 65)
        self._set_state("WAITING_FOR_MT5")

    def _on_compile_retry(self) -> None:
        self.progress_updated.emit(
            f"Compilation failed, retrying AI translation "
            f"({self._compilation_retries}/{self._max_compilation_retries})...",
            35,
        )
        self._run_ai()

    def _on_compile_fail(self) -> None:
        self.error_occurred.emit("Compilation failed after max retries")
        self._set_state("ERROR")

    # ── MT5 wait stage ──

    def handle_html_drop(self, html_path: str) -> None:
        """Slot for drag-drop: feed HTML path into pipeline."""
        self._html_path = html_path
        self._run_parse()

    # ── Parse stage ──

    def _run_parse(self) -> None:
        self._set_state("PARSING_REPORT")
        self.progress_updated.emit("Parsing MT5 report...", 70)
        self._start_worker(
            lambda p: parse_mt5_report(p), self._on_parse_finished, self._html_path
        )

    def _on_parse_finished(self, result: tuple) -> None:
        self._kpi, self._equity = result
        self.progress_updated.emit(
            f"Report parsed: {len(self._equity)} equity points", 80
        )
        self.report_ready.emit(result)
        self._run_mc()

    # ── MC stage ──

    def _run_mc(self) -> None:
        self._set_state("MC_TESTING")
        self.progress_updated.emit("Running Monte Carlo simulation...", 85)
        self._start_worker(
            run_mc_test, self._on_mc_finished, self._equity, self._config
        )

    def _on_mc_finished(self, mc_result) -> None:
        self._mc_result = mc_result
        self.progress_updated.emit("MC simulation complete", 95)
        self._run_decide()

    # ── Decide stage ──

    def _run_decide(self) -> None:
        self._set_state("DECIDING")
        result = evaluate(
            self._mc_result, self._kpi, self._strategy_result, self._config
        )
        self._on_decision(result)

    def _on_decision(self, result: DecisionResult) -> None:
        self.progress_updated.emit(f"Decision: {result.reason}", 100)
        self.pipeline_finished.emit(result)
        self._set_state("FINISH")

    # ── Error / Cancel ──

    @Slot(str)
    def _on_worker_error(self, msg: str) -> None:
        self.error_occurred.emit(msg)
        self._set_state("ERROR")

    def cancel(self) -> None:
        self._cancelled = True
        for w in self._workers:
            if w.isRunning():
                w.terminate()
                w.wait(1000)
        self.error_occurred.emit("Pipeline cancelled by user")
        self._set_state("ERROR")

    @property
    def mq5_path(self) -> str:
        return self._mq5_path
