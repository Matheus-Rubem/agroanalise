"""
Testes para o modulo de processamento ODM.

Grupo 4.1: Testes focados para integracao ODM (com mocks).
"""

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch, Mock

import pytest

from agroanalise.core.odm_processor import (
    DockerChecker,
    ODMOptions,
    ODMPreset,
    ODMProcessor,
    ProcessingResult,
)


class TestDockerChecker:
    """Testes para DockerChecker."""

    def test_check_docker_installed_returns_true_when_available(self) -> None:
        """Verifica deteccao de Docker instalado."""
        checker = DockerChecker()

        with patch("subprocess.run") as mock_run:
            mock_run.return_value = Mock(returncode=0, stdout="Docker version 24.0.0")

            installed, message = checker.check_docker_installed()

            assert installed is True
            assert "Docker instalado" in message
            mock_run.assert_called_once()

    def test_check_docker_installed_returns_false_when_not_found(self) -> None:
        """Verifica deteccao de Docker nao instalado."""
        checker = DockerChecker()

        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = FileNotFoundError()

            installed, message = checker.check_docker_installed()

            assert installed is False
            assert "nao esta instalado" in message

    def test_check_docker_running_returns_true_when_service_up(self) -> None:
        """Verifica deteccao de servico Docker rodando."""
        checker = DockerChecker()

        with patch("subprocess.run") as mock_run:
            mock_run.return_value = Mock(returncode=0, stdout="")

            running, message = checker.check_docker_running()

            assert running is True
            assert "rodando" in message

    def test_check_docker_running_returns_false_when_service_down(self) -> None:
        """Verifica deteccao de servico Docker parado."""
        checker = DockerChecker()

        with patch("subprocess.run") as mock_run:
            mock_run.return_value = Mock(returncode=1, stdout="", stderr="Cannot connect")

            running, message = checker.check_docker_running()

            assert running is False
            assert "nao esta rodando" in message

    def test_check_all_returns_all_messages(self) -> None:
        """Verifica que check_all retorna todas as mensagens."""
        checker = DockerChecker()

        with patch.object(checker, "check_docker_installed") as mock_installed:
            with patch.object(checker, "check_docker_running") as mock_running:
                with patch.object(checker, "check_odm_image") as mock_image:
                    mock_installed.return_value = (True, "Docker instalado")
                    mock_running.return_value = (True, "Docker rodando")
                    mock_image.return_value = (True, "Imagem disponivel")

                    ok, messages = checker.check_all()

                    assert ok is True
                    assert len(messages) == 3


class TestODMOptions:
    """Testes para ODMOptions."""

    def test_preset_rapido_has_correct_values(self) -> None:
        """Verifica valores do preset Rapido."""
        options = ODMOptions.from_preset(ODMPreset.RAPIDO)

        assert options.dsm is False
        assert options.orthophoto_resolution == 10.0
        assert options.fast_orthophoto is True
        assert options.feature_quality == "low"

    def test_preset_balanceado_has_correct_values(self) -> None:
        """Verifica valores do preset Balanceado."""
        options = ODMOptions.from_preset(ODMPreset.BALANCEADO)

        assert options.dsm is True
        assert options.orthophoto_resolution == 5.0
        assert options.fast_orthophoto is False
        assert options.feature_quality == "medium"

    def test_preset_alta_precisao_has_correct_values(self) -> None:
        """Verifica valores do preset Alta Precisao."""
        options = ODMOptions.from_preset(ODMPreset.ALTA_PRECISAO)

        assert options.dsm is True
        assert options.orthophoto_resolution == 2.0
        assert options.fast_orthophoto is False
        assert options.feature_quality == "ultra"

    def test_to_dict_returns_odm_parameters(self) -> None:
        """Verifica conversao para dicionario de parametros."""
        options = ODMOptions(dsm=True, orthophoto_resolution=3.0)

        params = options.to_dict()

        assert "dsm" in params
        assert params["dsm"] is True
        assert params["orthophoto-resolution"] == 3.0

    def test_estimate_time_increases_with_images(self) -> None:
        """Verifica que estimativa de tempo aumenta com mais imagens."""
        options = ODMOptions.from_preset(ODMPreset.BALANCEADO)

        time_50 = options.estimate_time(50)
        time_100 = options.estimate_time(100)
        time_200 = options.estimate_time(200)

        assert time_50 < time_100 < time_200


