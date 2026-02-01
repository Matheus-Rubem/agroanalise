"""
Modulo de gerenciamento do banco de dados SQLite.

Implementa o DatabaseManager e repositorios para operacoes CRUD.
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Generator, Optional

from agroanalise.core.config import Config
from agroanalise.core.models import (
    IndexMap,
    IndexType,
    Processing,
    ProcessingPreset,
    ProcessingStatus,
    Project,
    ProjectStatus,
    Zone,
    ZoneClass,
)


class DatabaseManager:
    """
    Gerenciador do banco de dados SQLite.

    Responsavel por conexao, inicializacao do schema
    e gerenciamento de transacoes.
    """

    def __init__(self, db_path: Optional[Path] = None) -> None:
        """
        Inicializa o gerenciador de banco de dados.

        Args:
            db_path: Caminho para o arquivo do banco (opcional)
        """
        if db_path is None:
            config = Config()
            db_path = config.db_path

        self._db_path = db_path
        self._ensure_directory()

    def _ensure_directory(self) -> None:
        """Garante que o diretorio do banco existe."""
        self._db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connection(self) -> Generator[sqlite3.Connection, None, None]:
        """
        Context manager para conexao com o banco.

        Yields:
            Conexao SQLite com row_factory configurado
        """
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection, None, None]:
        """
        Context manager para transacao com commit/rollback automatico.

        Yields:
            Conexao SQLite dentro de uma transacao
        """
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize_schema(self) -> None:
        """Cria as tabelas do banco se nao existirem."""
        with self.transaction() as conn:
            cursor = conn.cursor()

            # Tabela de projetos
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    image_folder_path TEXT DEFAULT '',
                    status TEXT DEFAULT 'created'
                )
            """)

            # Tabela de processamentos
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS processings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    preset TEXT DEFAULT 'balanceado',
                    started_at TEXT,
                    completed_at TEXT,
                    orthomosaic_path TEXT DEFAULT '',
                    dsm_path TEXT DEFAULT '',
                    status TEXT DEFAULT 'pending',
                    parameters TEXT DEFAULT '{}',
                    progress INTEGER DEFAULT 0,
                    log TEXT DEFAULT '',
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
                )
            """)

            # Tabela de mapas de indices
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS index_maps (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    processing_id INTEGER NOT NULL,
                    index_type TEXT NOT NULL,
                    file_path TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    min_value REAL DEFAULT 0.0,
                    max_value REAL DEFAULT 0.0,
                    mean_value REAL DEFAULT 0.0,
                    FOREIGN KEY (processing_id) REFERENCES processings(id) ON DELETE CASCADE
                )
            """)

            # Tabela de zonas
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS zones (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    index_map_id INTEGER NOT NULL,
                    zone_class TEXT NOT NULL,
                    area_hectares REAL DEFAULT 0.0,
                    percentage REAL DEFAULT 0.0,
                    mean_value REAL DEFAULT 0.0,
                    threshold_min REAL DEFAULT 0.0,
                    threshold_max REAL DEFAULT 0.0,
                    FOREIGN KEY (index_map_id) REFERENCES index_maps(id) ON DELETE CASCADE
                )
            """)

            # Indices para melhor performance
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_processings_project
                ON processings(project_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_index_maps_processing
                ON index_maps(processing_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_zones_index_map
                ON zones(index_map_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_projects_name
                ON projects(name)
            """)


