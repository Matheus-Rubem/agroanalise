"""
Fixtures comuns para os testes do AgroAnalise.
"""

import tempfile
from pathlib import Path
from typing import Generator

import pytest

from agroanalise.core.config import Config


@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Cria um diretorio temporario para testes."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def clean_config() -> Generator[Config, None, None]:
    """
    Fornece uma instancia limpa de Config.

    Reseta o singleton antes e depois do teste.
    """
    Config.reset()
    config = Config()
    yield config
    Config.reset()


@pytest.fixture
def initialized_config(temp_dir: Path) -> Generator[Config, None, None]:
    """
    Fornece uma instancia de Config inicializada em diretorio temporario.
    """
    from unittest.mock import patch

    Config.reset()

    with patch.object(Path, "home", return_value=temp_dir):
        Config.reset()
        config = Config()
        config.initialize()
        yield config

    Config.reset()
