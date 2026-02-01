"""
Etapa 4: Analisar/Visualizar.

Visualizacao interativa de mapas e indices com Matplotlib.
"""

from pathlib import Path
from typing import Optional

import numpy as np
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QComboBox,
    QSlider,
    QGroupBox,
    QTableWidget,
    QTableWidgetItem,
    QSplitter,
    QHeaderView,
    QMessageBox,
)
from PySide6.QtCore import Qt, QThread, Signal

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure
from matplotlib.colors import Normalize
import matplotlib.pyplot as plt

from agroanalise.ui.steps.base_step import BaseStep
from agroanalise.core.index_calculator import IndexCalculator, IndexResult, ZoneSegmenter
from agroanalise.core.models import IndexType, Zone


class CalculationWorker(QThread):
    """Worker thread para calculo de indices."""

    progress = Signal(int, str)
    finished = Signal(object, object, object)  # IndexResult, segmentation_data, index_path
    error = Signal(str)

    def __init__(
        self,
        raster_path: Path,
        index_type: IndexType,
    ) -> None:
        super().__init__()
        self._raster_path = raster_path
        self._index_type = index_type

    def run(self) -> None:
        try:
            calculator = IndexCalculator()
            calculator.load_raster(self._raster_path)

            result = calculator.calculate_index(
                self._index_type,
                progress_callback=self._on_progress,
            )

            # Salva o índice como GeoTIFF
            output_dir = self._raster_path.parent.parent / "indices"
            output_dir.mkdir(parents=True, exist_ok=True)
            index_path = output_dir / f"{self._index_type.value.lower()}.tif"
            calculator.save_index(result, index_path, self._index_type)

            # Segmenta
            segmenter = ZoneSegmenter(num_classes=5)
            segmented = segmenter.segment(result)
            zones = segmenter.calculate_zone_statistics(result, segmented)

            calculator.close()

            self.finished.emit(result, (segmented, zones, segmenter.get_thresholds()), index_path)

        except Exception as e:
            self.error.emit(str(e))

    def _on_progress(self, percent: int, message: str) -> None:
        self.progress.emit(percent, message)


