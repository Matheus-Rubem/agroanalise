"""
Testes de integracao para o AgroAnalise.

Grupo 8.3: Testes adicionais para gaps criticos.
"""

import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from PIL import Image
from PySide6.QtWidgets import QApplication

from agroanalise.core.config import Config
from agroanalise.core.database import DatabaseManager, ProjectRepository, ProcessingRepository
from agroanalise.core.image_importer import ImageImporter, ImageValidator
from agroanalise.core.models import (
    IndexType,
    Processing,
    ProcessingPreset,
    ProcessingStatus,
    Project,
    ProjectStatus,
    Zone,
    ZoneClass,
)
from agroanalise.core.odm_processor import DockerChecker, ODMOptions, ODMPreset, ProcessingResult
from agroanalise.core.index_calculator import IndexCalculator, ZoneSegmenter
from agroanalise.core.exporter import ExportConfig, ExportManager
from agroanalise.ui.main_window import MainWindow


# Mapeamento de indice para ZoneClass
ZONE_CLASS_MAP = [
    ZoneClass.CRITICO,
    ZoneClass.BAIXO,
    ZoneClass.MEDIO,
    ZoneClass.ALTO,
    ZoneClass.OTIMO,
]


@pytest.fixture
def app():
    """Cria QApplication para testes."""
    instance = QApplication.instance()
    if instance is None:
        instance = QApplication([])
    yield instance


@pytest.fixture
def sample_project_with_processing(temp_dir: Path) -> tuple[Project, Processing]:
    """Cria projeto e processamento no banco de dados."""
    db_path = temp_dir / "test.db"
    db_manager = DatabaseManager(db_path)
    db_manager.initialize_schema()

    project_repo = ProjectRepository(db_manager)
    processing_repo = ProcessingRepository(db_manager)

    project = project_repo.create(
        Project(
            name="Fazenda Integracao",
            description="Projeto para teste de integracao",
            status=ProjectStatus.PROCESSING,
        )
    )

    processing = processing_repo.create(
        Processing(
            project_id=project.id,
            preset=ProcessingPreset.BALANCEADO,
            status=ProcessingStatus.RUNNING,
        )
    )

    return project, processing


@pytest.fixture
def sample_rgbnir_raster(temp_dir: Path) -> Path:
    """Cria um raster RGBNIR de teste para integracao."""
    raster_path = temp_dir / "test_orthomosaic.tif"

    width, height = 100, 100
    vegetation_mask = np.random.random((height, width)) > 0.5

    red = np.where(vegetation_mask, 50, 150).astype(np.float32)
    green = np.where(vegetation_mask, 100, 80).astype(np.float32)
    blue = np.where(vegetation_mask, 40, 120).astype(np.float32)
    nir = np.where(vegetation_mask, 200, 80).astype(np.float32)

    transform = from_bounds(0, 0, 100, 100, width, height)

    with rasterio.open(
        raster_path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=4,
        dtype=np.float32,
        crs="EPSG:4326",
        transform=transform,
    ) as dst:
        dst.write(red, 1)
        dst.write(green, 2)
        dst.write(blue, 3)
        dst.write(nir, 4)

    return raster_path


