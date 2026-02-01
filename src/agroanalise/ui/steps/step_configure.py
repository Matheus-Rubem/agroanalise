"""
Etapa 2: Configurar Processamento.

Permite selecionar preset e configurar parametros avancados.
"""

from typing import Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QRadioButton,
    QButtonGroup,
    QLabel,
    QGroupBox,
    QSpinBox,
    QDoubleSpinBox,
    QFrame,
    QPushButton,
)
from PySide6.QtCore import Qt

from agroanalise.ui.steps.base_step import BaseStep
from agroanalise.core.odm_processor import ODMOptions, ODMPreset


class CollapsibleWidget(QWidget):
    """Widget colapsavel para opcoes avancadas."""

    def __init__(
        self, title: str, content: QWidget, parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Botao de toggle
        self._toggle_btn = QPushButton(f"+ {title}")
        self._toggle_btn.setCheckable(True)
        self._toggle_btn.setStyleSheet("""
            QPushButton {
                text-align: left;
                padding: 8px;
                border: 1px solid #ccc;
                background: #f5f5f5;
                border-radius: 4px;
            }
            QPushButton:checked {
                background: #e0e0e0;
            }
        """)
        self._toggle_btn.clicked.connect(self._toggle)
        layout.addWidget(self._toggle_btn)

        # Conteudo
        self._content = content
        self._content.setVisible(False)
        layout.addWidget(self._content)

        self._title = title

    def _toggle(self, checked: bool) -> None:
        self._content.setVisible(checked)
        prefix = "-" if checked else "+"
        self._toggle_btn.setText(f"{prefix} {self._title}")


class ConfigureStep(BaseStep):
    """
    Etapa de configuracao do processamento.

    Permite selecionar preset e ajustar parametros avancados.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._num_images = 0
        self._setup_ui()
        self.set_complete(True)  # Esta etapa sempre permite avancar

    def _setup_ui(self) -> None:
        """Configura a interface da etapa."""
        self._add_title(
            "Configurar Processamento",
            "Selecione o preset de qualidade e ajuste parametros avancados se necessario.",
        )

        # Grupo de presets
        presets_group = QGroupBox("Preset de Qualidade")
        presets_layout = QVBoxLayout(presets_group)

        self._preset_group = QButtonGroup(self)

        # Preset Rapido
        self._rapido_radio = QRadioButton("Rapido")
        self._rapido_radio.setToolTip("Ideal para visualizacao rapida no campo")
        presets_layout.addWidget(self._rapido_radio)

        rapido_desc = QLabel(
            "Processamento rapido para previa. Resolucao: 10cm/pixel. "
            "Tempo estimado: ~5 min para 100 imagens."
        )
        rapido_desc.setStyleSheet("color: #666; margin-left: 24px; margin-bottom: 8px;")
        rapido_desc.setWordWrap(True)
        presets_layout.addWidget(rapido_desc)

        # Preset Balanceado
        self._balanceado_radio = QRadioButton("Balanceado")
        self._balanceado_radio.setChecked(True)
        self._balanceado_radio.setToolTip("Equilibrio entre qualidade e velocidade")
        presets_layout.addWidget(self._balanceado_radio)

        balanceado_desc = QLabel(
            "Equilibrio entre qualidade e tempo. Resolucao: 5cm/pixel. "
            "Tempo estimado: ~15 min para 100 imagens. Inclui DSM."
        )
        balanceado_desc.setStyleSheet("color: #666; margin-left: 24px; margin-bottom: 8px;")
        balanceado_desc.setWordWrap(True)
        presets_layout.addWidget(balanceado_desc)

        # Preset Alta Precisao
        self._precisao_radio = QRadioButton("Alta Precisao")
        self._precisao_radio.setToolTip("Maxima qualidade para laudos tecnicos")
        presets_layout.addWidget(self._precisao_radio)

        precisao_desc = QLabel(
            "Maxima qualidade para laudos. Resolucao: 2cm/pixel. "
            "Tempo estimado: ~30 min para 100 imagens. Inclui DSM."
        )
        precisao_desc.setStyleSheet("color: #666; margin-left: 24px;")
        precisao_desc.setWordWrap(True)
        presets_layout.addWidget(precisao_desc)

        # Adiciona radios ao grupo
        self._preset_group.addButton(self._rapido_radio, 0)
        self._preset_group.addButton(self._balanceado_radio, 1)
        self._preset_group.addButton(self._precisao_radio, 2)

        self._layout.addWidget(presets_group)

        # Estimativa de tempo
        self._time_estimate = QLabel("")
        self._time_estimate.setStyleSheet(
            "font-weight: bold; color: #2E7D32; padding: 8px;"
        )
        self._layout.addWidget(self._time_estimate)

        # Opcoes avancadas (colapsadas)
        advanced_content = self._create_advanced_options()
        self._advanced_widget = CollapsibleWidget(
            "Opcoes Avancadas (usuarios tecnicos)", advanced_content
        )
        self._layout.addWidget(self._advanced_widget)

        # Conecta signals
        self._preset_group.buttonClicked.connect(self._update_estimate)

        self._layout.addStretch()

    def _create_advanced_options(self) -> QWidget:
        """Cria widget com opcoes avancadas."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)

        # min-num-features
        features_layout = QHBoxLayout()
        features_layout.addWidget(QLabel("Min. Num. Features:"))
        self._features_spin = QSpinBox()
        self._features_spin.setRange(1000, 50000)
        self._features_spin.setValue(10000)
        self._features_spin.setSingleStep(1000)
        self._features_spin.setToolTip("Numero minimo de features por imagem")
        features_layout.addWidget(self._features_spin)
        features_layout.addStretch()
        layout.addLayout(features_layout)

        # matcher-neighbors
        neighbors_layout = QHBoxLayout()
        neighbors_layout.addWidget(QLabel("Matcher Neighbors:"))
        self._neighbors_spin = QSpinBox()
        self._neighbors_spin.setRange(4, 16)
        self._neighbors_spin.setValue(8)
        self._neighbors_spin.setToolTip("Numero de vizinhos para matching")
        neighbors_layout.addWidget(self._neighbors_spin)
        neighbors_layout.addStretch()
        layout.addLayout(neighbors_layout)

        # mesh-octree-depth
        octree_layout = QHBoxLayout()
        octree_layout.addWidget(QLabel("Mesh Octree Depth:"))
        self._octree_spin = QSpinBox()
        self._octree_spin.setRange(8, 14)
        self._octree_spin.setValue(11)
        self._octree_spin.setToolTip("Profundidade do octree para mesh (maior = mais detalhes)")
        octree_layout.addWidget(self._octree_spin)
        octree_layout.addStretch()
        layout.addLayout(octree_layout)

        # Botao para resetar
        reset_btn = QPushButton("Restaurar Padroes")
        reset_btn.clicked.connect(self._reset_advanced)
        layout.addWidget(reset_btn)

        return widget

    def _reset_advanced(self) -> None:
        """Restaura valores padrao das opcoes avancadas."""
        self._features_spin.setValue(10000)
        self._neighbors_spin.setValue(8)
        self._octree_spin.setValue(11)

    def _update_estimate(self) -> None:
        """Atualiza estimativa de tempo."""
        preset = self._get_selected_preset()
        options = ODMOptions.from_preset(preset)
        estimated_min = options.estimate_time(self._num_images)

        self._time_estimate.setText(
            f"Tempo estimado para {self._num_images} imagens: "
            f"~{estimated_min} minutos"
        )

    def _get_selected_preset(self) -> ODMPreset:
        """Retorna o preset selecionado."""
        if self._rapido_radio.isChecked():
            return ODMPreset.RAPIDO
        elif self._precisao_radio.isChecked():
            return ODMPreset.ALTA_PRECISAO
        return ODMPreset.BALANCEADO

    def set_num_images(self, num: int) -> None:
        """Define o numero de imagens para estimativa."""
        self._num_images = num
        self._update_estimate()

    def on_enter(self) -> None:
        """Chamado ao entrar na etapa."""
        self._update_estimate()

    def get_data(self) -> dict:
        """Retorna dados coletados na etapa."""
        preset = self._get_selected_preset()
        options = ODMOptions.from_preset(preset)

        # Aplica opcoes avancadas se modificadas
        options.min_num_features = self._features_spin.value()
        options.matcher_neighbors = self._neighbors_spin.value()
        options.mesh_octree_depth = self._octree_spin.value()

        return {
            "preset": preset,
            "options": options,
            "estimated_time": options.estimate_time(self._num_images),
        }