class ProjectRepository:
    """Repositorio para operacoes CRUD de projetos."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self._db = db_manager

    def create(self, project: Project) -> Project:
        """
        Cria um novo projeto no banco.

        Args:
            project: Projeto a ser criado

        Returns:
            Projeto com ID preenchido
        """
        now = datetime.now().isoformat()

        with self._db.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO projects (name, description, created_at, updated_at,
                                      image_folder_path, status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    project.name,
                    project.description,
                    project.created_at.isoformat() if project.created_at else now,
                    now,
                    project.image_folder_path,
                    project.status.value,
                ),
            )
            project.id = cursor.lastrowid

        return project

    def get_by_id(self, project_id: int) -> Optional[Project]:
        """
        Busca um projeto pelo ID.

        Args:
            project_id: ID do projeto

        Returns:
            Projeto encontrado ou None
        """
        with self._db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
            row = cursor.fetchone()

            if row:
                return self._row_to_project(row)
            return None

    def list_recent(self, limit: int = 10) -> list[Project]:
        """
        Lista os projetos mais recentes.

        Args:
            limit: Numero maximo de projetos

        Returns:
            Lista de projetos ordenados por data de atualizacao
        """
        with self._db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM projects ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            )
            rows = cursor.fetchall()

            return [self._row_to_project(row) for row in rows]

    def search_by_name(self, query: str) -> list[Project]:
        """
        Busca projetos por nome.

        Args:
            query: Texto para busca (case insensitive)

        Returns:
            Lista de projetos que correspondem a busca
        """
        with self._db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM projects WHERE name LIKE ? ORDER BY updated_at DESC",
                (f"%{query}%",),
            )
            rows = cursor.fetchall()

            return [self._row_to_project(row) for row in rows]

    def update(self, project: Project) -> Project:
        """
        Atualiza um projeto existente.

        Args:
            project: Projeto com dados atualizados

        Returns:
            Projeto atualizado
        """
        now = datetime.now().isoformat()

        with self._db.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE projects
                SET name = ?, description = ?, updated_at = ?,
                    image_folder_path = ?, status = ?
                WHERE id = ?
                """,
                (
                    project.name,
                    project.description,
                    now,
                    project.image_folder_path,
                    project.status.value,
                    project.id,
                ),
            )

        project.updated_at = datetime.fromisoformat(now)
        return project

    def delete(self, project_id: int) -> bool:
        """
        Remove um projeto do banco.

        Args:
            project_id: ID do projeto a remover

        Returns:
            True se removido com sucesso
        """
        with self._db.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            return cursor.rowcount > 0

    def _row_to_project(self, row: sqlite3.Row) -> Project:
        """Converte uma linha do banco em objeto Project."""
        return Project(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            image_folder_path=row["image_folder_path"],
            status=ProjectStatus(row["status"]),
        )


