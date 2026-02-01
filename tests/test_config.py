"""
Testes para o modulo de configuracao.

Grupo 1.1: Testes focados para configuracao e inicializacao.
"""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from agroanalise.core.config import Config


class TestConfig:
    """Testes para a classe Config."""

    def setup_method(self) -> None:
        """Reseta o singleton antes de cada teste."""
        Config.reset()

    def teardown_method(self) -> None:
        """Limpa apos cada teste."""
        Config.reset()

    def test_config_singleton_returns_same_instance(self) -> None:
        """Verifica que Config retorna sempre a mesma instancia."""
        config1 = Config()
        config2 = Config()

        assert config1 is config2

    def test_config_has_correct_default_paths(self) -> None:
        """Verifica que os caminhos padrao estao corretos."""
        config = Config()

        expected_app_dir = Path.home() / ".agroanalise"

        assert config.app_dir == expected_app_dir
        assert config.db_path == expected_app_dir / "projects.db"
        assert config.cache_dir == expected_app_dir / "cache"
        assert config.logs_dir == expected_app_dir / "logs"
        assert config.projects_dir == expected_app_dir / "projects"

    def test_config_initialize_creates_directories(self) -> None:
        """Verifica que initialize() cria os diretorios necessarios."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Substitui o diretorio home temporariamente
            with patch.object(Path, "home", return_value=Path(tmpdir)):
                Config.reset()
                config = Config()
                config.initialize()

                # Verifica que os diretorios foram criados
                app_dir = Path(tmpdir) / ".agroanalise"
                assert app_dir.exists()
                assert (app_dir / "cache").exists()
                assert (app_dir / "logs").exists()
                assert (app_dir / "projects").exists()

    def test_config_primary_color_is_agricultural_green(self) -> None:
        """Verifica que a cor primaria e o verde agricola correto."""
        config = Config()

        assert config.primary_color == "#2E7D32"

    def test_config_get_project_dir_sanitizes_name(self) -> None:
        """Verifica que nomes de projetos sao sanitizados."""
        config = Config()

        # Nome com caracteres especiais
        project_dir = config.get_project_dir("Minha Fazenda 2024!")

        # Deve conter apenas caracteres seguros
        assert "!" not in project_dir.name
        assert " " not in project_dir.name
        assert project_dir.parent == config.projects_dir
