"""
Etapa 3: Processar.

Executa o processamento ODM e mostra progresso.
"""

from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QProgressBar,
    QPlainTextEdit,
    QGroupBox,
    QMessageBox,
)
from PySide6.QtCore import Qt, QThread, Signal, QTimer

from agroanalise.ui.steps.base_step import BaseStep
from agroanalise.core.odm_processor import (
    DockerChecker,
    ODMProcessor,
    ODMOptions,
    ProcessingResult,
)


class ProcessingWorker(QThread):
    """Worker thread para processamento ODM."""

    progress = Signal(int, str)  # percent, message
    log_updated = Signal(str)
    finished = Signal(object)  # ProcessingResult
    error = Signal(str)

    def __init__(
        self,
        image_folder: Path,
        output_folder: Path,
        options: ODMOptions,
    ) -> None:
        super().__init__()
        self._image_folder = image_folder
        self._output_folder = output_folder
        self._options = options
        self._processor = ODMProcessor(use_docker_direct=True)

    def run(self) -> None:
        try:
            # Verifica disponibilidade
            available, msg = self._processor.check_availability()
            if not available:
                self.error.emit(f"ODM nao disponivel: {msg}")
                return

            self.log_updated.emit("Iniciando processamento ODM...")

            result = self._processor.process(
                self._image_folder,
                self._output_folder,
                self._options,
                progress_callback=self._on_progress,
            )

            self.finished.emit(result)

        except Exception as e:
            self.error.emit(str(e))

    def _on_progress(self, percent: int, message: str) -> None:
        self.progress.emit(percent, message)
        self.log_updated.emit(message)

    def cancel(self) -> None:
        self._processor.cancel()