class ProcessingRepository:
    """Repositorio para operacoes CRUD de processamentos."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self._db = db_manager

    def create(self, processing: Processing) -> Processing:
        """
        Cria um novo processamento no banco.

        Args:
            processing: Processamento a ser criado

        Returns:
            Processamento com ID preenchido
        """
        with self._db.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO processings (project_id, preset, started_at, completed_at,
                                        orthomosaic_path, dsm_path, status, parameters,
                                        progress, log)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    processing.project_id,
                    processing.preset.value,
                    processing.started_at.isoformat() if processing.started_at else None,
                    processing.completed_at.isoformat() if processing.completed_at else None,
                    processing.orthomosaic_path,
                    processing.dsm_path,
                    processing.status.value,
                    str(processing.parameters),
                    processing.progress,
                    processing.log,
                ),
            )
            processing.id = cursor.lastrowid

        return processing

    def get_by_id(self, processing_id: int) -> Optional[Processing]:
        """
        Busca um processamento pelo ID.

        Args:
            processing_id: ID do processamento

        Returns:
            Processamento encontrado ou None
        """
        with self._db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM processings WHERE id = ?", (processing_id,))
            row = cursor.fetchone()

            if row:
                return self._row_to_processing(row)
            return None

    def get_by_project(self, project_id: int) -> list[Processing]:
        """
        Lista processamentos de um projeto.

        Args:
            project_id: ID do projeto

        Returns:
            Lista de processamentos do projeto
        """
        with self._db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM processings WHERE project_id = ? ORDER BY started_at DESC",
                (project_id,),
            )
            rows = cursor.fetchall()

            return [self._row_to_processing(row) for row in rows]

    def update_status(
        self,
        processing_id: int,
        status: ProcessingStatus,
        progress: int = 0,
        log: str = "",
    ) -> None:
        """
        Atualiza o status de um processamento.

        Args:
            processing_id: ID do processamento
            status: Novo status
            progress: Progresso (0-100)
            log: Texto do log
        """
        with self._db.transaction() as conn:
            cursor = conn.cursor()

            if status == ProcessingStatus.COMPLETED:
                cursor.execute(
                    """
                    UPDATE processings
                    SET status = ?, progress = ?, log = ?, completed_at = ?
                    WHERE id = ?
                    """,
                    (status.value, progress, log, datetime.now().isoformat(), processing_id),
                )
            elif status == ProcessingStatus.RUNNING and progress == 0:
                cursor.execute(
                    """
                    UPDATE processings
                    SET status = ?, progress = ?, log = ?, started_at = ?
                    WHERE id = ?
                    """,
                    (status.value, progress, log, datetime.now().isoformat(), processing_id),
                )
            else:
                cursor.execute(
                    """
                    UPDATE processings
                    SET status = ?, progress = ?, log = ?
                    WHERE id = ?
                    """,
                    (status.value, progress, log, processing_id),
                )

    def update_paths(
        self,
        processing_id: int,
        orthomosaic_path: str = "",
        dsm_path: str = "",
    ) -> None:
        """
        Atualiza os caminhos dos resultados.

        Args:
            processing_id: ID do processamento
            orthomosaic_path: Caminho do ortomosaico
            dsm_path: Caminho do DSM
        """
        with self._db.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE processings
                SET orthomosaic_path = ?, dsm_path = ?
                WHERE id = ?
                """,
                (orthomosaic_path, dsm_path, processing_id),
            )

    def _row_to_processing(self, row: sqlite3.Row) -> Processing:
        """Converte uma linha do banco em objeto Processing."""
        parameters = row["parameters"]
        if isinstance(parameters, str):
            try:
                import ast
                parameters = ast.literal_eval(parameters)
            except (ValueError, SyntaxError):
                parameters = {}

        return Processing(
            id=row["id"],
            project_id=row["project_id"],
            preset=ProcessingPreset(row["preset"]),
            started_at=(
                datetime.fromisoformat(row["started_at"])
                if row["started_at"]
                else None
            ),
            completed_at=(
                datetime.fromisoformat(row["completed_at"])
                if row["completed_at"]
                else None
            ),
            orthomosaic_path=row["orthomosaic_path"],
            dsm_path=row["dsm_path"],
            status=ProcessingStatus(row["status"]),
            parameters=parameters,
            progress=row["progress"],
            log=row["log"],
        )


