"""
Etapa 5: Exportar.

Permite selecionar e exportar resultados.
"""

import os
from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QCheckBox,
    QFileDialog,
    QGroupBox,
    QProgressBar,
    QMessageBox,
)
from PySide6.QtCore import Qt, QThread, Signal

from agroanalise.ui.steps.base_step import BaseStep
from agroanalise.core.exporter import ExportConfig, ExportManager
from agroanalise.core.models import IndexType, Processing, Project, Zone


class ExportWorker(QThread):
    """Worker thread para exportacao."""

    progress = Signal(int, str)
    finished = Signal(dict)
    error = Signal(str)

    def __init__(
        self,
        output_dir: Path,
        project: Project,
        processing: Processing,
        config: ExportConfig,
        orthomosaic_path: Optional[Path],
        dsm_path: Optional[Path],
        index_paths: Optional[dict],
        zones_raster_path: Optional[Path],
        zones: Optional[list],
        index_type: IndexType,
    ) -> None:
        super().__init__()
        self._output_dir = output_dir
        self._project = project
        self._processing = processing
        self._config = config
        self._orthomosaic_path = orthomosaic_path
        self._dsm_path = dsm_path
        self._index_paths = index_paths
        self._zones_raster_path = zones_raster_path
        self._zones = zones
        self._index_type = index_type

    def run(self) -> None:
        try:
            manager = ExportManager()

            results = manager.export_all(
                output_dir=self._output_dir,
                project=self._project,
                processing=self._processing,
                config=self._config,
                orthomosaic_path=self._orthomosaic_path,
                dsm_path=self._dsm_path,
                index_paths=self._index_paths,
                zones_raster_path=self._zones_raster_path,
                zones=self._zones,
                index_type=self._index_type,
                progress_callback=self._on_progress,
            )

            self.finished.emit(results)

        except Exception as e:
            self.error.emit(str(e))

    def _on_progress(self, percent: int, message: str) -> None:
        self.progress.emit(percent, message)


