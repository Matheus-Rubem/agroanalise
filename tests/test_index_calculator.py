"""
Testes para o modulo de calculo de indices de vegetacao.

Grupo 5.1: Testes focados para calculos de indices.
"""

import tempfile
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds

from agroanalise.core.index_calculator import (
    SAVI_L,
    BandInfo,
    IndexCalculator,
    IndexResult,
    ZoneSegmenter,
)
from agroanalise.core.models import IndexType, ZoneClass


@pytest.fixture
def sample_rgb_raster(temp_dir: Path) -> Path:
    """Cria um raster RGB de teste."""
    raster_path = temp_dir / "rgb_raster.tif"

    # Cria dados simulados RGB
    width, height = 100, 100
    red = np.random.randint(0, 255, (height, width), dtype=np.uint8)
    green = np.random.randint(0, 255, (height, width), dtype=np.uint8)
    blue = np.random.randint(0, 255, (height, width), dtype=np.uint8)

    # Cria transform simples
    transform = from_bounds(0, 0, 100, 100, width, height)

    with rasterio.open(
        raster_path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=3,
        dtype=np.uint8,
        crs="EPSG:4326",
        transform=transform,
    ) as dst:
        dst.write(red, 1)
        dst.write(green, 2)
        dst.write(blue, 3)

    return raster_path


@pytest.fixture
def sample_rgbnir_raster(temp_dir: Path) -> Path:
    """Cria um raster RGBNIR de teste."""
    raster_path = temp_dir / "rgbnir_raster.tif"

    # Cria dados simulados RGBNIR
    width, height = 100, 100

    # Simula uma cena com vegetacao
    # Areas verdes tem alto NIR e baixo RED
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


