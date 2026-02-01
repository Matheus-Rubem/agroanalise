"""
Ponto de entrada principal do AgroAnalise.

Inicializa a aplicacao PySide6 com configuracoes de estilo
e tema personalizados.
"""

import sys
import logging
from typing import Optional

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPalette, QColor, QFont
from PySide6.QtCore import Qt

from agroanalise.core.config import Config
from agroanalise.ui.main_window import MainWindow


def setup_application_style(app: QApplication, config: Config) -> None:
    """
    Configura o estilo visual da aplicacao.

    Args:
        app: Instancia do QApplication
        config: Instancia de configuracao
    """
    # Usa estilo nativo do sistema
    app.setStyle("Fusion")

    # Configura a paleta de cores com verde agricola
    palette = QPalette()
    primary_color = QColor(config.primary_color)

    # Cores base
    palette.setColor(QPalette.ColorRole.Window, QColor(250, 250, 250))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(33, 33, 33))
    palette.setColor(QPalette.ColorRole.Base, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(245, 245, 245))
    palette.setColor(QPalette.ColorRole.Text, QColor(33, 33, 33))
    palette.setColor(QPalette.ColorRole.Button, QColor(240, 240, 240))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(33, 33, 33))

    # Cores de destaque usando verde agricola
    palette.setColor(QPalette.ColorRole.Highlight, primary_color)
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.Link, primary_color)

    app.setPalette(palette)

    # Configura fonte padrao
    font = QFont()
    font.setPointSize(config.font_size)
    app.setFont(font)

    # Stylesheet global para elementos especificos
    stylesheet = f"""
        QPushButton {{
            padding: 8px 16px;
            border-radius: 4px;
            border: 1px solid #ccc;
            background-color: #f0f0f0;
        }}

        QPushButton:hover {{
            background-color: #e0e0e0;
        }}

        QPushButton:pressed {{
            background-color: #d0d0d0;
        }}

        QPushButton[primary="true"] {{
            background-color: {config.primary_color};
            color: white;
            border: none;
        }}

        QPushButton[primary="true"]:hover {{
            background-color: #1B5E20;
        }}

        QPushButton[primary="true"]:disabled {{
            background-color: #A5D6A7;
        }}

        QProgressBar {{
            border: 1px solid #ccc;
            border-radius: 4px;
            text-align: center;
            height: 24px;
        }}

        QProgressBar::chunk {{
            background-color: {config.primary_color};
            border-radius: 3px;
        }}

        QGroupBox {{
            font-weight: bold;
            border: 1px solid #ccc;
            border-radius: 4px;
            margin-top: 12px;
            padding-top: 8px;
        }}

        QGroupBox::title {{
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 5px;
        }}

        QListWidget::item {{
            padding: 8px;
            border-bottom: 1px solid #eee;
        }}

        QListWidget::item:selected {{
            background-color: {config.primary_color};
            color: white;
        }}
    """
    app.setStyleSheet(stylesheet)


def main(argv: Optional[list] = None) -> int:
    """
    Funcao principal de entrada da aplicacao.

    Args:
        argv: Argumentos de linha de comando (opcional)

    Returns:
        Codigo de saida da aplicacao
    """
    if argv is None:
        argv = sys.argv

    # Inicializa a configuracao
    config = Config()
    config.initialize()

    logger = logging.getLogger("agroanalise")
    logger.info("Iniciando aplicacao AgroAnalise")

    # Cria a aplicacao Qt
    app = QApplication(argv)
    app.setApplicationName("AgroAnalise")
    app.setApplicationVersion("0.1.0")
    app.setOrganizationName("AgroAnalise")

    # Configura estilo visual
    setup_application_style(app, config)

    # Cria e exibe a janela principal
    window = MainWindow()
    window.resize(config.window_width, config.window_height)
    window.show()

    logger.info("Janela principal exibida")

    # Executa o loop de eventos
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
