"""QStateMachine-driven pipeline orchestrator."""

from __future__ import annotations

import logging

from PySide6.QtCore import (
    QObject,
    Signal,
    QThread,
    Slot,
)
from PySide6.QtStateMachine import (
    QState,
    QStateMachine,
)

from .modules.gp_module import run_gp_evolution
from .modules.ai_translator import translate_strategy
from .modules.compiler_checker import check_compilation
from .modules.report_parser import parse_mt5_report
from .modules.mc_tester import run_mc_test
from .modules.decision_engine import evaluate
from .modules.schemas import (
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
    """State machine that drives the AutoStrategyPipeline."""

    # Public signals (connected by UI)
    state_changed = Signal(StateSignal)
    progress_updated = Signal(str, int)
    pipeline_finished = Signal(DecisionResult)
    error_occurred = Signal(str)
    mq5_ready = Signal(str)
    report_ready = Signal(object)

    # Internal transition signals (must be Signal instances for QState.addTransition)
    _start_sig = Signal()
    _gp_done = Signal()
    _ai_done = Signal()
    _compile_pass = Signal()
    _compile_retry = Signal()
    _compile_fail = Signal()
    _html_dropped = Signal()
    _cancelled = Signal()
    _parse_done = Signal()
    _mc_done = Signal()
    _decided = Signal()
    _error_sig = Signal()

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
        self._machine = QStateMachine(self)
        self._compilation_retries = 0
        self._max_compilation_retries = 2
        self._build_machine()

    def _build_machine(self) -> None:
        """Construct all states and signal-based transitions."""
        s_init = QState()
        s_gp = QState()
        s_ai = QState()
        s_compile = QState()
        s_wait_mt5 = QState()
        s_parse = QState()
        s_mc = QState()
        s_decide = QState()
        s_finish = QState()
        s_error = QState()

        for s in [s_init, s_gp, s_ai, s_compile, s_wait_mt5,
                   s_parse, s_mc, s_decide, s_finish, s_error]:
            self._machine.addState(s)

        self._machine.setInitialState(s_init)

        # Signal-based transitions (PySide6 requires Signal instances)
        s_init.addTransition(self._start_sig, s_gp)
        s_gp.addTransition(self._gp_done, s_ai)
        s_gp.addTransition(self._error_sig, s_error)
        s_ai.addTransition(self._ai_done, s_compile)
        s_ai.addTransition(self._error_sig, s_error)
        s_compile.addTransition(self._compile_pass, s_wait_mt5)
        s_compile.addTransition(self._compile_retry, s_ai)
        s_compile.addTransition(self._compile_fail, s_error)
        s_wait_mt5.addTransition(self._html_dropped, s_parse)
        s_wait_mt5.addTransition(self._cancelled, s_error)
        s_parse.addTransition(self._parse_done, s_mc)
        s_parse.addTransition(self._error_sig, s_error)
        s_mc.addTransition(self._mc_done, s_decide)
        s_mc.addTransition(self._error_sig, s_error)
        s_decide.addTransition(self._decided, s_finish)
        s_decide.addTransition(self._error_sig, s_error)

        s_gp.entered.connect(self._run_gp)
        s_ai.entered.connect(self._run_ai)
        s_compile.entered.connect(self._run_compile)
        s_wait_mt5.entered.connect(lambda: self.state_changed.emit("WAITING_FOR_MT5"))
        s_parse.entered.connect(self._run_parse)
        s_mc.entered.connect(self._run_mc)
        s_decide.entered.connect(self._run_decide)
        s_error.entered.connect(lambda: self.state_changed.emit("ERROR"))
        s_finish.entered.connect(lambda: self.state_changed.emit("FINISH"))

        self._machine.start()

    @Slot()
    def start_pipeline(self) -> None:
        self.state_changed.emit("INIT")
        self._start_sig.emit()

    def _start_worker(self, target, on_finish, *args):
        worker = _WorkerThread(target, *args)
        worker.finished.connect(on_finish)
        worker.error.connect(self._on_worker_error)
        worker.progress.connect(lambda msg: self.progress_updated.emit(msg, 0))
        worker.finished.connect(worker.deleteLater)
        worker.error.connect(worker.deleteLater)
        worker.start()
        return worker

    # ── GP stage ──

    def _run_gp(self) -> None:
        self.state_changed.emit("GP_RUNNING")
        self.progress_updated.emit("Running Stratevo GP evolution...", 10)
        self._start_worker(run_gp_evolution, self._on_gp_finished, self._config)

    def _on_gp_finished(self, result: StrategyJSON) -> None:
        self._strategy = result
        if result.results:
            self._strategy_result = result.results[0]
        self.progress_updated.emit("GP evolution complete", 25)
        self._gp_done.emit()

    # ── AI stage ──

    def _run_ai(self) -> None:
        self.state_changed.emit("AI_TRANSLATING")
        self.progress_updated.emit("Translating strategy via DeepSeek...", 30)
        self._start_worker(
            translate_strategy, self._on_ai_finished,
            self._strategy, self._config,
        )

    def _on_ai_finished(self, mq5_path: str) -> None:
        self._mq5_path = mq5_path
        self.progress_updated.emit(f"EA generated: {mq5_path}", 50)
        self.mq5_ready.emit(mq5_path)
        self._ai_done.emit()

    # ── Compile stage ──

    def _run_compile(self) -> None:
        self.state_changed.emit("COMPILING")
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
        self.progress_updated.emit("Compilation OK", 65)
        self._compile_pass.emit()

    def _on_compile_retry(self) -> None:
        self.progress_updated.emit(
            f"Compilation failed, retrying AI translation "
            f"({self._compilation_retries}/{self._max_compilation_retries})...",
            35,
        )
        self._compile_retry.emit()

    def _on_compile_fail(self) -> None:
        self.error_occurred.emit("Compilation failed after max retries")
        self._compile_fail.emit()

    # ── MT5 wait stage ──

    def handle_html_drop(self, html_path: str) -> None:
        """Slot for drag-drop: feed HTML path into pipeline."""
        self._html_path = html_path
        self._html_dropped.emit()

    # ── Parse stage ──

    def _run_parse(self) -> None:
        self.state_changed.emit("PARSING_REPORT")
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
        self._parse_done.emit()

    # ── MC stage ──

    def _run_mc(self) -> None:
        self.state_changed.emit("MC_TESTING")
        self.progress_updated.emit("Running Monte Carlo simulation...", 85)
        self._start_worker(
            run_mc_test, self._on_mc_finished, self._equity, self._config
        )

    def _on_mc_finished(self, mc_result) -> None:
        self._mc_result = mc_result
        self.progress_updated.emit("MC simulation complete", 95)
        self._mc_done.emit()

    # ── Decide stage ──

    def _run_decide(self) -> None:
        self.state_changed.emit("DECIDING")
        result = evaluate(
            self._mc_result, self._kpi, self._strategy_result, self._config
        )
        self._on_decision(result)

    def _on_decision(self, result: DecisionResult) -> None:
        self.progress_updated.emit(f"Decision: {result.reason}", 100)
        self.pipeline_finished.emit(result)
        self._decided.emit()

    # ── Error / Cancel ──

    @Slot(str)
    def _on_worker_error(self, msg: str) -> None:
        self.error_occurred.emit(msg)
        self._error_sig.emit()

    def cancel(self) -> None:
        self.error_occurred.emit("Pipeline cancelled by user")
        self._cancelled.emit()

    @property
    def mq5_path(self) -> str:
        return self._mq5_path