class AnalyzeStep(BaseStep):
    """
    Etapa de analise e visualizacao.

    Permite visualizar ortomosaico e indices com overlay.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._orthomosaic_path: Optional[Path] = None
        self._current_result: Optional[IndexResult] = None
        self._current_segmented: Optional[np.ndarray] = None
        self._current_zones: list[Zone] = []
        self._current_thresholds: list[float] = []
        self._current_index_path: Optional[Path] = None
        self._worker: Optional[CalculationWorker] = None
        self._setup_ui()
        self.set_complete(True)

    def _setup_ui(self) -> None:
        """Configura a interface da etapa."""
        self._add_title(
            "Analisar e Visualizar",
            "Visualize o ortomosaico e os indices de vegetacao calculados.",
        )

        # Splitter principal
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Painel esquerdo - Controles
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 8, 0)

        # Selecao de indice
        index_group = QGroupBox("Indice de Vegetacao")
        index_layout = QVBoxLayout(index_group)

        self._index_combo = QComboBox()
        self._index_combo.addItem("NDVI", IndexType.NDVI)
        self._index_combo.addItem("SAVI", IndexType.SAVI)
        self._index_combo.addItem("GNDVI", IndexType.GNDVI)
        self._index_combo.currentIndexChanged.connect(self._on_index_changed)
        index_layout.addWidget(self._index_combo)

        self._calc_btn = QPushButton("Calcular Indice")
        self._calc_btn.clicked.connect(self._calculate_index)
        index_layout.addWidget(self._calc_btn)

        left_layout.addWidget(index_group)

        # Controles de visualizacao
        viz_group = QGroupBox("Visualizacao")
        viz_layout = QVBoxLayout(viz_group)

        # Transparencia
        viz_layout.addWidget(QLabel("Transparencia do indice:"))
        self._alpha_slider = QSlider(Qt.Orientation.Horizontal)
        self._alpha_slider.setRange(0, 100)
        self._alpha_slider.setValue(70)
        self._alpha_slider.valueChanged.connect(self._update_display)
        viz_layout.addWidget(self._alpha_slider)

        # Brilho
        viz_layout.addWidget(QLabel("Brilho:"))
        self._brightness_slider = QSlider(Qt.Orientation.Horizontal)
        self._brightness_slider.setRange(-50, 50)
        self._brightness_slider.setValue(0)
        self._brightness_slider.valueChanged.connect(self._update_display)
        viz_layout.addWidget(self._brightness_slider)

        # Contraste
        viz_layout.addWidget(QLabel("Contraste:"))
        self._contrast_slider = QSlider(Qt.Orientation.Horizontal)
        self._contrast_slider.setRange(50, 150)
        self._contrast_slider.setValue(100)
        self._contrast_slider.valueChanged.connect(self._update_display)
        viz_layout.addWidget(self._contrast_slider)

        left_layout.addWidget(viz_group)

        # Tabela de zonas
        zones_group = QGroupBox("Zonas de Vigor")
        zones_layout = QVBoxLayout(zones_group)

        self._zones_table = QTableWidget()
        self._zones_table.setColumnCount(4)
        self._zones_table.setHorizontalHeaderLabels(
            ["Zona", "Area (ha)", "%", "Media"]
        )
        self._zones_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self._zones_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        zones_layout.addWidget(self._zones_table)

        left_layout.addWidget(zones_group)

        left_layout.addStretch()
        splitter.addWidget(left_panel)

        # Painel direito - Canvas
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(8, 0, 0, 0)

        # Figura Matplotlib
        self._figure = Figure(figsize=(8, 6), dpi=100)
        self._canvas = FigureCanvas(self._figure)
        self._toolbar = NavigationToolbar(self._canvas, self)

        right_layout.addWidget(self._toolbar)
        right_layout.addWidget(self._canvas, 1)

        splitter.addWidget(right_panel)

        # Proporcao do splitter
        splitter.setSizes([300, 700])

        self._layout.addWidget(splitter, 1)

    def set_orthomosaic_path(self, path: Path) -> None:
        """Define o caminho do ortomosaico."""
        self._orthomosaic_path = path

    def set_result_paths(self, orthomosaic_path: Optional[Path], dsm_path: Optional[Path] = None) -> None:
        """Define os caminhos dos resultados do processamento."""
        if orthomosaic_path:
            self._orthomosaic_path = Path(orthomosaic_path) if isinstance(orthomosaic_path, str) else orthomosaic_path

    def on_enter(self) -> None:
        """Chamado ao entrar na etapa."""
        # Garante que a etapa está marcada como completa
        self.set_complete(True)
        if self._orthomosaic_path:
            self._calculate_index()

    def _on_index_changed(self, index: int) -> None:
        """Callback quando indice selecionado muda."""
        pass  # Recalcula quando usuario clica no botao

    def _calculate_index(self) -> None:
        """Inicia calculo do indice selecionado."""
        if not self._orthomosaic_path:
            QMessageBox.warning(
                self,
                "Ortomosaico nao disponivel",
                "O ortomosaico nao foi processado ainda.",
            )
            return

        index_type = self._index_combo.currentData()

        self._calc_btn.setEnabled(False)
        self._calc_btn.setText("Calculando...")

        self._worker = CalculationWorker(self._orthomosaic_path, index_type)
        self._worker.finished.connect(self._on_calculation_finished)
        self._worker.error.connect(self._on_calculation_error)
        self._worker.start()

    def _on_calculation_finished(
        self, result: IndexResult, segmentation_data: tuple, index_path: Path
    ) -> None:
        """Processa resultado do calculo."""
        self._calc_btn.setEnabled(True)
        self._calc_btn.setText("Calcular Indice")

        self._current_result = result
        segmented, zones, thresholds = segmentation_data
        self._current_segmented = segmented
        self._current_zones = zones
        self._current_thresholds = thresholds
        self._current_index_path = index_path

        # Atualiza tabela de zonas
        self._update_zones_table()

        # Atualiza visualizacao
        self._update_display()

    def _on_calculation_error(self, error: str) -> None:
        """Trata erro de calculo."""
        self._calc_btn.setEnabled(True)
        self._calc_btn.setText("Calcular Indice")

        QMessageBox.critical(
            self,
            "Erro no Calculo",
            f"Erro ao calcular indice:\n\n{error}",
        )

    def _update_zones_table(self) -> None:
        """Atualiza tabela com estatisticas das zonas."""
        self._zones_table.setRowCount(len(self._current_zones))

        zone_names = ["Critico", "Baixo", "Medio", "Alto", "Otimo"]
        zone_colors = ["#D32F2F", "#FF9800", "#FFEB3B", "#8BC34A", "#2E7D32"]

        for i, zone in enumerate(self._current_zones):
            # Nome da zona
            name_item = QTableWidgetItem(zone_names[i] if i < len(zone_names) else "")
            name_item.setBackground(Qt.GlobalColor.transparent)
            self._zones_table.setItem(i, 0, name_item)

            # Area
            self._zones_table.setItem(
                i, 1, QTableWidgetItem(f"{zone.area_hectares:.2f}")
            )

            # Porcentagem
            self._zones_table.setItem(
                i, 2, QTableWidgetItem(f"{zone.percentage:.1f}%")
            )

            # Media
            self._zones_table.setItem(
                i, 3, QTableWidgetItem(f"{zone.mean_value:.3f}")
            )

    def _update_display(self) -> None:
        """Atualiza a visualizacao do mapa."""
        if self._current_result is None:
            return

        self._figure.clear()
        ax = self._figure.add_subplot(111)

        # Obtem dados
        data = self._current_result.data.copy()

        # Aplica brilho e contraste
        # brightness_slider: range -50 to 50, valor 0 = sem mudança
        brightness = self._brightness_slider.value() / 100.0  # -0.5 a 0.5
        # contrast_slider: range 50 to 150, valor 100 = sem mudança
        contrast = self._contrast_slider.value() / 100.0  # 0.5 a 1.5

        # Aplica ajustes
        data = data * contrast + brightness
        data = np.clip(data, -1, 1)  # Garante que fica no range

        # Aplica transparencia
        alpha = self._alpha_slider.value() / 100.0

        # Plot do indice
        im = ax.imshow(
            data,
            cmap="RdYlGn",
            vmin=-1,
            vmax=1,
            alpha=alpha,
        )

        # Colorbar
        cbar = self._figure.colorbar(im, ax=ax, shrink=0.8)
        cbar.set_label(self._index_combo.currentText())

        # Estatisticas
        ax.set_title(
            f"{self._index_combo.currentText()} - "
            f"Min: {self._current_result.min_value:.3f}, "
            f"Max: {self._current_result.max_value:.3f}, "
            f"Media: {self._current_result.mean_value:.3f}"
        )

        ax.axis("off")
        self._figure.tight_layout()
        self._canvas.draw()

    def get_data(self) -> dict:
        """Retorna dados coletados na etapa."""
        return {
            "index_type": self._index_combo.currentData(),
            "index_result": self._current_result,
            "segmented": self._current_segmented,
            "zones": self._current_zones,
            "thresholds": self._current_thresholds,
            "index_path": self._current_index_path,
        }