class ProcessStep(BaseStep):
    """
    Etapa de processamento.

    Executa o pipeline ODM e mostra progresso em tempo real.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._worker: Optional[ProcessingWorker] = None
        self._result: Optional[ProcessingResult] = None
        self._start_time: Optional[datetime] = None
        self._elapsed_timer: Optional[QTimer] = None
        self._image_folder: Optional[Path] = None
        self._output_folder: Optional[Path] = None
        self._options: Optional[ODMOptions] = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Configura a interface da etapa."""
        self._add_title(
            "Processar Imagens",
            "O processamento ira gerar o ortomosaico e modelo digital de superficie (DSM).",
        )

        # Status do Docker
        docker_group = QGroupBox("Status do Sistema")
        docker_layout = QVBoxLayout(docker_group)

        self._docker_status = QLabel("Verificando Docker...")
        docker_layout.addWidget(self._docker_status)

        self._check_btn = QPushButton("Verificar Novamente")
        self._check_btn.clicked.connect(self._check_docker)
        docker_layout.addWidget(self._check_btn)

        self._layout.addWidget(docker_group)

        # Controles de processamento
        controls_layout = QHBoxLayout()

        self._start_btn = QPushButton("Iniciar Processamento")
        self._start_btn.setProperty("primary", True)
        self._start_btn.clicked.connect(self._start_processing)
        self._start_btn.setEnabled(False)
        controls_layout.addWidget(self._start_btn)

        self._cancel_btn = QPushButton("Cancelar")
        self._cancel_btn.clicked.connect(self._cancel_processing)
        self._cancel_btn.setEnabled(False)
        controls_layout.addWidget(self._cancel_btn)

        controls_layout.addStretch()

        self._layout.addLayout(controls_layout)

        # Progresso
        progress_group = QGroupBox("Progresso")
        progress_layout = QVBoxLayout(progress_group)

        self._progress_bar = QProgressBar()
        self._progress_bar.setMinimum(0)
        self._progress_bar.setMaximum(100)
        progress_layout.addWidget(self._progress_bar)

        time_layout = QHBoxLayout()
        self._elapsed_label = QLabel("Tempo decorrido: --:--")
        time_layout.addWidget(self._elapsed_label)

        self._status_label = QLabel("")
        self._status_label.setStyleSheet("color: #666;")
        time_layout.addWidget(self._status_label, 1)

        progress_layout.addLayout(time_layout)

        self._layout.addWidget(progress_group)

        # Log
        log_group = QGroupBox("Log do Processamento")
        log_layout = QVBoxLayout(log_group)

        self._log_text = QPlainTextEdit()
        self._log_text.setReadOnly(True)
        self._log_text.setMaximumBlockCount(1000)
        self._log_text.setStyleSheet("font-family: monospace;")
        log_layout.addWidget(self._log_text)

        self._layout.addWidget(log_group, 1)

    def _check_docker(self) -> None:
        """Verifica status do Docker e ODM."""
        self._docker_status.setText("Verificando...")
        self._docker_status.setStyleSheet("")

        checker = DockerChecker()
        ok, messages = checker.check_all()

        if ok:
            self._docker_status.setText("Docker e ODM disponiveis")
            self._docker_status.setStyleSheet("color: #2E7D32; font-weight: bold;")
            self._start_btn.setEnabled(True)
        else:
            self._docker_status.setText("\n".join(messages))
            self._docker_status.setStyleSheet("color: #d32f2f;")
            self._start_btn.setEnabled(False)

    def set_processing_params(
        self,
        image_folder: Path,
        output_folder: Path,
        options: ODMOptions,
    ) -> None:
        """Define parametros do processamento."""
        self._image_folder = image_folder
        self._output_folder = output_folder
        self._options = options

    def on_enter(self) -> None:
        """Chamado ao entrar na etapa."""
        self._check_docker()

    def _start_processing(self) -> None:
        """Inicia o processamento."""
        if not self._image_folder or not self._output_folder or not self._options:
            QMessageBox.warning(
                self,
                "Configuracao Incompleta",
                "Parametros de processamento nao configurados.",
            )
            return

        # Limpa estado
        self._log_text.clear()
        self._progress_bar.setValue(0)
        self.set_complete(False)
        self._result = None

        # Atualiza UI
        self._start_btn.setEnabled(False)
        self._cancel_btn.setEnabled(True)

        # Inicia timer de tempo decorrido
        self._start_time = datetime.now()
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.timeout.connect(self._update_elapsed)
        self._elapsed_timer.start(1000)

        # Inicia worker
        self._worker = ProcessingWorker(
            self._image_folder,
            self._output_folder,
            self._options,
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.log_updated.connect(self._on_log)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self._on_error)
        self._worker.start()

        self._log_text.appendPlainText("Processamento iniciado...")

    def _cancel_processing(self) -> None:
        """Cancela o processamento."""
        if self._worker:
            reply = QMessageBox.question(
                self,
                "Cancelar Processamento",
                "Deseja realmente cancelar o processamento?\n"
                "Todo o progresso sera perdido.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )

            if reply == QMessageBox.StandardButton.Yes:
                self._worker.cancel()
                self._log_text.appendPlainText("Cancelando processamento...")

    def _update_elapsed(self) -> None:
        """Atualiza label de tempo decorrido."""
        if self._start_time:
            elapsed = datetime.now() - self._start_time
            minutes = int(elapsed.total_seconds() // 60)
            seconds = int(elapsed.total_seconds() % 60)
            self._elapsed_label.setText(f"Tempo decorrido: {minutes:02d}:{seconds:02d}")

    def _on_progress(self, percent: int, message: str) -> None:
        """Atualiza progresso."""
        self._progress_bar.setValue(percent)
        self._status_label.setText(message[:80])

    def _on_log(self, message: str) -> None:
        """Adiciona mensagem ao log."""
        self._log_text.appendPlainText(message)

    def _on_finished(self, result: ProcessingResult) -> None:
        """Processa resultado do processamento."""
        self._stop_processing()
        self._result = result

        if result.success:
            self._log_text.appendPlainText("\nProcessamento concluido com sucesso!")
            self._log_text.appendPlainText(f"Ortomosaico: {result.orthomosaic_path}")
            if result.dsm_path:
                self._log_text.appendPlainText(f"DSM: {result.dsm_path}")

            self._status_label.setText("Processamento concluido!")
            self._status_label.setStyleSheet("color: #2E7D32; font-weight: bold;")

            self.set_complete(True)
        else:
            self._log_text.appendPlainText(f"\nErro: {result.error_message}")
            self._status_label.setText("Processamento falhou")
            self._status_label.setStyleSheet("color: #d32f2f; font-weight: bold;")

            QMessageBox.critical(
                self,
                "Erro no Processamento",
                f"O processamento falhou:\n\n{result.error_message}",
            )

    def _on_error(self, error: str) -> None:
        """Trata erro do worker."""
        self._stop_processing()

        self._log_text.appendPlainText(f"\nErro: {error}")
        self._status_label.setText("Erro no processamento")
        self._status_label.setStyleSheet("color: #d32f2f;")

        QMessageBox.critical(
            self,
            "Erro",
            f"Ocorreu um erro durante o processamento:\n\n{error}",
        )

    def _stop_processing(self) -> None:
        """Para o processamento e limpa recursos."""
        if self._elapsed_timer:
            self._elapsed_timer.stop()

        self._start_btn.setEnabled(True)
        self._cancel_btn.setEnabled(False)
        self._worker = None

    def get_data(self) -> dict:
        """Retorna dados coletados na etapa."""
        return {
            "result": self._result,
            "orthomosaic_path": (
                Path(self._result.orthomosaic_path) if self._result else None
            ),
            "dsm_path": (
                Path(self._result.dsm_path) if self._result and self._result.dsm_path else None
            ),
        }