class ExportStep(BaseStep):
    """
    Etapa de exportacao de resultados.

    Permite selecionar o que exportar e o diretorio de saida.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._output_dir: Optional[Path] = None
        self._worker: Optional[ExportWorker] = None

        # Dados do processamento (serao setados pelo controller)
        self._project: Optional[Project] = None
        self._processing: Optional[Processing] = None
        self._orthomosaic_path: Optional[Path] = None
        self._dsm_path: Optional[Path] = None
        self._index_paths: Optional[dict] = None
        self._zones_raster_path: Optional[Path] = None
        self._zones: Optional[list] = None
        self._index_type: IndexType = IndexType.NDVI

        self._setup_ui()
        self.set_complete(True)

    def _setup_ui(self) -> None:
        """Configura a interface da etapa."""
        self._add_title(
            "Exportar Resultados",
            "Selecione os resultados que deseja exportar e o diretorio de saida.",
        )

        # Grupo de opcoes de exportacao
        options_group = QGroupBox("O que exportar")
        options_layout = QVBoxLayout(options_group)

        self._ortho_check = QCheckBox("Ortomosaico (GeoTIFF)")
        self._ortho_check.setChecked(True)
        options_layout.addWidget(self._ortho_check)

        self._dsm_check = QCheckBox("Modelo Digital de Superficie - DSM (GeoTIFF)")
        self._dsm_check.setChecked(True)
        options_layout.addWidget(self._dsm_check)

        self._indices_check = QCheckBox("Mapas de Indices de Vegetacao (GeoTIFF)")
        self._indices_check.setChecked(True)
        options_layout.addWidget(self._indices_check)

        self._shapefile_check = QCheckBox("Zonas de Vigor (Shapefile)")
        self._shapefile_check.setChecked(True)
        options_layout.addWidget(self._shapefile_check)

        self._pdf_check = QCheckBox("Relatorio PDF")
        self._pdf_check.setChecked(True)
        options_layout.addWidget(self._pdf_check)

        self._layout.addWidget(options_group)

        # Grupo de destino
        dest_group = QGroupBox("Diretorio de Saida")
        dest_layout = QVBoxLayout(dest_group)

        dir_layout = QHBoxLayout()
        self._dir_label = QLabel("Nenhum diretorio selecionado")
        self._dir_label.setStyleSheet("color: #666;")
        dir_layout.addWidget(self._dir_label, 1)

        self._select_dir_btn = QPushButton("Selecionar...")
        self._select_dir_btn.clicked.connect(self._select_directory)
        dir_layout.addWidget(self._select_dir_btn)

        dest_layout.addLayout(dir_layout)

        # Info de espaco
        self._space_label = QLabel("")
        self._space_label.setStyleSheet("color: #666;")
        dest_layout.addWidget(self._space_label)

        self._layout.addWidget(dest_group)

        # Botao de exportacao
        export_layout = QHBoxLayout()

        self._export_btn = QPushButton("Exportar")
        self._export_btn.setProperty("primary", True)
        self._export_btn.clicked.connect(self._start_export)
        self._export_btn.setEnabled(False)
        export_layout.addWidget(self._export_btn)

        self._open_folder_btn = QPushButton("Abrir Pasta")
        self._open_folder_btn.clicked.connect(self._open_folder)
        self._open_folder_btn.setEnabled(False)
        export_layout.addWidget(self._open_folder_btn)

        export_layout.addStretch()

        self._layout.addLayout(export_layout)

        # Progresso
        self._progress_bar = QProgressBar()
        self._progress_bar.setVisible(False)
        self._layout.addWidget(self._progress_bar)

        self._status_label = QLabel("")
        self._layout.addWidget(self._status_label)

        self._layout.addStretch()

    def _select_directory(self) -> None:
        """Seleciona diretorio de saida."""
        directory = QFileDialog.getExistingDirectory(
            self,
            "Selecionar Diretorio de Saida",
            "",
            QFileDialog.Option.ShowDirsOnly,
        )

        if directory:
            self._output_dir = Path(directory)
            self._dir_label.setText(str(self._output_dir))
            self._dir_label.setStyleSheet("color: #333;")
            self._export_btn.setEnabled(True)

            # Verifica espaco disponivel
            self._check_disk_space()

    def _check_disk_space(self) -> None:
        """Verifica espaco em disco."""
        if not self._output_dir:
            return

        manager = ExportManager()

        # Estima tamanho necessario
        index_paths = list(self._index_paths.values()) if self._index_paths else []
        estimated_mb = manager.estimate_export_size(
            self._orthomosaic_path,
            self._dsm_path,
            index_paths,
        )

        # Verifica disponivel
        sufficient, available_mb = manager.check_disk_space(
            self._output_dir, estimated_mb
        )

        if sufficient:
            self._space_label.setText(
                f"Espaco necessario: ~{estimated_mb:.1f} MB | "
                f"Disponivel: {available_mb:.1f} MB"
            )
            self._space_label.setStyleSheet("color: #2E7D32;")
        else:
            self._space_label.setText(
                f"Espaco insuficiente! Necessario: ~{estimated_mb:.1f} MB | "
                f"Disponivel: {available_mb:.1f} MB"
            )
            self._space_label.setStyleSheet("color: #d32f2f;")

    def set_export_data(
        self,
        project: Optional[Project] = None,
        processing: Optional[Processing] = None,
        orthomosaic_path: Optional[Path] = None,
        dsm_path: Optional[Path] = None,
        index_paths: Optional[dict] = None,
        zones_raster_path: Optional[Path] = None,
        zones: Optional[list] = None,
        index_type: IndexType = IndexType.NDVI,
        analyze_data: Optional[dict] = None,
    ) -> None:
        """Define dados para exportacao."""
        # Se recebeu analyze_data, extrai os dados dele
        if analyze_data:
            index_type = analyze_data.get('index_type', IndexType.NDVI)
            zones = analyze_data.get('zones', [])

        self._project = project
        self._processing = processing
        self._orthomosaic_path = orthomosaic_path
        self._dsm_path = dsm_path
        self._index_paths = index_paths
        self._zones_raster_path = zones_raster_path
        self._zones = zones
        self._index_type = index_type

        # Atualiza checkboxes baseado na disponibilidade
        self._ortho_check.setEnabled(orthomosaic_path is not None)
        self._dsm_check.setEnabled(dsm_path is not None)
        self._indices_check.setEnabled(index_paths is not None)
        self._shapefile_check.setEnabled(
            zones_raster_path is not None and zones is not None
        )

    def _start_export(self) -> None:
        """Inicia exportacao."""
        if not self._output_dir:
            QMessageBox.warning(
                self,
                "Diretorio nao selecionado",
                "Selecione um diretorio de saida.",
            )
            return

        # Monta configuracao
        config = ExportConfig(
            export_orthomosaic=self._ortho_check.isChecked() and self._ortho_check.isEnabled(),
            export_dsm=self._dsm_check.isChecked() and self._dsm_check.isEnabled(),
            export_indices=self._indices_check.isChecked() and self._indices_check.isEnabled(),
            export_zones_shapefile=self._shapefile_check.isChecked() and self._shapefile_check.isEnabled(),
            export_pdf_report=self._pdf_check.isChecked(),
        )

        # Cria objetos padrão se não existirem
        project = self._project or Project(name="AgroAnalise Export")
        processing = self._processing or Processing()

        # Desabilita controles
        self._export_btn.setEnabled(False)
        self._select_dir_btn.setEnabled(False)
        self._progress_bar.setVisible(True)
        self._progress_bar.setValue(0)

        # Inicia worker
        self._worker = ExportWorker(
            self._output_dir,
            project,
            processing,
            config,
            self._orthomosaic_path,
            self._dsm_path,
            self._index_paths,
            self._zones_raster_path,
            self._zones,
            self._index_type,
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self._on_error)
        self._worker.start()

    def _on_progress(self, percent: int, message: str) -> None:
        """Atualiza progresso."""
        self._progress_bar.setValue(percent)
        self._status_label.setText(message)

    def _on_finished(self, results: dict) -> None:
        """Processa resultado da exportacao."""
        self._progress_bar.setVisible(False)
        self._export_btn.setEnabled(True)
        self._select_dir_btn.setEnabled(True)
        self._open_folder_btn.setEnabled(True)

        # Conta sucessos e falhas
        successes = sum(1 for v in results.values() if v)
        failures = sum(1 for v in results.values() if not v)

        if failures == 0:
            self._status_label.setText(
                f"Exportacao concluida com sucesso! {successes} arquivos exportados."
            )
            self._status_label.setStyleSheet("color: #2E7D32; font-weight: bold;")

            QMessageBox.information(
                self,
                "Exportacao Concluida",
                f"Todos os {successes} arquivos foram exportados com sucesso!\n\n"
                f"Local: {self._output_dir}",
            )
        else:
            self._status_label.setText(
                f"Exportacao parcial: {successes} sucessos, {failures} falhas."
            )
            self._status_label.setStyleSheet("color: #ff9800; font-weight: bold;")

            QMessageBox.warning(
                self,
                "Exportacao Parcial",
                f"Alguns arquivos nao puderam ser exportados.\n\n"
                f"Sucessos: {successes}\nFalhas: {failures}",
            )

    def _on_error(self, error: str) -> None:
        """Trata erro de exportacao."""
        self._progress_bar.setVisible(False)
        self._export_btn.setEnabled(True)
        self._select_dir_btn.setEnabled(True)

        self._status_label.setText("Erro na exportacao")
        self._status_label.setStyleSheet("color: #d32f2f;")

        QMessageBox.critical(
            self,
            "Erro na Exportacao",
            f"Ocorreu um erro durante a exportacao:\n\n{error}",
        )

    def _open_folder(self) -> None:
        """Abre pasta de saida no explorador de arquivos."""
        if self._output_dir and self._output_dir.exists():
            import subprocess
            import sys

            if sys.platform == "win32":
                os.startfile(self._output_dir)
            elif sys.platform == "darwin":
                subprocess.run(["open", str(self._output_dir)])
            else:
                subprocess.run(["xdg-open", str(self._output_dir)])

    def get_data(self) -> dict:
        """Retorna dados coletados na etapa."""
        return {
            "output_dir": self._output_dir,
            "exported": True if self._open_folder_btn.isEnabled() else False,
        }