class TestIntegrationPersistenceAndProcessing:
    """Testes de integracao entre persistencia e processamento."""

    def test_create_project_then_add_processing(self, temp_dir: Path) -> None:
        """Verifica fluxo de criar projeto e adicionar processamento."""
        db_path = temp_dir / "integration.db"
        db_manager = DatabaseManager(db_path)
        db_manager.initialize_schema()

        project_repo = ProjectRepository(db_manager)
        processing_repo = ProcessingRepository(db_manager)

        # Cria projeto
        project = project_repo.create(
            Project(name="Fazenda Integracao", status=ProjectStatus.PROCESSING)
        )
        assert project.id is not None

        # Adiciona processamento
        processing = processing_repo.create(
            Processing(
                project_id=project.id,
                preset=ProcessingPreset.ALTA_PRECISAO,
            )
        )
        assert processing.id is not None
        assert processing.project_id == project.id

        # Atualiza status do processamento
        processing_repo.update_status(
            processing.id,
            ProcessingStatus.COMPLETED,
            progress=100,
            log="Processamento concluido",
        )

        # Atualiza caminhos dos resultados
        processing_repo.update_paths(
            processing.id,
            orthomosaic_path="/output/ortho.tif",
            dsm_path="/output/dsm.tif",
        )

        # Verifica que processamento foi atualizado
        updated = processing_repo.get_by_id(processing.id)
        assert updated.status == ProcessingStatus.COMPLETED
        assert updated.orthomosaic_path == "/output/ortho.tif"

        # Atualiza status do projeto
        project.status = ProjectStatus.COMPLETED
        project_repo.update(project)

        # Verifica que projeto foi atualizado
        final_project = project_repo.get_by_id(project.id)
        assert final_project.status == ProjectStatus.COMPLETED

    def test_project_lists_all_associated_processings(self, temp_dir: Path) -> None:
        """Verifica que projeto lista todos seus processamentos."""
        db_path = temp_dir / "multi_processing.db"
        db_manager = DatabaseManager(db_path)
        db_manager.initialize_schema()

        project_repo = ProjectRepository(db_manager)
        processing_repo = ProcessingRepository(db_manager)

        project = project_repo.create(Project(name="Fazenda Multi-Processamento"))

        # Cria 3 processamentos
        presets = [ProcessingPreset.RAPIDO, ProcessingPreset.BALANCEADO, ProcessingPreset.ALTA_PRECISAO]
        for preset in presets:
            processing_repo.create(
                Processing(project_id=project.id, preset=preset)
            )

        # Lista processamentos
        processings = processing_repo.get_by_project(project.id)
        assert len(processings) == 3
        assert {p.preset for p in processings} == set(presets)