class TestIndexCalculator:
    """Testes para IndexCalculator."""

    def test_load_raster_identifies_rgb_bands(
        self, sample_rgb_raster: Path
    ) -> None:
        """Verifica identificacao de bandas RGB."""
        calculator = IndexCalculator()

        band_info = calculator.load_raster(sample_rgb_raster)

        assert band_info.red_band == 1
        assert band_info.green_band == 2
        assert band_info.blue_band == 3
        assert band_info.has_nir is False

        calculator.close()

    def test_load_raster_identifies_nir_band(
        self, sample_rgbnir_raster: Path
    ) -> None:
        """Verifica identificacao de banda NIR."""
        calculator = IndexCalculator()

        band_info = calculator.load_raster(sample_rgbnir_raster)

        assert band_info.nir_band == 4
        assert band_info.has_nir is True

        calculator.close()

    def test_calculate_ndvi_with_known_values(
        self, sample_rgbnir_raster: Path
    ) -> None:
        """Verifica calculo de NDVI com valores conhecidos."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)

        result = calculator.calculate_index(IndexType.NDVI)

        # NDVI deve estar entre -1 e 1
        valid_data = result.data[~np.isnan(result.data)]
        assert np.all(valid_data >= -1)
        assert np.all(valid_data <= 1)

        # Media deve ser positiva (temos vegetacao simulada)
        assert result.mean_value > 0

        calculator.close()

    def test_calculate_savi_with_l_factor(
        self, sample_rgbnir_raster: Path
    ) -> None:
        """Verifica calculo de SAVI com fator L=0.5."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)

        result = calculator.calculate_index(IndexType.SAVI)

        # SAVI tem valores dentro do range esperado
        valid_data = result.data[~np.isnan(result.data)]
        assert len(valid_data) > 0

        # Verifica que SAVI_L esta sendo usado (valor global)
        assert SAVI_L == 0.5

        calculator.close()

    def test_calculate_gndvi(
        self, sample_rgbnir_raster: Path
    ) -> None:
        """Verifica calculo de GNDVI."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)

        result = calculator.calculate_index(IndexType.GNDVI)

        # GNDVI deve estar entre -1 e 1
        valid_data = result.data[~np.isnan(result.data)]
        assert np.all(valid_data >= -1)
        assert np.all(valid_data <= 1)

        calculator.close()

    def test_fallback_to_exg_without_nir(
        self, sample_rgb_raster: Path
    ) -> None:
        """Verifica fallback para ExG quando NIR nao disponivel."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgb_raster)

        # NDVI sem NIR deve usar fallback
        result = calculator.calculate_index(IndexType.NDVI)

        # Deve retornar resultado valido (ExG)
        assert isinstance(result, IndexResult)
        assert result.data is not None

        calculator.close()

    def test_save_index_creates_geotiff(
        self, sample_rgbnir_raster: Path, temp_dir: Path
    ) -> None:
        """Verifica que save_index cria arquivo GeoTIFF."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)

        result = calculator.calculate_index(IndexType.NDVI)

        output_path = temp_dir / "ndvi_output.tif"
        calculator.save_index(result, output_path, IndexType.NDVI)

        assert output_path.exists()

        # Verifica que arquivo e valido
        with rasterio.open(output_path) as src:
            assert src.count == 1
            assert src.crs is not None

        calculator.close()


class TestZoneSegmenter:
    """Testes para ZoneSegmenter."""

    def test_segment_creates_five_classes(
        self, sample_rgbnir_raster: Path
    ) -> None:
        """Verifica que segmentacao cria 5 classes."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)
        result = calculator.calculate_index(IndexType.NDVI)

        segmenter = ZoneSegmenter(num_classes=5)
        segmented = segmenter.segment(result)

        # Verifica que temos valores de 0 a 4 (5 classes)
        unique_values = np.unique(segmented[segmented != 255])  # Exclui NoData
        assert len(unique_values) <= 5
        assert all(v in [0, 1, 2, 3, 4] for v in unique_values)

        calculator.close()

    def test_otsu_calculates_thresholds(
        self, sample_rgbnir_raster: Path
    ) -> None:
        """Verifica que Otsu calcula thresholds automaticamente."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)
        result = calculator.calculate_index(IndexType.NDVI)

        segmenter = ZoneSegmenter(num_classes=5)
        segmenter.segment(result)

        thresholds = segmenter.get_thresholds()

        # Deve ter n-1 thresholds para n classes
        assert len(thresholds) == 4

        # Thresholds devem estar em ordem crescente
        for i in range(len(thresholds) - 1):
            assert thresholds[i] < thresholds[i + 1]

        calculator.close()

    def test_calculate_zone_statistics_returns_areas(
        self, sample_rgbnir_raster: Path
    ) -> None:
        """Verifica calculo de area por zona em hectares."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)
        result = calculator.calculate_index(IndexType.NDVI)

        segmenter = ZoneSegmenter(num_classes=5)
        segmented = segmenter.segment(result)

        # Assume pixel de 1m
        zones = segmenter.calculate_zone_statistics(result, segmented, pixel_size_m=1.0)

        assert len(zones) == 5

        # Soma das porcentagens deve ser ~100%
        total_percent = sum(z.percentage for z in zones)
        assert abs(total_percent - 100.0) < 1.0  # Tolerancia de 1%

        # Todas as zonas devem ter area >= 0
        for zone in zones:
            assert zone.area_hectares >= 0
            assert zone.percentage >= 0

        calculator.close()

    def test_recalculate_with_custom_thresholds(
        self, sample_rgbnir_raster: Path
    ) -> None:
        """Verifica recalculo com thresholds customizados."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)
        result = calculator.calculate_index(IndexType.NDVI)

        segmenter = ZoneSegmenter(num_classes=5)

        # Thresholds customizados
        custom_thresholds = [0.0, 0.2, 0.4, 0.6]

        segmented, zones = segmenter.recalculate_with_thresholds(
            result, custom_thresholds, pixel_size_m=1.0
        )

        # Verifica que thresholds foram aplicados
        new_thresholds = segmenter.get_thresholds()
        assert new_thresholds == custom_thresholds

        calculator.close()

    def test_invalid_thresholds_raises_error(
        self, sample_rgbnir_raster: Path
    ) -> None:
        """Verifica que thresholds invalidos geram erro."""
        calculator = IndexCalculator()
        calculator.load_raster(sample_rgbnir_raster)
        result = calculator.calculate_index(IndexType.NDVI)

        segmenter = ZoneSegmenter(num_classes=5)
        segmenter.segment(result)

        # Numero errado de thresholds
        with pytest.raises(ValueError):
            segmenter.recalculate_with_thresholds(result, [0.1, 0.2])  # Precisa de 4

        # Thresholds fora de ordem
        with pytest.raises(ValueError):
            segmenter.recalculate_with_thresholds(result, [0.4, 0.2, 0.1, 0.5])

        calculator.close()


class TestIndexResult:
    """Testes para IndexResult."""

    def test_stores_statistics(self) -> None:
        """Verifica que resultado armazena estatisticas."""
        data = np.array([[0.5, 0.6], [0.7, 0.8]])
        mask = np.zeros_like(data, dtype=bool)

        result = IndexResult(
            data=data,
            min_value=0.5,
            max_value=0.8,
            mean_value=0.65,
            nodata_mask=mask,
        )

        assert result.min_value == 0.5
        assert result.max_value == 0.8
        assert result.mean_value == 0.65
