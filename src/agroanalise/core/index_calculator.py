"""
Modulo de calculo de indices de vegetacao.

Implementa classes para calculo de NDVI, SAVI, GNDVI
e segmentacao de zonas de vigor vegetativo.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import rasterio
from rasterio.enums import ColorInterp
from skimage.filters import threshold_multiotsu

from agroanalise.core.models import IndexType, Zone, ZoneClass

logger = logging.getLogger(__name__)

# Constante para SAVI
SAVI_L = 0.5

# Classes de zona em ordem crescente de vigor
ZONE_CLASSES = [
    ZoneClass.CRITICO,
    ZoneClass.BAIXO,
    ZoneClass.MEDIO,
    ZoneClass.ALTO,
    ZoneClass.OTIMO,
]


@dataclass
class IndexResult:
    """Resultado de um calculo de indice."""

    data: np.ndarray
    min_value: float
    max_value: float
    mean_value: float
    nodata_mask: np.ndarray
    crs: Optional[str] = None
    transform: Optional[rasterio.Affine] = None


@dataclass
class BandInfo:
    """Informacoes sobre bandas do raster."""

    has_nir: bool = False
    red_band: int = 0
    green_band: int = 0
    blue_band: int = 0
    nir_band: int = 0


class IndexCalculator:
    """
    Calculador de indices de vegetacao.

    Suporta NDVI, SAVI, GNDVI e fallback RGB (ExG).
    """

    def __init__(self) -> None:
        self._current_raster: Optional[rasterio.DatasetReader] = None
        self._band_info: Optional[BandInfo] = None

    def load_raster(self, raster_path: Path) -> BandInfo:
        """
        Carrega um raster GeoTIFF para processamento.

        Args:
            raster_path: Caminho do arquivo GeoTIFF

        Returns:
            Informacoes sobre as bandas encontradas
        """
        self._current_raster = rasterio.open(raster_path)
        self._band_info = self._identify_bands()
        return self._band_info

    def _identify_bands(self) -> BandInfo:
        """Identifica as bandas do raster atual."""
        if not self._current_raster:
            raise ValueError("Nenhum raster carregado")

        band_info = BandInfo()
        num_bands = self._current_raster.count

        # Tenta identificar por interpretacao de cor
        for i in range(1, num_bands + 1):
            interp = self._current_raster.colorinterp[i - 1]
            if interp == ColorInterp.red:
                band_info.red_band = i
            elif interp == ColorInterp.green:
                band_info.green_band = i
            elif interp == ColorInterp.blue:
                band_info.blue_band = i

        # Se nao encontrou por interpretacao, assume RGB convencional
        if band_info.red_band == 0:
            band_info.red_band = 1
        if band_info.green_band == 0:
            band_info.green_band = 2 if num_bands >= 2 else 1
        if band_info.blue_band == 0:
            band_info.blue_band = 3 if num_bands >= 3 else 1

        # Verifica se tem banda NIR (banda 4 em imagens RGBNIR)
        if num_bands >= 4:
            band_info.nir_band = 4
            band_info.has_nir = True

        return band_info

    def calculate_index(
        self,
        index_type: IndexType,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> IndexResult:
        """
        Calcula um indice de vegetacao.

        Args:
            index_type: Tipo de indice a calcular
            progress_callback: Callback para progresso

        Returns:
            Resultado do calculo
        """
        if not self._current_raster or not self._band_info:
            raise ValueError("Nenhum raster carregado")

        if progress_callback:
            progress_callback(10, f"Calculando {index_type.value.upper()}...")

        # Seleciona metodo de calculo
        if index_type == IndexType.NDVI:
            result = self._calculate_ndvi()
        elif index_type == IndexType.SAVI:
            result = self._calculate_savi()
        elif index_type == IndexType.GNDVI:
            result = self._calculate_gndvi()
        elif index_type == IndexType.EXG:
            result = self._calculate_exg()
        else:
            raise ValueError(f"Indice nao suportado: {index_type}")

        if progress_callback:
            progress_callback(100, "Calculo concluido")

        return result

    def _calculate_ndvi(self) -> IndexResult:
        """Calcula NDVI = (NIR - RED) / (NIR + RED)."""
        if not self._band_info.has_nir:
            logger.warning("Raster sem banda NIR, usando fallback ExG")
            return self._calculate_exg()

        nir = self._current_raster.read(self._band_info.nir_band).astype(np.float32)
        red = self._current_raster.read(self._band_info.red_band).astype(np.float32)

        # Mascara para valores invalidos
        nodata = self._current_raster.nodata
        if nodata is not None:
            mask = (nir == nodata) | (red == nodata)
        else:
            mask = np.zeros_like(nir, dtype=bool)

        # Evita divisao por zero
        denominator = nir + red
        denominator[denominator == 0] = np.nan

        # Calcula NDVI
        ndvi = (nir - red) / denominator
        ndvi[mask] = np.nan

        # Limita valores ao range valido
        ndvi = np.clip(ndvi, -1, 1)

        return self._create_result(ndvi, mask)

    def _calculate_savi(self) -> IndexResult:
        """Calcula SAVI = ((NIR - RED) / (NIR + RED + L)) * (1 + L)."""
        if not self._band_info.has_nir:
            logger.warning("Raster sem banda NIR, usando fallback ExG")
            return self._calculate_exg()

        nir = self._current_raster.read(self._band_info.nir_band).astype(np.float32)
        red = self._current_raster.read(self._band_info.red_band).astype(np.float32)

        # Mascara para valores invalidos
        nodata = self._current_raster.nodata
        if nodata is not None:
            mask = (nir == nodata) | (red == nodata)
        else:
            mask = np.zeros_like(nir, dtype=bool)

        # Evita divisao por zero
        denominator = nir + red + SAVI_L
        denominator[denominator == 0] = np.nan

        # Calcula SAVI
        savi = ((nir - red) / denominator) * (1 + SAVI_L)
        savi[mask] = np.nan

        # Limita valores ao range aproximado
        savi = np.clip(savi, -1.5, 1.5)

        return self._create_result(savi, mask)

    def _calculate_gndvi(self) -> IndexResult:
        """Calcula GNDVI = (NIR - GREEN) / (NIR + GREEN)."""
        if not self._band_info.has_nir:
            logger.warning("Raster sem banda NIR, usando fallback ExG")
            return self._calculate_exg()

        nir = self._current_raster.read(self._band_info.nir_band).astype(np.float32)
        green = self._current_raster.read(self._band_info.green_band).astype(np.float32)

        # Mascara para valores invalidos
        nodata = self._current_raster.nodata
        if nodata is not None:
            mask = (nir == nodata) | (green == nodata)
        else:
            mask = np.zeros_like(nir, dtype=bool)

        # Evita divisao por zero
        denominator = nir + green
        denominator[denominator == 0] = np.nan

        # Calcula GNDVI
        gndvi = (nir - green) / denominator
        gndvi[mask] = np.nan

        # Limita valores ao range valido
        gndvi = np.clip(gndvi, -1, 1)

        return self._create_result(gndvi, mask)

    def _calculate_exg(self) -> IndexResult:
        """
        Calcula Excess Green Index (fallback RGB).

        ExG = 2*G - R - B (normalizado)
        """
        red = self._current_raster.read(self._band_info.red_band).astype(np.float32)
        green = self._current_raster.read(self._band_info.green_band).astype(np.float32)
        blue = self._current_raster.read(self._band_info.blue_band).astype(np.float32)

        # Mascara para valores invalidos
        nodata = self._current_raster.nodata
        if nodata is not None:
            mask = (red == nodata) | (green == nodata) | (blue == nodata)
        else:
            mask = np.zeros_like(red, dtype=bool)

        # Normaliza para 0-1
        total = red + green + blue
        total[total == 0] = 1  # Evita divisao por zero

        r_norm = red / total
        g_norm = green / total
        b_norm = blue / total

        # Calcula ExG
        exg = 2 * g_norm - r_norm - b_norm
        exg[mask] = np.nan

        return self._create_result(exg, mask)

    def _create_result(self, data: np.ndarray, mask: np.ndarray) -> IndexResult:
        """Cria objeto de resultado com estatisticas."""
        valid_data = data[~np.isnan(data)]

        return IndexResult(
            data=data,
            min_value=float(np.nanmin(valid_data)) if len(valid_data) > 0 else 0.0,
            max_value=float(np.nanmax(valid_data)) if len(valid_data) > 0 else 0.0,
            mean_value=float(np.nanmean(valid_data)) if len(valid_data) > 0 else 0.0,
            nodata_mask=mask,
            crs=str(self._current_raster.crs) if self._current_raster.crs else None,
            transform=self._current_raster.transform,
        )

    def save_index(
        self,
        result: IndexResult,
        output_path: Path,
        index_type: IndexType,
    ) -> None:
        """
        Salva um indice como GeoTIFF.

        Args:
            result: Resultado do calculo
            output_path: Caminho de saida
            index_type: Tipo de indice (para metadados)
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Configura profile de saida
        profile = self._current_raster.profile.copy()
        profile.update(
            dtype=rasterio.float32,
            count=1,
            compress="lzw",
            nodata=np.nan,
        )

        # Salva o arquivo
        with rasterio.open(output_path, "w", **profile) as dst:
            dst.write(result.data.astype(np.float32), 1)
            dst.update_tags(index_type=index_type.value)

    def close(self) -> None:
        """Fecha o raster atual."""
        if self._current_raster:
            self._current_raster.close()
            self._current_raster = None
            self._band_info = None

    def __enter__(self) -> "IndexCalculator":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


