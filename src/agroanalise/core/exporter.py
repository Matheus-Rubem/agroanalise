"""
Modulo de exportacao de resultados.

Implementa classes para exportacao de GeoTIFFs, Shapefiles e PDFs.
"""

import logging
import os
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import shapes
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from shapely.geometry import shape

from agroanalise.core.models import IndexType, Processing, Project, Zone, ZoneClass

logger = logging.getLogger(__name__)

# Cores para cada classe de zona
ZONE_COLORS = {
    ZoneClass.CRITICO: "#D32F2F",  # Vermelho
    ZoneClass.BAIXO: "#FF9800",    # Laranja
    ZoneClass.MEDIO: "#FFEB3B",    # Amarelo
    ZoneClass.ALTO: "#8BC34A",     # Verde claro
    ZoneClass.OTIMO: "#2E7D32",    # Verde escuro
}

ZONE_NAMES = {
    ZoneClass.CRITICO: "Critico",
    ZoneClass.BAIXO: "Baixo",
    ZoneClass.MEDIO: "Medio",
    ZoneClass.ALTO: "Alto",
    ZoneClass.OTIMO: "Otimo",
}

# Mapeamento de valor para ZoneClass
ZONE_VALUE_MAP = {
    0: ZoneClass.CRITICO,
    1: ZoneClass.BAIXO,
    2: ZoneClass.MEDIO,
    3: ZoneClass.ALTO,
    4: ZoneClass.OTIMO,
}


@dataclass
class ExportConfig:
    """Configuracao de exportacao."""

    export_orthomosaic: bool = True
    export_dsm: bool = True
    export_indices: bool = True
    export_zones_shapefile: bool = True
    export_pdf_report: bool = True
    compression: str = "lzw"


class GeoTIFFExporter:
    """
    Exportador de arquivos GeoTIFF.

    Preserva metadados de projecao e aplica compressao.
    """

    def __init__(self, compression: str = "lzw") -> None:
        """
        Inicializa o exportador.

        Args:
            compression: Tipo de compressao (lzw, deflate, none)
        """
        self._compression = compression

    def export(
        self,
        source_path: Path,
        output_path: Path,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> bool:
        """
        Exporta um GeoTIFF com compressao.

        Args:
            source_path: Caminho do arquivo fonte
            output_path: Caminho de saida
            progress_callback: Callback para progresso

        Returns:
            True se exportado com sucesso
        """
        try:
            if progress_callback:
                progress_callback(10, f"Exportando {output_path.name}...")

            output_path.parent.mkdir(parents=True, exist_ok=True)

            with rasterio.open(source_path) as src:
                profile = src.profile.copy()
                profile.update(
                    compress=self._compression,
                    tiled=True,
                    blockxsize=256,
                    blockysize=256,
                )

                with rasterio.open(output_path, "w", **profile) as dst:
                    for i in range(1, src.count + 1):
                        dst.write(src.read(i), i)

                        if progress_callback:
                            progress = int(10 + (80 * i / src.count))
                            progress_callback(progress, f"Banda {i}/{src.count}")

            if progress_callback:
                progress_callback(100, "Exportacao concluida")

            return True

        except Exception as e:
            logger.error(f"Erro ao exportar GeoTIFF: {e}")
            return False

    def copy_with_metadata(
        self,
        source_path: Path,
        output_path: Path,
    ) -> bool:
        """
        Copia GeoTIFF preservando metadados.

        Args:
            source_path: Caminho do arquivo fonte
            output_path: Caminho de saida

        Returns:
            True se copiado com sucesso
        """
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, output_path)
            return True
        except Exception as e:
            logger.error(f"Erro ao copiar GeoTIFF: {e}")
            return False


