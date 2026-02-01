"""
Etapa 1: Importar Imagens.

Permite selecionar pasta com imagens e visualiza status GPS.
"""

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QMessageBox,
    QGroupBox,
    QProgressBar,
)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon, QColor

from agroanalise.ui.steps.base_step import BaseStep
from agroanalise.core.image_importer import ImageImporter, ImageValidator
from agroanalise.core.models import ImageInfo


class ImportWorker(QThread):
    """Worker thread para importacao de imagens."""

    progress = Signal(int, int)  # current, total
    finished = Signal(list, list)  # valid, invalid
    error = Signal(str)

    def __init__(self, folder_path: Path) -> None:
        super().__init__()
        self._folder_path = folder_path
        self._importer = ImageImporter()

    def run(self) -> None:
        try:
            valid, invalid = self._importer.scan_folder(
                self._folder_path,
                recursive=True,
                progress_callback=self._on_progress,
            )
            self.finished.emit(valid, invalid)
        except Exception as e:
            self.error.emit(str(e))

    def _on_progress(self, current: int, total: int) -> None:
        self.progress.emit(current, total)


class ImportStep(BaseStep):
    """
    Etapa de importacao de imagens.

    Permite selecionar uma pasta com imagens de drone
    e valida os metadados GPS.
    """

    MIN_IMAGES = 3  # Minimo de imagens para processamento

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._folder_path: Optional[Path] = None
        self._valid_images: list[ImageInfo] = []
        self._invalid_images: list[ImageInfo] = []
        self._worker: Optional[ImportWorker] = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Configura a interface da etapa."""
        self._add_title(
            "Importar Imagens",
            "Selecione a pasta contendo as imagens do voo do drone. "
            "O sistema ira validar os metadados GPS de cada imagem.",
        )

        # Grupo de selecao de pasta
        folder_group = QGroupBox("Pasta de Imagens")
        folder_layout = QHBoxLayout(folder_group)

        self._folder_label = QLabel("Nenhuma pasta selecionada")
        self._folder_label.setStyleSheet("color: #666;")
        folder_layout.addWidget(self._folder_label, 1)

        self._select_btn = QPushButton("Selecionar Pasta...")
        self._select_btn.clicked.connect(self._select_folder)
        folder_layout.addWidget(self._select_btn)

        self._layout.addWidget(folder_group)

        # Barra de progresso
        self._progress_bar = QProgressBar()
        self._progress_bar.setVisible(False)
        self._layout.addWidget(self._progress_bar)

        # Contador de imagens
        self._counter_label = QLabel("")
        self._counter_label.setStyleSheet("font-weight: bold;")
        self._layout.addWidget(self._counter_label)

        # Lista de imagens
        images_group = QGroupBox("Imagens Encontradas")
        images_layout = QVBoxLayout(images_group)

        self._images_list = QListWidget()
        self._images_list.setAlternatingRowColors(True)
        images_layout.addWidget(self._images_list)

        self._layout.addWidget(images_group, 1)

        # Avisos
        self._warning_label = QLabel("")
        self._warning_label.setStyleSheet("color: #ff9800; font-weight: bold;")
        self._warning_label.setWordWrap(True)
        self._warning_label.setVisible(False)
        self._layout.addWidget(self._warning_label)

    def _select_folder(self) -> None:
        """Abre dialogo para selecionar pasta."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Selecionar Pasta de Imagens",
            "",
            QFileDialog.Option.ShowDirsOnly,
        )

        if folder:
            self._folder_path = Path(folder)
            self._folder_label.setText(str(self._folder_path))
            self._folder_label.setStyleSheet("color: #333;")
            self._start_import()

    def _start_import(self) -> None:
        """Inicia a importacao de imagens."""
        if not self._folder_path:
            return

        # Limpa estado anterior
        self._images_list.clear()
        self._valid_images = []
        self._invalid_images = []
        self._counter_label.setText("")
        self._warning_label.setVisible(False)
        self.set_complete(False)

        # Mostra progresso
        self._progress_bar.setVisible(True)
        self._progress_bar.setValue(0)
        self._select_btn.setEnabled(False)

        # Inicia worker
        self._worker = ImportWorker(self._folder_path)
        self._worker.progress.connect(self._on_import_progress)
        self._worker.finished.connect(self._on_import_finished)
        self._worker.error.connect(self._on_import_error)
        self._worker.start()

    def _on_import_progress(self, current: int, total: int) -> None:
        """Atualiza progresso da importacao."""
        self._progress_bar.setMaximum(total)
        self._progress_bar.setValue(current)

    def _on_import_finished(
        self, valid: list[ImageInfo], invalid: list[ImageInfo]
    ) -> None:
        """Processa resultado da importacao."""
        self._progress_bar.setVisible(False)
        self._select_btn.setEnabled(True)

        self._valid_images = valid
        self._invalid_images = invalid

        # Popula lista
        for img in valid:
            item = QListWidgetItem()
            if img.has_gps:
                item.setText(f"[GPS] {img.filename}")
                item.setForeground(QColor("#2E7D32"))
            else:
                item.setText(f"[SEM GPS] {img.filename}")
                item.setForeground(QColor("#ff9800"))
            self._images_list.addItem(item)

        for img in invalid:
            item = QListWidgetItem()
            item.setText(f"[INVALIDO] {img.filename} - {img.validation_message}")
            item.setForeground(QColor("#d32f2f"))
            self._images_list.addItem(item)

        # Atualiza contador
        total = len(valid) + len(invalid)
        with_gps = sum(1 for img in valid if img.has_gps)
        without_gps = len(valid) - with_gps

        self._counter_label.setText(
            f"{len(valid)} imagens validas de {total} total "
            f"({with_gps} com GPS, {without_gps} sem GPS)"
        )

        # Verifica avisos
        if without_gps > 0:
            self._warning_label.setText(
                f"Atencao: {without_gps} imagens nao possuem dados GPS. "
                "O georreferenciamento pode ser impreciso."
            )
            self._warning_label.setVisible(True)

            # Mostra alerta
            QMessageBox.warning(
                self,
                "Imagens sem GPS",
                f"{without_gps} imagens nao possuem dados GPS.\n\n"
                "O processamento ira continuar, mas o georreferenciamento "
                "pode ser impreciso.\n\n"
                "Para melhores resultados, use imagens com metadados GPS.",
            )

        # Verifica minimo de imagens
        if len(valid) >= self.MIN_IMAGES:
            self.set_complete(True)
        else:
            self._warning_label.setText(
                f"Minimo de {self.MIN_IMAGES} imagens necessario. "
                f"Encontradas apenas {len(valid)}."
            )
            self._warning_label.setVisible(True)
            self._warning_label.setStyleSheet("color: #d32f2f; font-weight: bold;")

    def _on_import_error(self, error: str) -> None:
        """Trata erro de importacao."""
        self._progress_bar.setVisible(False)
        self._select_btn.setEnabled(True)

        QMessageBox.critical(
            self,
            "Erro na Importacao",
            f"Ocorreu um erro ao importar as imagens:\n\n{error}",
        )

    def validate(self) -> bool:
        """Valida se a etapa esta completa."""
        if len(self._valid_images) < self.MIN_IMAGES:
            QMessageBox.warning(
                self,
                "Imagens Insuficientes",
                f"Sao necessarias pelo menos {self.MIN_IMAGES} imagens "
                "para o processamento.",
            )
            return False
        return True

    def get_data(self) -> dict:
        """Retorna dados coletados na etapa."""
        return {
            "folder_path": self._folder_path,
            "valid_images": self._valid_images,
            "invalid_images": self._invalid_images,
            "images_with_gps": sum(1 for img in self._valid_images if img.has_gps),
        }
