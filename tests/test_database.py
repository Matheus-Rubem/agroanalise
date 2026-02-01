"""
Testes para o modulo de banco de dados.

Grupo 2.1: Testes focados para operacoes de banco de dados.
"""

import tempfile
from datetime import datetime
from pathlib import Path

import pytest

from agroanalise.core.database import (
    DatabaseManager,
    IndexMapRepository,
    ProcessingRepository,
    ProjectRepository,
    ZoneRepository,
)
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


@pytest.fixture
def db_manager(temp_dir: Path) -> DatabaseManager:
    """Cria um DatabaseManager com banco temporario."""
    db_path = temp_dir / "test.db"
    manager = DatabaseManager(db_path)
    manager.initialize_schema()
    return manager


@pytest.fixture
def project_repo(db_manager: DatabaseManager) -> ProjectRepository:
    """Cria um repositorio de projetos."""
    return ProjectRepository(db_manager)


@pytest.fixture
def processing_repo(db_manager: DatabaseManager) -> ProcessingRepository:
    """Cria um repositorio de processamentos."""
    return ProcessingRepository(db_manager)


@pytest.fixture
def index_map_repo(db_manager: DatabaseManager) -> IndexMapRepository:
    """Cria um repositorio de mapas de indices."""
    return IndexMapRepository(db_manager)


@pytest.fixture
def zone_repo(db_manager: DatabaseManager) -> ZoneRepository:
    """Cria um repositorio de zonas."""
    return ZoneRepository(db_manager)


class TestProjectRepository:
    """Testes para ProjectRepository."""

    def test_create_project_assigns_id(
        self, project_repo: ProjectRepository
    ) -> None:
        """Verifica que criar projeto atribui ID."""
        project = Project(name="Fazenda Teste", description="Descricao teste")

        created = project_repo.create(project)

        assert created.id is not None
        assert created.id > 0
        assert created.name == "Fazenda Teste"

    def test_get_project_by_id_returns_correct_project(
        self, project_repo: ProjectRepository
    ) -> None:
        """Verifica que busca por ID retorna projeto correto."""
        project = Project(name="Projeto Busca", description="Para teste de busca")
        created = project_repo.create(project)

        found = project_repo.get_by_id(created.id)

        assert found is not None
        assert found.id == created.id
        assert found.name == "Projeto Busca"
        assert found.description == "Para teste de busca"

    def test_list_recent_projects_ordered_by_updated_at(
        self, project_repo: ProjectRepository
    ) -> None:
        """Verifica que projetos recentes sao listados em ordem."""
        project_repo.create(Project(name="Projeto 1"))
        project_repo.create(Project(name="Projeto 2"))
        project_repo.create(Project(name="Projeto 3"))

        recent = project_repo.list_recent(limit=10)

        assert len(recent) == 3
        # O mais recente deve ser o ultimo criado
        assert recent[0].name == "Projeto 3"

    def test_search_projects_by_name_finds_matches(
        self, project_repo: ProjectRepository
    ) -> None:
        """Verifica que busca por nome encontra projetos."""
        project_repo.create(Project(name="Fazenda Norte"))
        project_repo.create(Project(name="Fazenda Sul"))
        project_repo.create(Project(name="Sitio Leste"))

        results = project_repo.search_by_name("Fazenda")

        assert len(results) == 2
        names = [p.name for p in results]
        assert "Fazenda Norte" in names
        assert "Fazenda Sul" in names

    def test_update_project_changes_data(
        self, project_repo: ProjectRepository
    ) -> None:
        """Verifica que atualizar projeto modifica dados."""
        project = Project(name="Nome Original")
        created = project_repo.create(project)

        created.name = "Nome Atualizado"
        created.status = ProjectStatus.COMPLETED
        project_repo.update(created)

        found = project_repo.get_by_id(created.id)
        assert found.name == "Nome Atualizado"
        assert found.status == ProjectStatus.COMPLETED


