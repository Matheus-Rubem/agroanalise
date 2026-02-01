"""
Modulo de configuracao global do AgroAnalise.

Implementa o padrao Singleton para gerenciar configuracoes
da aplicacao de forma centralizada.
"""

import logging
import os
from pathlib import Path
from typing import Optional


class Config:
    """
    Classe de configuracao global usando padrao Singleton.

    Gerencia caminhos de arquivos, configuracoes de logging
    e preferencias da aplicacao.
    """

    _instance: Optional["Config"] = None
    _initialized: bool = False

    def __new__(cls) -> "Config":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if Config._initialized:
            return

        # Diretorio base da aplicacao
        self._app_dir = Path.home() / ".agroanalise"

        # Caminhos padrao
        self._db_path = self._app_dir / "projects.db"
        self._cache_dir = self._app_dir / "cache"
        self._logs_dir = self._app_dir / "logs"
        self._projects_dir = self._app_dir / "projects"

        # Configuracoes de logging
        self._log_level = logging.INFO
        self._log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

        # Cor primaria do tema
        self._primary_color = "#2E7D32"  # Verde agricola

        # Configuracoes de UI
        self._font_size = 12
        self._window_width = 1200
        self._window_height = 800

        Config._initialized = True

    @property
    def app_dir(self) -> Path:
        """Diretorio base da aplicacao (~/.agroanalise/)."""
        return self._app_dir

    @property
    def db_path(self) -> Path:
        """Caminho do banco de dados SQLite."""
        return self._db_path

    @property
    def cache_dir(self) -> Path:
        """Diretorio de cache temporario."""
        return self._cache_dir

    @property
    def logs_dir(self) -> Path:
        """Diretorio de logs."""
        return self._logs_dir

    @property
    def projects_dir(self) -> Path:
        """Diretorio de projetos."""
        return self._projects_dir

    @property
    def primary_color(self) -> str:
        """Cor primaria do tema (verde agricola)."""
        return self._primary_color

    @property
    def font_size(self) -> int:
        """Tamanho da fonte padrao."""
        return self._font_size

    @property
    def window_width(self) -> int:
        """Largura inicial da janela."""
        return self._window_width

    @property
    def window_height(self) -> int:
        """Altura inicial da janela."""
        return self._window_height

    def initialize(self) -> None:
        """
        Inicializa a aplicacao criando diretorios necessarios
        e configurando o sistema de logging.
        """
        self._create_directories()
        self._setup_logging()

    def _create_directories(self) -> None:
        """Cria os diretorios necessarios para a aplicacao."""
        directories = [
            self._app_dir,
            self._cache_dir,
            self._logs_dir,
            self._projects_dir,
        ]

        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)

    def _setup_logging(self) -> None:
        """Configura o sistema de logging."""
        log_file = self._logs_dir / "agroanalise.log"

        # Configura o logger raiz
        logging.basicConfig(
            level=self._log_level,
            format=self._log_format,
            handlers=[
                logging.FileHandler(log_file, encoding="utf-8"),
                logging.StreamHandler(),
            ],
        )

        # Logger especifico da aplicacao
        logger = logging.getLogger("agroanalise")
        logger.setLevel(self._log_level)
        logger.info("AgroAnalise inicializado")

    def get_project_dir(self, project_name: str) -> Path:
        """
        Retorna o diretorio de um projeto especifico.

        Args:
            project_name: Nome do projeto

        Returns:
            Path do diretorio do projeto
        """
        # Sanitiza o nome do projeto para uso em sistema de arquivos
        safe_name = "".join(
            c if c.isalnum() or c in ("-", "_") else "_"
            for c in project_name
        )
        return self._projects_dir / safe_name

    @classmethod
    def reset(cls) -> None:
        """
        Reseta a instancia singleton.

        Usado principalmente para testes.
        """
        cls._instance = None
        cls._initialized = False