class ShapefileExporter:
    """
    Exportador de Shapefiles a partir de zonas raster.

    Converte zonas segmentadas em poligonos vetoriais.
    """

    def export_zones(
        self,
        segmented_raster_path: Path,
        zones: list[Zone],
        output_path: Path,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> bool:
        """
        Exporta zonas segmentadas como Shapefile.

        Args:
            segmented_raster_path: Caminho do raster segmentado
            zones: Lista de zonas com estatisticas
            output_path: Caminho do shapefile de saida
            progress_callback: Callback para progresso

        Returns:
            True se exportado com sucesso
        """
        try:
            if progress_callback:
                progress_callback(10, "Lendo raster de zonas...")

            with rasterio.open(segmented_raster_path) as src:
                data = src.read(1)
                transform = src.transform
                crs = src.crs

            if progress_callback:
                progress_callback(30, "Convertendo para poligonos...")

            # Converte para poligonos
            polygons = []
            zone_classes = []
            zone_names = []
            zone_areas = []
            zone_percentages = []
            zone_means = []

            # Cria mapeamento de classe para estatisticas
            zone_stats = {z.zone_class: z for z in zones}

            for geom, value in shapes(data.astype(np.int16), transform=transform):
                # Converte valor para inteiro
                int_value = int(value)

                if int_value == 255:  # Pula NoData
                    continue

                # Mapeia valor para classe usando o dicionario de mapeamento
                zone_class = ZONE_VALUE_MAP.get(int_value)
                if zone_class is None:
                    continue

                stats = zone_stats.get(zone_class)

                polygons.append(shape(geom))
                zone_classes.append(zone_class.value)
                zone_names.append(ZONE_NAMES.get(zone_class, str(zone_class)))

                if stats:
                    zone_areas.append(stats.area_hectares)
                    zone_percentages.append(stats.percentage)
                    zone_means.append(stats.mean_value)
                else:
                    zone_areas.append(0.0)
                    zone_percentages.append(0.0)
                    zone_means.append(0.0)

            if progress_callback:
                progress_callback(70, "Criando GeoDataFrame...")

            # Verifica se tem poligonos
            if not polygons:
                logger.warning("Nenhum poligono encontrado para exportar")
                return False

            # Cria GeoDataFrame
            gdf = gpd.GeoDataFrame(
                {
                    "classe": zone_classes,
                    "nome": zone_names,
                    "area_ha": zone_areas,
                    "percent": zone_percentages,
                    "media_idx": zone_means,
                    "geometry": polygons,
                },
                crs=crs,
            )

            if progress_callback:
                progress_callback(90, "Salvando Shapefile...")

            # Garante diretorio existe
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # Salva como Shapefile
            gdf.to_file(output_path, driver="ESRI Shapefile", encoding="utf-8")

            if progress_callback:
                progress_callback(100, "Shapefile exportado")

            return True

        except Exception as e:
            logger.error(f"Erro ao exportar Shapefile: {e}")
            return False


class PDFReportGenerator:
    """
    Gerador de relatorios PDF.

    Cria relatorio com resumo do processamento, estatisticas e mapa.
    """

    def __init__(self) -> None:
        self._styles = getSampleStyleSheet()
        self._create_custom_styles()

    def _create_custom_styles(self) -> None:
        """Cria estilos customizados."""
        self._styles.add(
            ParagraphStyle(
                "TitleStyle",
                parent=self._styles["Heading1"],
                fontSize=18,
                spaceAfter=20,
                textColor=colors.HexColor("#2E7D32"),
            )
        )
        self._styles.add(
            ParagraphStyle(
                "SubtitleStyle",
                parent=self._styles["Heading2"],
                fontSize=14,
                spaceAfter=10,
                textColor=colors.HexColor("#333333"),
            )
        )

    def generate(
        self,
        output_path: Path,
        project: Project,
        processing: Processing,
        zones: list[Zone],
        index_type: IndexType,
        thumbnail_path: Optional[Path] = None,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> bool:
        """
        Gera relatorio PDF.

        Args:
            output_path: Caminho do PDF de saida
            project: Dados do projeto
            processing: Dados do processamento
            zones: Lista de zonas com estatisticas
            index_type: Tipo de indice principal
            thumbnail_path: Caminho da imagem de thumbnail
            progress_callback: Callback para progresso

        Returns:
            True se gerado com sucesso
        """
        try:
            if progress_callback:
                progress_callback(10, "Gerando relatorio PDF...")

            output_path.parent.mkdir(parents=True, exist_ok=True)

            doc = SimpleDocTemplate(
                str(output_path),
                pagesize=A4,
                rightMargin=2 * cm,
                leftMargin=2 * cm,
                topMargin=2 * cm,
                bottomMargin=2 * cm,
            )

            elements = []

            # Titulo
            elements.append(Paragraph("AgroAnalise", self._styles["TitleStyle"]))
            elements.append(Paragraph(
                "Relatorio de Analise de Vegetacao",
                self._styles["SubtitleStyle"],
            ))
            elements.append(Spacer(1, 20))

            # Informacoes do projeto
            if progress_callback:
                progress_callback(30, "Adicionando informacoes do projeto...")

            elements.append(Paragraph(
                "Informacoes do Projeto",
                self._styles["Heading2"],
            ))

            project_data = [
                ["Nome do Projeto:", project.name or "Nao especificado"],
                ["Descricao:", project.description or "-"],
                ["Data de Criacao:", project.created_at.strftime("%d/%m/%Y %H:%M") if project.created_at else "-"],
                ["Pasta de Imagens:", project.image_folder_path or "-"],
            ]

            project_table = Table(project_data, colWidths=[5 * cm, 10 * cm])
            project_table.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]))
            elements.append(project_table)
            elements.append(Spacer(1, 20))

            # Informacoes do processamento
            elements.append(Paragraph(
                "Configuracoes do Processamento",
                self._styles["Heading2"],
            ))

            processing_data = [
                ["Preset:", processing.preset.value.replace("_", " ").title()],
                ["Inicio:", processing.started_at.strftime("%d/%m/%Y %H:%M") if processing.started_at else "-"],
                ["Conclusao:", processing.completed_at.strftime("%d/%m/%Y %H:%M") if processing.completed_at else "-"],
                ["Status:", processing.status.value.title()],
            ]

            processing_table = Table(processing_data, colWidths=[5 * cm, 10 * cm])
            processing_table.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]))
            elements.append(processing_table)
            elements.append(Spacer(1, 20))

            # Thumbnail do mapa (se disponivel)
            if thumbnail_path and thumbnail_path.exists():
                if progress_callback:
                    progress_callback(50, "Adicionando mapa ao relatorio...")

                elements.append(Paragraph(
                    f"Mapa de {index_type.value.upper()}",
                    self._styles["Heading2"],
                ))

                img = Image(str(thumbnail_path), width=15 * cm, height=10 * cm)
                elements.append(img)
                elements.append(Spacer(1, 20))

            # Estatisticas por zona
            if progress_callback:
                progress_callback(70, "Adicionando estatisticas...")

            elements.append(Paragraph(
                "Estatisticas por Zona de Vigor",
                self._styles["Heading2"],
            ))

            # Cabecalho da tabela
            zone_header = ["Zona", "Area (ha)", "Porcentagem", "Media do Indice"]
            zone_data = [zone_header]

            for zone in zones:
                zone_data.append([
                    ZONE_NAMES.get(zone.zone_class, str(zone.zone_class)),
                    f"{zone.area_hectares:.2f}",
                    f"{zone.percentage:.1f}%",
                    f"{zone.mean_value:.3f}",
                ])

            # Totais
            total_area = sum(z.area_hectares for z in zones)
            zone_data.append(["TOTAL", f"{total_area:.2f}", "100.0%", "-"])

            zone_table = Table(zone_data, colWidths=[4 * cm, 3.5 * cm, 3.5 * cm, 4 * cm])
            zone_table.setStyle(TableStyle([
                # Cabecalho
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2E7D32")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),

                # Corpo
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("ALIGN", (1, 0), (-1, -1), "CENTER"),

                # Linha de total
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("LINEABOVE", (0, -1), (-1, -1), 1, colors.black),

                # Grid
                ("GRID", (0, 0), (-1, -2), 0.5, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
            ]))

            # Adiciona cores de fundo por zona
            for i, zone in enumerate(zones, start=1):
                zone_color = ZONE_COLORS.get(zone.zone_class, "#FFFFFF")
                zone_table.setStyle(TableStyle([
                    ("BACKGROUND", (0, i), (0, i), colors.HexColor(zone_color)),
                ]))

            elements.append(zone_table)
            elements.append(Spacer(1, 30))

            # Rodape
            if progress_callback:
                progress_callback(90, "Finalizando PDF...")

            footer_text = (
                f"Relatorio gerado em {datetime.now().strftime('%d/%m/%Y as %H:%M')} "
                "pelo AgroAnalise - Sistema de Agricultura de Precisao"
            )
            elements.append(Paragraph(footer_text, self._styles["Normal"]))

            # Gera PDF
            doc.build(elements)

            if progress_callback:
                progress_callback(100, "Relatorio PDF gerado")

            return True

        except Exception as e:
            logger.error(f"Erro ao gerar PDF: {e}")
            return False


class ExportManager:
    """
    Gerenciador de exportacao.

    Coordena a exportacao de todos os resultados do processamento.
    """

    def __init__(self) -> None:
        self._geotiff_exporter = GeoTIFFExporter()
        self._shapefile_exporter = ShapefileExporter()
        self._pdf_generator = PDFReportGenerator()

    def check_disk_space(self, output_dir: Path, required_mb: float) -> tuple[bool, float]:
        """
        Verifica espaco em disco disponivel.

        Args:
            output_dir: Diretorio de saida
            required_mb: Espaco necessario em MB

        Returns:
            Tupla (suficiente, disponivel_mb)
        """
        try:
            # Garante que diretorio existe para verificar espaco
            output_dir.mkdir(parents=True, exist_ok=True)

            stat = os.statvfs(output_dir)
            available_mb = (stat.f_bavail * stat.f_frsize) / (1024 * 1024)

            return available_mb >= required_mb, available_mb

        except Exception as e:
            logger.error(f"Erro ao verificar espaco em disco: {e}")
            return False, 0.0

    def estimate_export_size(
        self,
        orthomosaic_path: Optional[Path],
        dsm_path: Optional[Path],
        index_paths: list[Path],
    ) -> float:
        """
        Estima o tamanho da exportacao em MB.

        Args:
            orthomosaic_path: Caminho do ortomosaico
            dsm_path: Caminho do DSM
            index_paths: Lista de caminhos dos indices

        Returns:
            Tamanho estimado em MB
        """
        total_size = 0

        if orthomosaic_path and orthomosaic_path.exists():
            total_size += orthomosaic_path.stat().st_size

        if dsm_path and dsm_path.exists():
            total_size += dsm_path.stat().st_size

        for path in index_paths:
            if path.exists():
                total_size += path.stat().st_size

        # Adiciona margem para shapefile e PDF
        total_size += 10 * 1024 * 1024  # 10 MB extra

        return total_size / (1024 * 1024)

    def export_all(
        self,
        output_dir: Path,
        project: Project,
        processing: Processing,
        config: ExportConfig,
        orthomosaic_path: Optional[Path] = None,
        dsm_path: Optional[Path] = None,
        index_paths: Optional[dict[IndexType, Path]] = None,
        zones_raster_path: Optional[Path] = None,
        zones: Optional[list[Zone]] = None,
        index_type: IndexType = IndexType.NDVI,
        thumbnail_path: Optional[Path] = None,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> dict[str, bool]:
        """
        Exporta todos os resultados selecionados.

        Args:
            output_dir: Diretorio de saida
            project: Dados do projeto
            processing: Dados do processamento
            config: Configuracao de exportacao
            orthomosaic_path: Caminho do ortomosaico
            dsm_path: Caminho do DSM
            index_paths: Dicionario com caminhos dos indices
            zones_raster_path: Caminho do raster de zonas
            zones: Lista de zonas
            index_type: Tipo de indice principal
            thumbnail_path: Thumbnail para o PDF
            progress_callback: Callback para progresso

        Returns:
            Dicionario com status de cada exportacao
        """
        results = {}
        current_progress = 0

        # Cria diretorio de saida com nome do projeto
        project_name = project.name or "projeto"
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in project_name)
        project_dir = output_dir / safe_name
        project_dir.mkdir(parents=True, exist_ok=True)

        total_steps = sum([
            config.export_orthomosaic and orthomosaic_path is not None,
            config.export_dsm and dsm_path is not None,
            config.export_indices and index_paths is not None,
            config.export_zones_shapefile and zones_raster_path is not None,
            config.export_pdf_report,
        ])

        step = 0

        def update_progress(pct: int, msg: str) -> None:
            if progress_callback:
                base_progress = int(step * 100 / total_steps) if total_steps > 0 else 0
                step_progress = int(pct / total_steps) if total_steps > 0 else pct
                progress_callback(base_progress + step_progress, msg)

        # Exporta ortomosaico
        if config.export_orthomosaic and orthomosaic_path and orthomosaic_path.exists():
            ortho_dir = project_dir / "ortomosaico"
            ortho_output = ortho_dir / "ortomosaico.tif"
            results["orthomosaic"] = self._geotiff_exporter.export(
                orthomosaic_path, ortho_output, update_progress
            )
            step += 1

        # Exporta DSM
        if config.export_dsm and dsm_path and dsm_path.exists():
            dsm_dir = project_dir / "dsm"
            dsm_output = dsm_dir / "dsm.tif"
            results["dsm"] = self._geotiff_exporter.export(
                dsm_path, dsm_output, update_progress
            )
            step += 1

        # Exporta indices
        if config.export_indices and index_paths:
            indices_dir = project_dir / "indices"
            for idx_type, idx_path in index_paths.items():
                if idx_path and idx_path.exists():
                    idx_output = indices_dir / f"{idx_type.value}.tif"
                    results[f"index_{idx_type.value}"] = self._geotiff_exporter.export(
                        idx_path, idx_output, update_progress
                    )
            step += 1

        # Exporta shapefile de zonas
        if config.export_zones_shapefile and zones_raster_path and zones:
            zones_dir = project_dir / "zonas"
            shp_output = zones_dir / "zonas.shp"
            results["zones_shapefile"] = self._shapefile_exporter.export_zones(
                zones_raster_path, zones, shp_output, update_progress
            )
            step += 1

        # Gera relatorio PDF
        if config.export_pdf_report:
            pdf_output = project_dir / "relatorio.pdf"
            results["pdf_report"] = self._pdf_generator.generate(
                pdf_output,
                project,
                processing,
                zones or [],
                index_type,
                thumbnail_path,
                update_progress,
            )
            step += 1

        if progress_callback:
            progress_callback(100, "Exportacao completa")

        return results

    def get_output_structure(self, project_name: str) -> dict[str, str]:
        """
        Retorna a estrutura de pastas da exportacao.

        Args:
            project_name: Nome do projeto

        Returns:
            Dicionario com descricao de cada pasta
        """
        return {
            f"{project_name}/": "Pasta principal do projeto",
            f"{project_name}/ortomosaico/": "Ortomosaico GeoTIFF",
            f"{project_name}/dsm/": "Modelo Digital de Superficie",
            f"{project_name}/indices/": "Mapas de indices (NDVI, SAVI, GNDVI)",
            f"{project_name}/zonas/": "Shapefile de zonas de vigor",
            f"{project_name}/relatorio.pdf": "Relatorio resumido",
        }