class IndexMapRepository:
    """Repositorio para operacoes CRUD de mapas de indices."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self._db = db_manager

    def create(self, index_map: IndexMap) -> IndexMap:
        """
        Cria um novo mapa de indice no banco.

        Args:
            index_map: Mapa de indice a ser criado

        Returns:
            Mapa de indice com ID preenchido
        """
        now = datetime.now().isoformat()

        with self._db.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO index_maps (processing_id, index_type, file_path,
                                       created_at, min_value, max_value, mean_value)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    index_map.processing_id,
                    index_map.index_type.value,
                    index_map.file_path,
                    index_map.created_at.isoformat() if index_map.created_at else now,
                    index_map.min_value,
                    index_map.max_value,
                    index_map.mean_value,
                ),
            )
            index_map.id = cursor.lastrowid

        return index_map

    def get_by_id(self, index_map_id: int) -> Optional[IndexMap]:
        """
        Busca um mapa de indice pelo ID.

        Args:
            index_map_id: ID do mapa de indice

        Returns:
            Mapa de indice encontrado ou None
        """
        with self._db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM index_maps WHERE id = ?", (index_map_id,))
            row = cursor.fetchone()

            if row:
                return self._row_to_index_map(row)
            return None

    def get_by_processing(self, processing_id: int) -> list[IndexMap]:
        """
        Lista mapas de indices de um processamento.

        Args:
            processing_id: ID do processamento

        Returns:
            Lista de mapas de indices do processamento
        """
        with self._db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM index_maps WHERE processing_id = ? ORDER BY created_at",
                (processing_id,),
            )
            rows = cursor.fetchall()

            return [self._row_to_index_map(row) for row in rows]

    def _row_to_index_map(self, row: sqlite3.Row) -> IndexMap:
        """Converte uma linha do banco em objeto IndexMap."""
        return IndexMap(
            id=row["id"],
            processing_id=row["processing_id"],
            index_type=IndexType(row["index_type"]),
            file_path=row["file_path"],
            created_at=datetime.fromisoformat(row["created_at"]),
            min_value=row["min_value"],
            max_value=row["max_value"],
            mean_value=row["mean_value"],
        )


class ZoneRepository:
    """Repositorio para operacoes CRUD de zonas."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self._db = db_manager

    def create(self, zone: Zone) -> Zone:
        """
        Cria uma nova zona no banco.

        Args:
            zone: Zona a ser criada

        Returns:
            Zona com ID preenchido
        """
        with self._db.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO zones (index_map_id, zone_class, area_hectares,
                                  percentage, mean_value, threshold_min, threshold_max)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    zone.index_map_id,
                    zone.zone_class.value,
                    zone.area_hectares,
                    zone.percentage,
                    zone.mean_value,
                    zone.threshold_min,
                    zone.threshold_max,
                ),
            )
            zone.id = cursor.lastrowid

        return zone

    def create_batch(self, zones: list[Zone]) -> list[Zone]:
        """
        Cria multiplas zonas em uma unica transacao.

        Args:
            zones: Lista de zonas a serem criadas

        Returns:
            Lista de zonas com IDs preenchidos
        """
        with self._db.transaction() as conn:
            cursor = conn.cursor()

            for zone in zones:
                cursor.execute(
                    """
                    INSERT INTO zones (index_map_id, zone_class, area_hectares,
                                      percentage, mean_value, threshold_min, threshold_max)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        zone.index_map_id,
                        zone.zone_class.value,
                        zone.area_hectares,
                        zone.percentage,
                        zone.mean_value,
                        zone.threshold_min,
                        zone.threshold_max,
                    ),
                )
                zone.id = cursor.lastrowid

        return zones

    def get_by_index_map(self, index_map_id: int) -> list[Zone]:
        """
        Lista zonas de um mapa de indice.

        Args:
            index_map_id: ID do mapa de indice

        Returns:
            Lista de zonas do mapa
        """
        with self._db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM zones WHERE index_map_id = ? ORDER BY threshold_min",
                (index_map_id,),
            )
            rows = cursor.fetchall()

            return [self._row_to_zone(row) for row in rows]

    def delete_by_index_map(self, index_map_id: int) -> int:
        """
        Remove todas as zonas de um mapa de indice.

        Args:
            index_map_id: ID do mapa de indice

        Returns:
            Numero de zonas removidas
        """
        with self._db.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM zones WHERE index_map_id = ?", (index_map_id,))
            return cursor.rowcount

    def _row_to_zone(self, row: sqlite3.Row) -> Zone:
        """Converte uma linha do banco em objeto Zone."""
        return Zone(
            id=row["id"],
            index_map_id=row["index_map_id"],
            zone_class=ZoneClass(row["zone_class"]),
            area_hectares=row["area_hectares"],
            percentage=row["percentage"],
            mean_value=row["mean_value"],
            threshold_min=row["threshold_min"],
            threshold_max=row["threshold_max"],
        )