class ZoneSegmenter:
    """
    Segmentador de zonas de vigor vegetativo.

    Usa algoritmo de Otsu multi-classe para segmentacao automatica.
    """

    def __init__(self, num_classes: int = 5) -> None:
        """
        Inicializa o segmentador.

        Args:
            num_classes: Numero de classes de segmentacao (padrao 5)
        """
        self._num_classes = num_classes
        self._thresholds: Optional[np.ndarray] = None

    def segment(
        self,
        index_result: IndexResult,
        thresholds: Optional[list[float]] = None,
    ) -> np.ndarray:
        """
        Segmenta um mapa de indice em zonas.

        Args:
            index_result: Resultado do calculo de indice
            thresholds: Thresholds customizados (opcional)

        Returns:
            Array com classes de zona (0-4)
        """
        data = index_result.data.copy()

        # Substitui NaN por valor fora do range para processamento
        valid_mask = ~np.isnan(data)
        valid_data = data[valid_mask]

        if len(valid_data) == 0:
            return np.zeros_like(data, dtype=np.uint8)

        # Calcula ou usa thresholds fornecidos
        if thresholds is not None:
            self._thresholds = np.array(thresholds)
        else:
            self._thresholds = self._calculate_otsu_thresholds(valid_data)

        # Aplica segmentacao
        segmented = np.zeros_like(data, dtype=np.uint8)

        # Classe 0 (Critico): valores abaixo do primeiro threshold
        segmented[valid_mask & (data < self._thresholds[0])] = 0

        # Classes intermediarias
        for i in range(len(self._thresholds) - 1):
            mask = valid_mask & (data >= self._thresholds[i]) & (data < self._thresholds[i + 1])
            segmented[mask] = i + 1

        # Ultima classe (Otimo): valores acima do ultimo threshold
        segmented[valid_mask & (data >= self._thresholds[-1])] = self._num_classes - 1

        # Marca areas invalidas
        segmented[~valid_mask] = 255  # Valor especial para NoData

        return segmented

    def _calculate_otsu_thresholds(self, data: np.ndarray) -> np.ndarray:
        """
        Calcula thresholds usando metodo de Otsu multi-classe.

        Args:
            data: Dados validos do indice

        Returns:
            Array de thresholds
        """
        try:
            # Otsu multi-classe para n-1 thresholds
            thresholds = threshold_multiotsu(data, classes=self._num_classes)
            return np.array(thresholds)
        except Exception as e:
            logger.warning(f"Erro no Otsu, usando thresholds fixos: {e}")
            # Fallback para thresholds fixos de NDVI
            return np.array([-0.1, 0.1, 0.3, 0.5])

    def get_thresholds(self) -> list[float]:
        """Retorna os thresholds atuais."""
        if self._thresholds is None:
            return []
        return self._thresholds.tolist()

    def calculate_zone_statistics(
        self,
        index_result: IndexResult,
        segmented: np.ndarray,
        pixel_size_m: float = 1.0,
    ) -> list[Zone]:
        """
        Calcula estatisticas para cada zona.

        Args:
            index_result: Resultado do indice
            segmented: Array segmentado
            pixel_size_m: Tamanho do pixel em metros

        Returns:
            Lista de zonas com estatisticas
        """
        zones = []
        data = index_result.data
        valid_mask = ~np.isnan(data)

        # Area de um pixel em hectares
        pixel_area_ha = (pixel_size_m ** 2) / 10000.0

        # Total de pixels validos
        total_valid_pixels = np.sum(valid_mask)

        thresholds = self.get_thresholds()

        for i, zone_class in enumerate(ZONE_CLASSES):
            # Mascara da zona
            if i == 0:
                zone_mask = valid_mask & (segmented == i)
                th_min = float(np.nanmin(data[valid_mask])) if total_valid_pixels > 0 else 0.0
                th_max = thresholds[0] if len(thresholds) > 0 else 0.0
            elif i == len(ZONE_CLASSES) - 1:
                zone_mask = valid_mask & (segmented == i)
                th_min = thresholds[-1] if len(thresholds) > 0 else 0.0
                th_max = float(np.nanmax(data[valid_mask])) if total_valid_pixels > 0 else 1.0
            else:
                zone_mask = valid_mask & (segmented == i)
                th_min = thresholds[i - 1] if len(thresholds) > i - 1 else 0.0
                th_max = thresholds[i] if len(thresholds) > i else 1.0

            # Conta pixels na zona
            zone_pixels = np.sum(zone_mask)

            # Calcula estatisticas
            zone_data = data[zone_mask]

            zone = Zone(
                zone_class=zone_class,
                area_hectares=zone_pixels * pixel_area_ha,
                percentage=(zone_pixels / total_valid_pixels * 100.0) if total_valid_pixels > 0 else 0.0,
                mean_value=float(np.mean(zone_data)) if len(zone_data) > 0 else 0.0,
                threshold_min=th_min,
                threshold_max=th_max,
            )
            zones.append(zone)

        return zones

    def recalculate_with_thresholds(
        self,
        index_result: IndexResult,
        new_thresholds: list[float],
        pixel_size_m: float = 1.0,
    ) -> tuple[np.ndarray, list[Zone]]:
        """
        Recalcula segmentacao com thresholds customizados.

        Args:
            index_result: Resultado do indice
            new_thresholds: Novos thresholds
            pixel_size_m: Tamanho do pixel em metros

        Returns:
            Tupla (array segmentado, lista de zonas)
        """
        # Valida thresholds
        if len(new_thresholds) != self._num_classes - 1:
            raise ValueError(
                f"Numero de thresholds deve ser {self._num_classes - 1}, "
                f"recebido {len(new_thresholds)}"
            )

        # Verifica ordem crescente
        for i in range(len(new_thresholds) - 1):
            if new_thresholds[i] >= new_thresholds[i + 1]:
                raise ValueError("Thresholds devem estar em ordem crescente")

        # Reaplica segmentacao
        segmented = self.segment(index_result, new_thresholds)
        zones = self.calculate_zone_statistics(index_result, segmented, pixel_size_m)

        return segmented, zones
