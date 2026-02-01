"""
Testes para o modulo de exportacao de resultados.

Grupo 6.1: Testes focados para exportacao.
"""

from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds

from agroanalise.core.exporter import (
    ExportConfig,
    ExportManager,
    GeoTIFFExporter,
    PDFReportGenerator,
    ShapefileExporter,
)
from agroanalise.core.models import (
    IndexType,
    Processing,
    ProcessingPreset,
    ProcessingStatus,
    Project,
    Zone,
    ZoneClass,
)


@pytest.fixture
def sample_geotiff(temp_dir: Path) -> Path:
    """Cria um GeoTIFF de teste."""
    raster_path = temp_dir / "sample.tif"

    width, height = 50, 50
    data = np.random.rand(height, width).astype(np.float32)
    transform = from_bounds(0, 0, 100, 100, width, height)

    with rasterio.open(
        raster_path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=1,
        dtype=np.float32,
        crs="EPSG:4326",
        transform=transform,
    ) as dst:
        dst.write(data, 1)

    return raster_path


@pytest.fixture
def sample_zones_raster(temp_dir: Path) -> Path:
    """Cria um raster de zonas de teste."""
    raster_path = temp_dir / "zones.tif"

    width, height = 50, 50
    # Cria zonas simuladas (0-4)
    data = np.random.randint(0, 5, (height, width)).astype(np.uint8)
    transform = from_bounds(0, 0, 100, 100, width, height)

    with rasterio.open(
        raster_path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=1,
        dtype=np.uint8,
        crs="EPSG:4326",
        transform=transform,
    ) as dst:
        dst.write(data, 1)

    return raster_path


@pytest.fixture
def sample_project() -> Project:
    """Cria um projeto de teste."""
    return Project(
        id=1,
        name="Fazenda Teste",
        description="Projeto para testes de exportacao",
        created_at=datetime.now(),
        image_folder_path="/images",
    )


@pytest.fixture
def sample_processing() -> Processing:
    """Cria um processamento de teste."""
    return Processing(
        id=1,
        project_id=1,
        preset=ProcessingPreset.BALANCEADO,
        started_at=datetime.now(),
        completed_at=datetime.now(),
        status=ProcessingStatus.COMPLETED,
    )


@pytest.fixture
def sample_zones() -> list[Zone]:
    """Cria lista de zonas de teste."""
    return [
        Zone(zone_class=ZoneClass.CRITICO, area_hectares=5.0, percentage=10.0, mean_value=-0.1),
        Zone(zone_class=ZoneClass.BAIXO, area_hectares=10.0, percentage=20.0, mean_value=0.1),
        Zone(zone_class=ZoneClass.MEDIO, area_hectares=15.0, percentage=30.0, mean_value=0.3),
        Zone(zone_class=ZoneClass.ALTO, area_hectares=12.0, percentage=24.0, mean_value=0.5),
        Zone(zone_class=ZoneClass.OTIMO, area_hectares=8.0, percentage=16.0, mean_value=0.7),
    ]


class TestGeoTIFFExporter:
    """Testes para GeoTIFFExporter."""

    def test_export_creates_geotiff_with_compression(
        self, sample_geotiff: Path, temp_dir: Path
    ) -> None:
        """Verifica que exportacao cria GeoTIFF com compressao."""
        exporter = GeoTIFFExporter(compression="lzw")
        output_path = temp_dir / "output" / "exported.tif"

        success = exporter.export(sample_geotiff, output_path)

        assert success is True
        assert output_path.exists()

        # Verifica que arquivo e valido
        with rasterio.open(output_path) as src:
            assert src.count >= 1
            assert src.crs is not None

    def test_export_preserves_crs_and_transform(
        self, sample_geotiff: Path, temp_dir: Path
    ) -> None:
        """Verifica que exportacao preserva CRS e transform."""
        exporter = GeoTIFFExporter()
        output_path = temp_dir / "output" / "exported.tif"

        exporter.export(sample_geotiff, output_path)

        with rasterio.open(sample_geotiff) as src:
            original_crs = src.crs
            original_transform = src.transform

        with rasterio.open(output_path) as dst:
            assert dst.crs == original_crs
            assert dst.transform == original_transform

    def test_copy_with_metadata_preserves_file(
        self, sample_geotiff: Path, temp_dir: Path
    ) -> None:
        """Verifica que copia preserva arquivo."""
        exporter = GeoTIFFExporter()
        output_path = temp_dir / "copied.tif"

        success = exporter.copy_with_metadata(sample_geotiff, output_path)

        assert success is True
        assert output_path.exists()
        assert output_path.stat().st_size == sample_geotiff.stat().st_size