class TestIntegrationUIAndCalculation:
    """Testes de integracao entre UI e calculo de indices."""

    def test_configure_step_returns_valid_odm_options(self, app) -> None:
        """Verifica que ConfigureStep retorna opcoes ODM validas."""
        from agroanalise.ui.steps.step_configure import ConfigureStep

        Config.reset()
        step = ConfigureStep()
        step.set_num_images(50)

        # Seleciona preset Alta Precisao
        step._precisao_radio.setChecked(True)
        data = step.get_data()

        assert data["preset"] == ODMPreset.ALTA_PRECISAO
        options = data["options"]
        assert isinstance(options, ODMOptions)
        assert options.dsm is True
        assert options.orthophoto_resolution == 2.0
        assert data["estimated_time"] > 0

        Config.reset()

    def test_index_calculation_and_segmentation_workflow(
        self, sample_rgbnir_raster: Path
    ) -> None:
        """Verifica fluxo de calculo de indices e segmentacao."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)

        # Calcula NDVI
        ndvi_result = calculator.calculate_index(IndexType.NDVI)
        assert ndvi_result.data is not None
        assert -1 <= ndvi_result.min_value <= 1
        assert -1 <= ndvi_result.max_value <= 1

        # Segmenta
        segmenter = ZoneSegmenter(num_classes=5)
        segmented = segmenter.segment(ndvi_result)
        zones = segmenter.calculate_zone_statistics(ndvi_result, segmented)

        # Verifica 5 zonas
        assert len(zones) == 5
        total_percent = sum(z.percentage for z in zones)
        assert abs(total_percent - 100.0) < 1.0

        # Calcula SAVI para comparacao
        savi_result = calculator.calculate_index(IndexType.SAVI)
        assert savi_result.data is not None

        calculator.close()


class TestIntegrationDockerUnavailable:
    """Testes de comportamento quando Docker nao esta disponivel."""

    def test_docker_unavailable_returns_clear_error(self) -> None:
        """Verifica que Docker indisponivel retorna erro claro."""
        checker = DockerChecker()

        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = FileNotFoundError()

            installed, message = checker.check_docker_installed()

            assert installed is False
            assert "nao esta instalado" in message.lower()

    def test_docker_service_stopped_returns_clear_error(self) -> None:
        """Verifica que servico Docker parado retorna erro claro."""
        checker = DockerChecker()

        with patch("subprocess.run") as mock_run:
            # Docker instalado mas nao rodando
            def mock_side_effect(*args, **kwargs):
                cmd = args[0]
                if "--version" in cmd:
                    return MagicMock(returncode=0, stdout="Docker version 24.0.0")
                else:  # docker info
                    return MagicMock(returncode=1, stderr="Cannot connect to Docker daemon")

            mock_run.side_effect = mock_side_effect

            installed, _ = checker.check_docker_installed()
            assert installed is True

            running, message = checker.check_docker_running()
            assert running is False
            assert "nao esta rodando" in message.lower()


class TestIntegrationImportAndValidation:
    """Testes de integracao para importacao e validacao de imagens."""

    def test_import_folder_with_mixed_files(self, temp_dir: Path) -> None:
        """Verifica importacao de pasta com arquivos mistos."""
        images_dir = temp_dir / "mixed_images"
        images_dir.mkdir()

        # Cria imagens validas
        for i in range(3):
            img = Image.new("RGB", (100, 100), color="green")
            img.save(images_dir / f"valid_{i}.jpg", "JPEG")

        # Cria arquivos nao-imagem
        (images_dir / "readme.txt").write_text("Info do projeto")
        (images_dir / "config.json").write_text("{}")

        # Cria subdiretorio (nao deve ser escaneado em modo nao-recursivo)
        subdir = images_dir / "backup"
        subdir.mkdir()

        importer = ImageImporter()
        valid, invalid = importer.scan_folder(images_dir)

        # Deve encontrar apenas as 3 imagens JPG
        assert len(valid) == 3
        assert all(v.filename.endswith(".jpg") for v in valid)

    def test_validator_handles_image_without_exif(self, temp_dir: Path) -> None:
        """Verifica que validador trata imagem sem EXIF."""
        images_dir = temp_dir / "no_exif"
        images_dir.mkdir()

        # Cria imagem simples sem metadados EXIF
        img = Image.new("RGB", (100, 100))
        img_path = images_dir / "no_exif.jpg"
        img.save(img_path, "JPEG")

        validator = ImageValidator()
        info = validator.validate(img_path)

        assert info.is_valid is True
        assert info.has_gps is False
        assert info.timestamp is None


class TestIntegrationExportWorkflow:
    """Testes de integracao para fluxo de exportacao."""

    def test_export_workflow_creates_all_files(
        self, sample_rgbnir_raster: Path, temp_dir: Path
    ) -> None:
        """Verifica que fluxo de exportacao cria todos os arquivos."""
        # Calcula indices
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)
        ndvi_result = calculator.calculate_index(IndexType.NDVI)

        # Segmenta
        segmenter = ZoneSegmenter(num_classes=5)
        segmented = segmenter.segment(ndvi_result)
        zones = segmenter.calculate_zone_statistics(ndvi_result, segmented)

        # Salva indice em arquivo temporario
        index_path = temp_dir / "ndvi.tif"
        calculator.save_index(ndvi_result, index_path, IndexType.NDVI)

        # Salva zonas em raster
        zones_path = temp_dir / "zones.tif"
        with rasterio.open(sample_rgbnir_raster) as src:
            profile = src.profile.copy()
            profile.update(dtype=np.uint8, count=1)

            with rasterio.open(zones_path, "w", **profile) as dst:
                dst.write(segmented.astype(np.uint8), 1)

        calculator.close()

        # Cria objetos de projeto e processamento
        project = Project(
            id=1,
            name="Fazenda Export Test",
            description="Teste de exportacao",
            created_at=datetime.now(),
        )
        processing = Processing(
            id=1,
            project_id=1,
            preset=ProcessingPreset.BALANCEADO,
            status=ProcessingStatus.COMPLETED,
            started_at=datetime.now(),
            completed_at=datetime.now(),
        )

        # Converte zonas para modelo usando mapeamento
        zone_models = [
            Zone(
                zone_class=ZONE_CLASS_MAP[i],
                area_hectares=z.area_hectares,
                percentage=z.percentage,
                mean_value=z.mean_value,
            )
            for i, z in enumerate(zones)
        ]

        # Exporta
        manager = ExportManager()
        output_dir = temp_dir / "export_output"

        config = ExportConfig(
            export_orthomosaic=True,
            export_dsm=False,
            export_indices=True,
            export_zones_shapefile=True,
            export_pdf_report=True,
        )

        results = manager.export_all(
            output_dir=output_dir,
            project=project,
            processing=processing,
            config=config,
            orthomosaic_path=sample_rgbnir_raster,
            index_paths={IndexType.NDVI: index_path},
            zones_raster_path=zones_path,
            zones=zone_models,
            index_type=IndexType.NDVI,
        )

        # Verifica resultados (chave e 'index_ndvi' no manager)
        assert results.get("orthomosaic") is True
        assert results.get("index_ndvi") is True
        assert results.get("zones_shapefile") is True
        assert results.get("pdf_report") is True


class TestIntegrationWizardNavigation:
    """Testes de integracao para navegacao do wizard."""

    def test_wizard_navigation_through_all_steps(self, app) -> None:
        """Verifica navegacao por todas as etapas do wizard."""
        Config.reset()
        window = MainWindow()

        # Verifica estado inicial
        assert window.get_current_step() == 0
        assert window._btn_back.isEnabled() is False

        # Navega para frente ate a ultima etapa
        for expected_step in range(1, 5):
            window._go_next()
            assert window.get_current_step() == expected_step
            assert window._btn_back.isEnabled() is True

        # Navega para tras ate a primeira etapa
        for expected_step in range(3, -1, -1):
            window._go_back()
            assert window.get_current_step() == expected_step

        assert window._btn_back.isEnabled() is False

        window.close()
        Config.reset()

    def test_step_completion_affects_next_button(self, app) -> None:
        """Verifica que completude da etapa afeta botao Proximo."""
        Config.reset()
        window = MainWindow()

        # Desabilita manualmente
        window.set_next_enabled(False)
        assert window._btn_next.isEnabled() is False

        # Habilita
        window.set_next_enabled(True)
        assert window._btn_next.isEnabled() is True

        window.close()
        Config.reset()


class TestEdgeCases:
    """Testes de casos de borda."""

    def test_calculate_index_on_uniform_raster(self, temp_dir: Path) -> None:
        """Verifica calculo de indice em raster uniforme."""
        raster_path = temp_dir / "uniform.tif"

        # Cria raster com valores uniformes
        width, height = 50, 50
        red = np.full((height, width), 100, dtype=np.float32)
        green = np.full((height, width), 100, dtype=np.float32)
        blue = np.full((height, width), 100, dtype=np.float32)
        nir = np.full((height, width), 100, dtype=np.float32)

        transform = from_bounds(0, 0, 50, 50, width, height)

        with rasterio.open(
            raster_path,
            "w",
            driver="GTiff",
            height=height,
            width=width,
            count=4,
            dtype=np.float32,
            crs="EPSG:4326",
            transform=transform,
        ) as dst:
            dst.write(red, 1)
            dst.write(green, 2)
            dst.write(blue, 3)
            dst.write(nir, 4)

        calculator = IndexCalculator()
        calculator.load_raster(raster_path)

        # NDVI com NIR=RED deve ser 0
        result = calculator.calculate_index(IndexType.NDVI)
        valid_data = result.data[~np.isnan(result.data)]

        # Todos valores devem ser 0 ou muito proximos
        assert np.allclose(valid_data, 0, atol=0.01)

        calculator.close()

    def test_empty_folder_import(self, temp_dir: Path) -> None:
        """Verifica importacao de pasta vazia."""
        empty_dir = temp_dir / "empty"
        empty_dir.mkdir()

        importer = ImageImporter()
        valid, invalid = importer.scan_folder(empty_dir)

        assert len(valid) == 0
        assert len(invalid) == 0

        summary = importer.get_summary(valid, invalid)
        assert summary["total"] == 0
        assert summary["valid"] == 0