class TestProcessingRepository:
    """Testes para ProcessingRepository."""

    def test_create_processing_linked_to_project(
        self,
        project_repo: ProjectRepository,
        processing_repo: ProcessingRepository,
    ) -> None:
        """Verifica que processamento e vinculado a projeto."""
        project = project_repo.create(Project(name="Projeto com Processamento"))

        processing = Processing(
            project_id=project.id,
            preset=ProcessingPreset.RAPIDO,
        )
        created = processing_repo.create(processing)

        assert created.id is not None
        assert created.project_id == project.id

    def test_get_processings_by_project(
        self,
        project_repo: ProjectRepository,
        processing_repo: ProcessingRepository,
    ) -> None:
        """Verifica que lista processamentos de um projeto."""
        project = project_repo.create(Project(name="Projeto Multi-Processamento"))

        processing_repo.create(Processing(project_id=project.id, preset=ProcessingPreset.RAPIDO))
        processing_repo.create(Processing(project_id=project.id, preset=ProcessingPreset.BALANCEADO))

        processings = processing_repo.get_by_project(project.id)

        assert len(processings) == 2

    def test_update_processing_status(
        self,
        project_repo: ProjectRepository,
        processing_repo: ProcessingRepository,
    ) -> None:
        """Verifica que atualiza status do processamento."""
        project = project_repo.create(Project(name="Projeto Status"))
        processing = processing_repo.create(
            Processing(project_id=project.id, preset=ProcessingPreset.BALANCEADO)
        )

        processing_repo.update_status(
            processing.id,
            ProcessingStatus.RUNNING,
            progress=50,
            log="Processando...",
        )

        updated = processing_repo.get_by_id(processing.id)
        assert updated.status == ProcessingStatus.RUNNING
        assert updated.progress == 50


class TestIndexMapRepository:
    """Testes para IndexMapRepository."""

    def test_create_and_get_index_map(
        self,
        project_repo: ProjectRepository,
        processing_repo: ProcessingRepository,
        index_map_repo: IndexMapRepository,
    ) -> None:
        """Verifica criacao e busca de mapa de indice."""
        project = project_repo.create(Project(name="Projeto Indices"))
        processing = processing_repo.create(Processing(project_id=project.id))

        index_map = IndexMap(
            processing_id=processing.id,
            index_type=IndexType.NDVI,
            file_path="/path/to/ndvi.tif",
            min_value=-0.5,
            max_value=0.9,
            mean_value=0.4,
        )
        created = index_map_repo.create(index_map)

        found = index_map_repo.get_by_id(created.id)
        assert found is not None
        assert found.index_type == IndexType.NDVI
        assert found.mean_value == 0.4


class TestZoneRepository:
    """Testes para ZoneRepository."""

    def test_create_batch_zones(
        self,
        project_repo: ProjectRepository,
        processing_repo: ProcessingRepository,
        index_map_repo: IndexMapRepository,
        zone_repo: ZoneRepository,
    ) -> None:
        """Verifica criacao de multiplas zonas em batch."""
        project = project_repo.create(Project(name="Projeto Zonas"))
        processing = processing_repo.create(Processing(project_id=project.id))
        index_map = index_map_repo.create(
            IndexMap(processing_id=processing.id, index_type=IndexType.NDVI)
        )

        zones = [
            Zone(
                index_map_id=index_map.id,
                zone_class=ZoneClass.CRITICO,
                area_hectares=5.0,
                percentage=10.0,
            ),
            Zone(
                index_map_id=index_map.id,
                zone_class=ZoneClass.BAIXO,
                area_hectares=10.0,
                percentage=20.0,
            ),
            Zone(
                index_map_id=index_map.id,
                zone_class=ZoneClass.MEDIO,
                area_hectares=15.0,
                percentage=30.0,
            ),
            Zone(
                index_map_id=index_map.id,
                zone_class=ZoneClass.ALTO,
                area_hectares=12.0,
                percentage=24.0,
            ),
            Zone(
                index_map_id=index_map.id,
                zone_class=ZoneClass.OTIMO,
                area_hectares=8.0,
                percentage=16.0,
            ),
        ]

        created = zone_repo.create_batch(zones)

        assert len(created) == 5
        assert all(z.id is not None for z in created)

        # Verifica recuperacao
        found = zone_repo.get_by_index_map(index_map.id)
        assert len(found) == 5