class TestODMProcessor:
    """Testes para ODMProcessor."""

    def test_check_availability_with_docker_mode(self) -> None:
        """Verifica disponibilidade em modo Docker."""
        processor = ODMProcessor(use_docker_direct=True)

        with patch.object(processor._docker_checker, "check_all") as mock_check:
            mock_check.return_value = (True, ["Docker OK", "Image OK"])

            available, message = processor.check_availability()

            assert available is True
            mock_check.assert_called_once()

    def test_check_availability_returns_false_when_docker_unavailable(self) -> None:
        """Verifica que retorna False quando Docker indisponivel."""
        processor = ODMProcessor(use_docker_direct=True)

        with patch.object(processor._docker_checker, "check_all") as mock_check:
            mock_check.return_value = (False, ["Docker nao instalado"])

            available, message = processor.check_availability()

            assert available is False
            assert "nao instalado" in message

    def test_cancel_sets_cancelled_flag(self) -> None:
        """Verifica que cancel define flag de cancelamento."""
        processor = ODMProcessor()

        assert processor._cancelled is False

        processor.cancel()

        assert processor._cancelled is True

    def test_build_docker_command_includes_options(self) -> None:
        """Verifica que comando Docker inclui opcoes corretas."""
        processor = ODMProcessor()
        options = ODMOptions(
            dsm=True,
            orthophoto_resolution=5.0,
            feature_quality="medium",
        )

        cmd = processor._build_docker_command(
            Path("/input"),
            Path("/output"),
            options,
        )

        # Verifica elementos do comando
        assert "docker" in cmd
        assert "run" in cmd
        assert "--dsm" in cmd
        assert "--orthophoto-resolution=5.0" in cmd
        assert "--feature-quality=medium" in cmd

    def test_parse_progress_extracts_stage_progress(self) -> None:
        """Verifica extracao de progresso do log."""
        processor = ODMProcessor()

        # Testa diferentes estagios (usando formato do log ODM com underscore)
        assert processor._parse_progress("running opensfm ...", 0) >= 20
        assert processor._parse_progress("running odm_meshing", 0) >= 60
        assert processor._parse_progress("running odm_orthophoto", 0) >= 90
        assert processor._parse_progress("finished processing", 0) >= 95

    def test_process_returns_result_object(self) -> None:
        """Verifica que process retorna objeto ProcessingResult."""
        processor = ODMProcessor()

        with patch.object(processor, "_process_docker") as mock_process:
            mock_process.return_value = ProcessingResult(success=True)

            result = processor.process(
                Path("/input"),
                Path("/output"),
                ODMOptions(),
            )

            assert isinstance(result, ProcessingResult)


class TestProcessingResult:
    """Testes para ProcessingResult."""

    def test_default_values(self) -> None:
        """Verifica valores padrao do resultado."""
        result = ProcessingResult()

        assert result.success is False
        assert result.orthomosaic_path == ""
        assert result.dsm_path == ""
        assert result.error_message == ""
        assert result.processing_time == 0.0

    def test_can_store_paths(self) -> None:
        """Verifica que pode armazenar caminhos."""
        result = ProcessingResult(
            success=True,
            orthomosaic_path="/path/to/ortho.tif",
            dsm_path="/path/to/dsm.tif",
        )

        assert result.orthomosaic_path == "/path/to/ortho.tif"
        assert result.dsm_path == "/path/to/dsm.tif"