class TestShapefileExporter:
    """Testes para ShapefileExporter."""

    def test_export_zones_creates_shapefile(
        self, sample_zones_raster: Path, sample_zones: list[Zone], temp_dir: Path
    ) -> None:
        """Verifica que exportacao cria Shapefile."""
        exporter = ShapefileExporter()
        output_path = temp_dir / "zones" / "zonas.shp"

        success = exporter.export_zones(
            sample_zones_raster, sample_zones, output_path
        )

        assert success is True
        assert output_path.exists()

        # Verifica que arquivos auxiliares tambem existem
        assert (output_path.parent / "zonas.dbf").exists()
        assert (output_path.parent / "zonas.shx").exists()

    def test_export_zones_includes_attributes(
        self, sample_zones_raster: Path, sample_zones: list[Zone], temp_dir: Path
    ) -> None:
        """Verifica que Shapefile inclui atributos."""
        import geopandas as gpd

        exporter = ShapefileExporter()
        output_path = temp_dir / "zones" / "zonas.shp"

        exporter.export_zones(sample_zones_raster, sample_zones, output_path)

        # Le o shapefile gerado
        gdf = gpd.read_file(output_path)

        # Verifica que tem as colunas esperadas
        assert "classe" in gdf.columns
        assert "nome" in gdf.columns
        assert "area_ha" in gdf.columns
        assert "percent" in gdf.columns
        assert "geometry" in gdf.columns


class TestPDFReportGenerator:
    """Testes para PDFReportGenerator."""

    def test_generate_creates_pdf_file(
        self,
        sample_project: Project,
        sample_processing: Processing,
        sample_zones: list[Zone],
        temp_dir: Path,
    ) -> None:
        """Verifica que gerador cria arquivo PDF."""
        generator = PDFReportGenerator()
        output_path = temp_dir / "relatorio.pdf"

        success = generator.generate(
            output_path,
            sample_project,
            sample_processing,
            sample_zones,
            IndexType.NDVI,
        )

        assert success is True
        assert output_path.exists()
        assert output_path.stat().st_size > 0

    def test_generate_pdf_structure_is_valid(
        self,
        sample_project: Project,
        sample_processing: Processing,
        sample_zones: list[Zone],
        temp_dir: Path,
    ) -> None:
        """Verifica que PDF tem estrutura valida."""
        generator = PDFReportGenerator()
        output_path = temp_dir / "relatorio.pdf"

        generator.generate(
            output_path,
            sample_project,
            sample_processing,
            sample_zones,
            IndexType.NDVI,
        )

        # Verifica que arquivo comeca com assinatura PDF
        with open(output_path, "rb") as f:
            header = f.read(8)
            assert header.startswith(b"%PDF-")


class TestExportManager:
    """Testes para ExportManager."""

    def test_check_disk_space_returns_availability(
        self, temp_dir: Path
    ) -> None:
        """Verifica que verificacao de espaco funciona."""
        manager = ExportManager()

        sufficient, available = manager.check_disk_space(temp_dir, required_mb=1.0)

        # Deve ter pelo menos 1 MB disponivel para testes
        assert isinstance(sufficient, bool)
        assert available > 0

    def test_estimate_export_size_returns_positive(
        self, sample_geotiff: Path
    ) -> None:
        """Verifica que estimativa retorna valor positivo."""
        manager = ExportManager()

        size_mb = manager.estimate_export_size(
            orthomosaic_path=sample_geotiff,
            dsm_path=None,
            index_paths=[sample_geotiff],
        )

        assert size_mb > 0

    def test_export_all_creates_project_structure(
        self,
        sample_geotiff: Path,
        sample_zones_raster: Path,
        sample_project: Project,
        sample_processing: Processing,
        sample_zones: list[Zone],
        temp_dir: Path,
    ) -> None:
        """Verifica que exportacao cria estrutura completa."""
        manager = ExportManager()
        output_dir = temp_dir / "export"

        config = ExportConfig(
            export_orthomosaic=True,
            export_dsm=False,
            export_indices=True,
            export_zones_shapefile=True,
            export_pdf_report=True,
        )

        results = manager.export_all(
            output_dir=output_dir,
            project=sample_project,
            processing=sample_processing,
            config=config,
            orthomosaic_path=sample_geotiff,
            index_paths={IndexType.NDVI: sample_geotiff},
            zones_raster_path=sample_zones_raster,
            zones=sample_zones,
        )

        # Verifica que exportacoes foram bem sucedidas
        assert results.get("orthomosaic") is True
        assert results.get("pdf_report") is True

    def test_get_output_structure_returns_description(self) -> None:
        """Verifica que retorna estrutura de pastas."""
        manager = ExportManager()

        structure = manager.get_output_structure("MeuProjeto")

        assert "MeuProjeto/" in structure
        assert "MeuProjeto/ortomosaico/" in structure
        assert "MeuProjeto/indices/" in structure


class TestExportConfig:
    """Testes para ExportConfig."""

    def test_default_values(self) -> None:
        """Verifica valores padrao da configuracao."""
        config = ExportConfig()

        assert config.export_orthomosaic is True
        assert config.export_dsm is True
        assert config.export_indices is True
        assert config.export_zones_shapefile is True
        assert config.export_pdf_report is True
        assert config.compression == "lzw"

    def test_custom_configuration(self) -> None:
        """Verifica configuracao customizada."""
        config = ExportConfig(
            export_dsm=False,
            export_pdf_report=False,
            compression="deflate",
        )

        assert config.export_dsm is False
        assert config.export_pdf_report is False
        assert config.compression == "deflate"
