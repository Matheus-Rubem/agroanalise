"""
Janela principal do AgroAnalise.

Implementa a estrutura do wizard de 5 etapas usando QStackedWidget.
"""

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QStackedWidget,
    QPushButton,
    QLabel,
    QFrame,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont

from agroanalise.core.config import Config
from agroanalise.ui.steps.step_import import ImportStep
from agroanalise.ui.steps.step_configure import ConfigureStep
from agroanalise.ui.steps.step_process import ProcessStep
from agroanalise.ui.steps.step_analyze import AnalyzeStep
from agroanalise.ui.steps.step_export import ExportStep


class StepIndicator(QFrame):
    """
    Indicador de etapas do wizard na barra lateral.

    Mostra as 5 etapas com status visual de cada uma.
    """

    STEPS = [
        ("Importar", "Selecionar imagens do drone"),
        ("Configurar", "Definir parametros de processamento"),
        ("Processar", "Gerar ortomosaico"),
        ("Analisar", "Visualizar indices e zonas"),
        ("Exportar", "Salvar resultados"),
    ]

    def __init__(self, parent: QWidget = None) -> None:
        super().__init__(parent)
        self._current_step = 0
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Configura a interface do indicador."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 24, 16, 24)
        layout.setSpacing(8)

        # Titulo
        title = QLabel("AgroAnalise")
        title.setFont(QFont("", 18, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {Config().primary_color};")
        layout.addWidget(title)

        layout.addSpacing(24)

        # Subtitulo
        subtitle = QLabel("Etapas do Processamento")
        subtitle.setFont(QFont("", 11))
        subtitle.setStyleSheet("color: #666;")
        layout.addWidget(subtitle)

        layout.addSpacing(16)

        # Labels das etapas
        self._step_labels = []
        for i, (name, description) in enumerate(self.STEPS):
            step_widget = self._create_step_widget(i + 1, name, description)
            layout.addWidget(step_widget)
            self._step_labels.append(step_widget)

        layout.addStretch()

        # Estilo do frame
        self.setStyleSheet("""
            StepIndicator {
                background-color: #f5f5f5;
                border-right: 1px solid #ddd;
            }
        """)
        self.setFixedWidth(240)

    def _create_step_widget(
        self, number: int, name: str, description: str
    ) -> QWidget:
        """Cria widget para uma etapa."""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)

        # Numero da etapa
        number_label = QLabel(str(number))
        number_label.setFixedSize(28, 28)
        number_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        number_label.setFont(QFont("", 11, QFont.Weight.Bold))
        number_label.setObjectName(f"step_number_{number}")
        layout.addWidget(number_label)

        # Textos
        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)

        name_label = QLabel(name)
        name_label.setFont(QFont("", 11, QFont.Weight.Bold))
        name_label.setObjectName(f"step_name_{number}")
        text_layout.addWidget(name_label)

        desc_label = QLabel(description)
        desc_label.setFont(QFont("", 9))
        desc_label.setStyleSheet("color: #888;")
        desc_label.setWordWrap(True)
        text_layout.addWidget(desc_label)

        layout.addLayout(text_layout)

        return widget

    def set_current_step(self, step: int) -> None:
        """
        Define a etapa atual.

        Args:
            step: Indice da etapa (0-4)
        """
        self._current_step = step
        config = Config()

        for i, widget in enumerate(self._step_labels):
            number_label = widget.findChild(QLabel, f"step_number_{i + 1}")
            name_label = widget.findChild(QLabel, f"step_name_{i + 1}")

            if i < step:
                # Etapa concluida
                number_label.setStyleSheet(f"""
                    background-color: {config.primary_color};
                    color: white;
                    border-radius: 14px;
                """)
                name_label.setStyleSheet(f"color: {config.primary_color};")
            elif i == step:
                # Etapa atual
                number_label.setStyleSheet(f"""
                    background-color: white;
                    color: {config.primary_color};
                    border: 2px solid {config.primary_color};
                    border-radius: 14px;
                """)
                name_label.setStyleSheet(f"color: {config.primary_color};")
            else:
                # Etapa futura
                number_label.setStyleSheet("""
                    background-color: #e0e0e0;
                    color: #888;
                    border-radius: 14px;
                """)
                name_label.setStyleSheet("color: #888;")


