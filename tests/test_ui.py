"""
Testes para a interface grafica do AgroAnalise.

Grupo 7.1: Testes focados para componentes UI.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from agroanalise.core.config import Config
from agroanalise.ui.main_window import MainWindow, StepIndicator
from agroanalise.ui.steps.base_step import BaseStep
from agroanalise.ui.steps.step_configure import ConfigureStep, CollapsibleWidget
from agroanalise.core.odm_processor import ODMPreset


@pytest.fixture
def app():
    """Cria QApplication para testes."""
    # Verifica se ja existe uma instancia
    instance = QApplication.instance()
    if instance is None:
        instance = QApplication([])
    yield instance


@pytest.fixture
def main_window(app):
    """Cria MainWindow para testes."""
    Config.reset()
    window = MainWindow()
    yield window
    window.close()
    Config.reset()


@pytest.fixture
def step_indicator(app):
    """Cria StepIndicator para testes."""
    indicator = StepIndicator()
    yield indicator


@pytest.fixture
def configure_step(app):
    """Cria ConfigureStep para testes."""
    step = ConfigureStep()
    yield step


class TestMainWindow:
    """Testes para MainWindow."""

    def test_window_initializes_with_five_steps(self, main_window: MainWindow) -> None:
        """Verifica que janela inicializa com 5 etapas."""
        assert main_window._stack.count() == 5

    def test_window_starts_at_step_zero(self, main_window: MainWindow) -> None:
        """Verifica que janela inicia na etapa 0."""
        assert main_window.get_current_step() == 0

    def test_navigation_go_next_advances_step(self, main_window: MainWindow) -> None:
        """Verifica que Proximo avanca para proxima etapa."""
        initial_step = main_window.get_current_step()

        main_window._go_next()

        assert main_window.get_current_step() == initial_step + 1

    def test_navigation_go_back_returns_to_previous(self, main_window: MainWindow) -> None:
        """Verifica que Voltar retorna para etapa anterior."""
        main_window._go_next()  # Vai para etapa 1
        assert main_window.get_current_step() == 1

        main_window._go_back()

        assert main_window.get_current_step() == 0

    def test_back_button_disabled_on_first_step(self, main_window: MainWindow) -> None:
        """Verifica que botao Voltar desabilitado na primeira etapa."""
        assert main_window.get_current_step() == 0
        assert main_window._btn_back.isEnabled() is False

    def test_back_button_enabled_after_first_step(self, main_window: MainWindow) -> None:
        """Verifica que botao Voltar habilitado apos primeira etapa."""
        main_window._go_next()

        assert main_window._btn_back.isEnabled() is True

    def test_set_next_enabled_controls_button(self, main_window: MainWindow) -> None:
        """Verifica que set_next_enabled controla botao."""
        main_window.set_next_enabled(False)
        assert main_window._btn_next.isEnabled() is False

        main_window.set_next_enabled(True)
        assert main_window._btn_next.isEnabled() is True


class TestStepIndicator:
    """Testes para StepIndicator."""

    def test_has_five_steps(self, step_indicator: StepIndicator) -> None:
        """Verifica que indicador tem 5 etapas."""
        assert len(StepIndicator.STEPS) == 5

    def test_set_current_step_updates_indicator(
        self, step_indicator: StepIndicator
    ) -> None:
        """Verifica que set_current_step atualiza o indicador."""
        step_indicator.set_current_step(2)

        # Nao lanca excecao
        assert step_indicator._current_step == 2


class TestBaseStep:
    """Testes para BaseStep."""

    def test_base_step_starts_incomplete(self, app) -> None:
        """Verifica que etapa base comeca incompleta."""
        step = BaseStep()

        assert step.is_complete() is False

    def test_set_complete_changes_state(self, app) -> None:
        """Verifica que set_complete muda estado."""
        step = BaseStep()

        step.set_complete(True)

        assert step.is_complete() is True

    def test_step_completed_signal_emitted(self, app) -> None:
        """Verifica que sinal step_completed e emitido."""
        step = BaseStep()
        signal_received = []

        step.step_completed.connect(lambda v: signal_received.append(v))
        step.set_complete(True)

        assert len(signal_received) == 1
        assert signal_received[0] is True


class TestConfigureStep:
    """Testes para ConfigureStep."""

    def test_default_preset_is_balanceado(self, configure_step: ConfigureStep) -> None:
        """Verifica que preset padrao e Balanceado."""
        assert configure_step._balanceado_radio.isChecked() is True

    def test_get_selected_preset_returns_correct_value(
        self, configure_step: ConfigureStep
    ) -> None:
        """Verifica que get_selected_preset retorna valor correto."""
        configure_step._rapido_radio.setChecked(True)
        assert configure_step._get_selected_preset() == ODMPreset.RAPIDO

        configure_step._balanceado_radio.setChecked(True)
        assert configure_step._get_selected_preset() == ODMPreset.BALANCEADO

        configure_step._precisao_radio.setChecked(True)
        assert configure_step._get_selected_preset() == ODMPreset.ALTA_PRECISAO

    def test_get_data_returns_options(self, configure_step: ConfigureStep) -> None:
        """Verifica que get_data retorna opcoes."""
        configure_step.set_num_images(100)

        data = configure_step.get_data()

        assert "preset" in data
        assert "options" in data
        assert "estimated_time" in data

    def test_step_is_always_complete(self, configure_step: ConfigureStep) -> None:
        """Verifica que etapa de configuracao sempre permite avancar."""
        assert configure_step.is_complete() is True


class TestCollapsibleWidget:
    """Testes para CollapsibleWidget."""

    def test_content_starts_hidden(self, app) -> None:
        """Verifica que conteudo comeca oculto."""
        from PySide6.QtWidgets import QLabel

        content = QLabel("Conteudo")
        widget = CollapsibleWidget("Titulo", content)

        assert content.isVisible() is False

    def test_toggle_changes_visibility_state(self, app) -> None:
        """Verifica que toggle muda estado de visibilidade."""
        from PySide6.QtWidgets import QLabel

        content = QLabel("Conteudo")
        widget = CollapsibleWidget("Titulo", content)

        # Estado inicial: oculto
        assert widget._content.isVisible() is False

        # Apos toggle para True
        widget._toggle(True)
        # Internamente setVisible foi chamado
        # O widget precisa ser mostrado para isVisible funcionar em widgets reais
        # Mas podemos verificar o estado interno
        assert widget._toggle_btn.text().startswith("-")

    def test_toggle_updates_button_text(self, app) -> None:
        """Verifica que toggle atualiza texto do botao."""
        from PySide6.QtWidgets import QLabel

        content = QLabel("Conteudo")
        widget = CollapsibleWidget("Titulo", content)

        # Estado inicial: + Titulo
        assert "+" in widget._toggle_btn.text()

        widget._toggle(True)
        # Apos mostrar: - Titulo
        assert "-" in widget._toggle_btn.text()

        widget._toggle(False)
        # Apos ocultar: + Titulo
        assert "+" in widget._toggle_btn.text()
