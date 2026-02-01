"""
Classe base para as etapas do wizard.
"""

from typing import Optional

from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
from PySide6.QtCore import Signal
from PySide6.QtGui import QFont


class BaseStep(QWidget):
    """
    Classe base para etapas do wizard.

    Define a interface comum que todas as etapas devem implementar.
    """

    # Sinal emitido quando a etapa esta completa e pode avancar
    step_completed = Signal(bool)

    # Sinal para log/status
    status_updated = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._is_complete = False
        self._setup_base_ui()

    def _setup_base_ui(self) -> None:
        """Configura a estrutura base da etapa."""
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(16)

    def _add_title(self, title: str, subtitle: str = "") -> None:
        """
        Adiciona titulo e subtitulo a etapa.

        Args:
            title: Titulo principal
            subtitle: Subtitulo/descricao
        """
        title_label = QLabel(title)
        title_label.setFont(QFont("", 16, QFont.Weight.Bold))
        self._layout.addWidget(title_label)

        if subtitle:
            subtitle_label = QLabel(subtitle)
            subtitle_label.setStyleSheet("color: #666;")
            subtitle_label.setWordWrap(True)
            self._layout.addWidget(subtitle_label)

    def is_complete(self) -> bool:
        """Retorna se a etapa esta completa."""
        return self._is_complete

    def set_complete(self, complete: bool) -> None:
        """Define o estado de completude da etapa."""
        self._is_complete = complete
        self.step_completed.emit(complete)

    def validate(self) -> bool:
        """
        Valida a etapa antes de avancar.

        Deve ser sobrescrito pelas subclasses.

        Returns:
            True se a etapa esta valida
        """
        return self._is_complete

    def on_enter(self) -> None:
        """
        Chamado quando a etapa se torna ativa.

        Pode ser sobrescrito para inicializacao.
        """
        pass

    def on_leave(self) -> None:
        """
        Chamado quando a etapa vai ser deixada.

        Pode ser sobrescrito para limpeza.
        """
        pass

    def get_data(self) -> dict:
        """
        Retorna os dados coletados na etapa.

        Deve ser sobrescrito pelas subclasses.

        Returns:
            Dicionario com dados da etapa
        """
        return {}