class MainWindow(QMainWindow):
    """
    Janela principal do AgroAnalise.

    Gerencia a navegacao entre as etapas do wizard
    e coordena os diferentes modulos da aplicacao.
    """

    step_changed = Signal(int)

    def __init__(self, parent: QWidget = None) -> None:
        super().__init__(parent)
        self._current_step = 0
        self._config = Config()
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Configura a interface da janela principal."""
        self.setWindowTitle("AgroAnalise - Agricultura de Precisao")
        self.setMinimumSize(1000, 700)

        # Widget central
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Layout principal horizontal
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Indicador de etapas na lateral
        self._step_indicator = StepIndicator()
        main_layout.addWidget(self._step_indicator)

        # Area de conteudo
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(24, 24, 24, 24)
        content_layout.setSpacing(16)

        # Stack de widgets para as etapas
        self._stack = QStackedWidget()
        content_layout.addWidget(self._stack, 1)

        # Barra de navegacao inferior
        nav_bar = self._create_navigation_bar()
        content_layout.addWidget(nav_bar)

        main_layout.addWidget(content_widget, 1)

        # Adiciona placeholders para as etapas
        # Serao substituidos pelas implementacoes reais no Grupo 7
        self._setup_step_widgets()

        # Atualiza indicador para etapa inicial
        self._step_indicator.set_current_step(0)

    def _create_navigation_bar(self) -> QWidget:
        """Cria a barra de navegacao com botoes Voltar/Proximo."""
        nav_widget = QWidget()
        nav_layout = QHBoxLayout(nav_widget)
        nav_layout.setContentsMargins(0, 16, 0, 0)

        # Botao Voltar
        self._btn_back = QPushButton("Voltar")
        self._btn_back.clicked.connect(self._go_back)
        self._btn_back.setEnabled(False)
        nav_layout.addWidget(self._btn_back)

        nav_layout.addStretch()

        # Botao Proximo
        self._btn_next = QPushButton("Proximo")
        self._btn_next.setProperty("primary", True)
        self._btn_next.clicked.connect(self._go_next)
        nav_layout.addWidget(self._btn_next)

        return nav_widget

    def _setup_step_widgets(self) -> None:
        """Configura os widgets de cada etapa."""
        # Etapas reais do wizard
        self._steps = [
            ImportStep(),
            ConfigureStep(),
            ProcessStep(),
            AnalyzeStep(),
            ExportStep(),
        ]

        for step in self._steps:
            step.step_completed.connect(self._on_step_completed)
            self._stack.addWidget(step)

    def _on_step_completed(self, complete: bool) -> None:
        """Callback quando uma etapa muda o estado de completude."""
        self._btn_next.setEnabled(complete)

    def _go_back(self) -> None:
        """Navega para a etapa anterior."""
        if self._current_step > 0:
            self._current_step -= 1
            self._update_navigation()

    def _go_next(self) -> None:
        """Navega para a proxima etapa."""
        if self._current_step < self._stack.count() - 1:
            # Passa dados entre etapas antes de avançar
            self._pass_data_to_next_step()
            self._current_step += 1
            self._update_navigation()
            # Chama on_enter da nova etapa
            current_step = self._steps[self._current_step]
            if hasattr(current_step, 'on_enter'):
                current_step.on_enter()

    def _pass_data_to_next_step(self) -> None:
        """Passa dados da etapa atual para a próxima."""
        from pathlib import Path
        from agroanalise.core.odm_processor import ODMOptions

        # Da etapa Importar (0) para Configurar (1)
        if self._current_step == 0:
            import_step = self._steps[0]
            data = import_step.get_data()
            # Guarda dados para uso posterior
            self._import_data = data

        # Da etapa Configurar (1) para Processar (2)
        elif self._current_step == 1:
            configure_step = self._steps[1]
            process_step = self._steps[2]

            # Pega dados das etapas anteriores
            import_data = getattr(self, '_import_data', {})
            config_data = configure_step.get_data()

            # Configura a etapa de processamento
            image_folder = import_data.get('folder_path')
            options = config_data.get('options')

            if image_folder and options:
                # Define pasta de saída
                output_folder = Path.home() / '.agroanalise' / 'output' / image_folder.name
                output_folder.mkdir(parents=True, exist_ok=True)

                process_step.set_processing_params(
                    image_folder=image_folder,
                    output_folder=output_folder,
                    options=options,
                )

        # Da etapa Processar (2) para Analisar (3)
        elif self._current_step == 2:
            process_step = self._steps[2]
            analyze_step = self._steps[3]

            process_data = process_step.get_data()
            if hasattr(analyze_step, 'set_result_paths'):
                analyze_step.set_result_paths(
                    orthomosaic_path=process_data.get('orthomosaic_path'),
                    dsm_path=process_data.get('dsm_path'),
                )

        # Da etapa Analisar (3) para Exportar (4)
        elif self._current_step == 3:
            process_step = self._steps[2]
            analyze_step = self._steps[3]
            export_step = self._steps[4]

            process_data = process_step.get_data()
            analyze_data = analyze_step.get_data()

            if hasattr(export_step, 'set_export_data'):
                # Converte caminhos para Path se necessário
                ortho_path = process_data.get('orthomosaic_path')
                dsm_path = process_data.get('dsm_path')
                index_path = analyze_data.get('index_path')

                if ortho_path and isinstance(ortho_path, str):
                    ortho_path = Path(ortho_path)
                if dsm_path and isinstance(dsm_path, str):
                    dsm_path = Path(dsm_path)

                # Cria dict de index_paths se tiver o caminho
                index_paths = None
                if index_path:
                    index_type = analyze_data.get('index_type')
                    index_paths = {index_type: index_path}

                export_step.set_export_data(
                    analyze_data=analyze_data,
                    orthomosaic_path=ortho_path,
                    dsm_path=dsm_path,
                    zones=analyze_data.get('zones'),
                    index_type=analyze_data.get('index_type'),
                    index_paths=index_paths,
                )

    def _update_navigation(self) -> None:
        """Atualiza o estado da navegacao."""
        self._stack.setCurrentIndex(self._current_step)
        self._step_indicator.set_current_step(self._current_step)

        # Atualiza estado dos botoes
        self._btn_back.setEnabled(self._current_step > 0)

        # Atualiza botao Proximo baseado no estado da etapa atual
        current_step = self._steps[self._current_step]
        self._btn_next.setEnabled(current_step.is_complete())

        # Texto do botao proximo na ultima etapa
        if self._current_step == self._stack.count() - 1:
            self._btn_next.setText("Finalizar")
        else:
            self._btn_next.setText("Proximo")

        self.step_changed.emit(self._current_step)

    def set_step_widget(self, index: int, widget: QWidget) -> None:
        """
        Substitui o widget de uma etapa.

        Args:
            index: Indice da etapa (0-4)
            widget: Widget a ser usado na etapa
        """
        if 0 <= index < self._stack.count():
            old_widget = self._stack.widget(index)
            self._stack.removeWidget(old_widget)
            self._stack.insertWidget(index, widget)
            old_widget.deleteLater()

    def get_current_step(self) -> int:
        """Retorna o indice da etapa atual."""
        return self._current_step

    def set_next_enabled(self, enabled: bool) -> None:
        """
        Habilita ou desabilita o botao Proximo.

        Args:
            enabled: True para habilitar, False para desabilitar
        """
        self._btn_next.setEnabled(enabled)
