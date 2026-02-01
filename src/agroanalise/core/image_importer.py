"""
Modulo de importacao e validacao de imagens.

Implementa classes para leitura de metadados EXIF/GPS
e validacao de imagens de drone.
"""

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import exifread
from PIL import Image

from agroanalise.core.models import ImageInfo

logger = logging.getLogger(__name__)

# Extensoes de imagem suportadas
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".tif", ".tiff", ".dng"}


class ImageValidator:
    """
    Validador de imagens com suporte a metadados EXIF/GPS.

    Extrai informacoes de GPS, timestamp e dimensoes
    das imagens para validacao.
    """

    def __init__(self, thumbnail_size: tuple[int, int] = (200, 200)) -> None:
        """
        Inicializa o validador.

        Args:
            thumbnail_size: Tamanho das thumbnails geradas (largura, altura)
        """
        self._thumbnail_size = thumbnail_size

    def validate(self, image_path: Path) -> ImageInfo:
        """
        Valida uma imagem e extrai seus metadados.

        Args:
            image_path: Caminho da imagem

        Returns:
            ImageInfo com os metadados extraidos
        """
        info = ImageInfo(
            path=str(image_path),
            filename=image_path.name,
        )

        # Verifica se arquivo existe
        if not image_path.exists():
            info.is_valid = False
            info.validation_message = "Arquivo nao encontrado"
            return info

        # Verifica extensao
        if image_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            info.is_valid = False
            info.validation_message = f"Extensao nao suportada: {image_path.suffix}"
            return info

        # Obtem tamanho do arquivo
        try:
            info.file_size = image_path.stat().st_size
        except OSError:
            info.file_size = 0

        # Extrai metadados EXIF
        try:
            self._extract_exif(image_path, info)
        except Exception as e:
            logger.warning(f"Erro ao extrair EXIF de {image_path}: {e}")

        # Extrai dimensoes da imagem
        try:
            self._extract_dimensions(image_path, info)
        except Exception as e:
            logger.warning(f"Erro ao extrair dimensoes de {image_path}: {e}")

        return info

    def _extract_exif(self, image_path: Path, info: ImageInfo) -> None:
        """Extrai metadados EXIF da imagem."""
        with open(image_path, "rb") as f:
            tags = exifread.process_file(f, details=False)

        # Extrai coordenadas GPS
        gps_latitude = tags.get("GPS GPSLatitude")
        gps_latitude_ref = tags.get("GPS GPSLatitudeRef")
        gps_longitude = tags.get("GPS GPSLongitude")
        gps_longitude_ref = tags.get("GPS GPSLongitudeRef")
        gps_altitude = tags.get("GPS GPSAltitude")

        if gps_latitude and gps_longitude:
            try:
                info.latitude = self._convert_gps_to_decimal(
                    gps_latitude.values,
                    str(gps_latitude_ref) if gps_latitude_ref else "N",
                )
                info.longitude = self._convert_gps_to_decimal(
                    gps_longitude.values,
                    str(gps_longitude_ref) if gps_longitude_ref else "E",
                )
                info.has_gps = True
            except Exception as e:
                logger.warning(f"Erro ao converter GPS: {e}")

        # Extrai altitude
        if gps_altitude:
            try:
                alt_value = gps_altitude.values[0]
                if hasattr(alt_value, "num") and hasattr(alt_value, "den"):
                    info.altitude = float(alt_value.num) / float(alt_value.den)
                else:
                    info.altitude = float(alt_value)
            except Exception as e:
                logger.warning(f"Erro ao converter altitude: {e}")

        # Extrai timestamp
        date_time = tags.get("EXIF DateTimeOriginal") or tags.get("Image DateTime")
        if date_time:
            try:
                info.timestamp = datetime.strptime(str(date_time), "%Y:%m:%d %H:%M:%S")
            except ValueError:
                pass

    def _convert_gps_to_decimal(self, dms_values: list, ref: str) -> float:
        """
        Converte coordenadas GPS de graus/minutos/segundos para decimal.

        Args:
            dms_values: Lista com [graus, minutos, segundos]
            ref: Referencia (N/S para latitude, E/W para longitude)

        Returns:
            Coordenada em formato decimal
        """
        d = float(dms_values[0].num) / float(dms_values[0].den)
        m = float(dms_values[1].num) / float(dms_values[1].den)
        s = float(dms_values[2].num) / float(dms_values[2].den)

        decimal = d + (m / 60.0) + (s / 3600.0)

        if ref in ("S", "W"):
            decimal = -decimal

        return decimal

    def _extract_dimensions(self, image_path: Path, info: ImageInfo) -> None:
        """Extrai dimensoes da imagem usando PIL."""
        with Image.open(image_path) as img:
            info.width, info.height = img.size

    def generate_thumbnail(
        self, image_path: Path, output_dir: Path
    ) -> Optional[str]:
        """
        Gera thumbnail de uma imagem.

        Args:
            image_path: Caminho da imagem original
            output_dir: Diretorio para salvar a thumbnail

        Returns:
            Caminho da thumbnail ou None se falhar
        """
        try:
            output_dir.mkdir(parents=True, exist_ok=True)

            thumb_path = output_dir / f"thumb_{image_path.stem}.jpg"

            with Image.open(image_path) as img:
                # Converte para RGB se necessario
                if img.mode in ("RGBA", "P"):
                    img = img.convert("RGB")

                img.thumbnail(self._thumbnail_size, Image.Resampling.LANCZOS)
                img.save(thumb_path, "JPEG", quality=85)

            return str(thumb_path)

        except Exception as e:
            logger.warning(f"Erro ao gerar thumbnail de {image_path}: {e}")
            return None


class ImageImporter:
    """
    Importador de imagens com validacao em batch.

    Escaneia pastas e valida conjuntos de imagens
    para processamento fotogrametrico.
    """

    def __init__(self, validator: Optional[ImageValidator] = None) -> None:
        """
        Inicializa o importador.

        Args:
            validator: Validador de imagens (opcional)
        """
        self._validator = validator or ImageValidator()

    def scan_folder(
        self,
        folder_path: Path,
        recursive: bool = True,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> tuple[list[ImageInfo], list[ImageInfo]]:
        """
        Escaneia uma pasta e valida todas as imagens encontradas.

        Args:
            folder_path: Caminho da pasta a escanear
            recursive: Se deve buscar em subpastas
            progress_callback: Callback para progresso (atual, total)

        Returns:
            Tupla com (imagens_validas, imagens_invalidas)
        """
        if not folder_path.exists():
            raise FileNotFoundError(f"Pasta nao encontrada: {folder_path}")

        if not folder_path.is_dir():
            raise NotADirectoryError(f"Caminho nao e uma pasta: {folder_path}")

        # Coleta arquivos de imagem
        image_files = self._collect_image_files(folder_path, recursive)

        if not image_files:
            return [], []

        valid_images = []
        invalid_images = []

        for i, image_path in enumerate(image_files):
            info = self._validator.validate(image_path)

            if info.is_valid:
                valid_images.append(info)
            else:
                invalid_images.append(info)

            if progress_callback:
                progress_callback(i + 1, len(image_files))

        return valid_images, invalid_images

    def _collect_image_files(
        self, folder_path: Path, recursive: bool
    ) -> list[Path]:
        """
        Coleta arquivos de imagem em uma pasta.

        Args:
            folder_path: Caminho da pasta
            recursive: Se deve buscar recursivamente

        Returns:
            Lista de caminhos de imagens
        """
        image_files = []

        if recursive:
            for root, _, files in os.walk(folder_path):
                for filename in files:
                    file_path = Path(root) / filename
                    if file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
                        image_files.append(file_path)
        else:
            for item in folder_path.iterdir():
                if item.is_file() and item.suffix.lower() in SUPPORTED_EXTENSIONS:
                    image_files.append(item)

        # Ordena por nome para consistencia
        image_files.sort(key=lambda p: p.name)

        return image_files

    def generate_thumbnails(
        self,
        images: list[ImageInfo],
        output_dir: Path,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        """
        Gera thumbnails para uma lista de imagens.

        Args:
            images: Lista de ImageInfo
            output_dir: Diretorio para salvar thumbnails
            progress_callback: Callback para progresso
        """
        for i, info in enumerate(images):
            if info.is_valid:
                thumb_path = self._validator.generate_thumbnail(
                    Path(info.path), output_dir
                )
                if thumb_path:
                    info.thumbnail_path = thumb_path

            if progress_callback:
                progress_callback(i + 1, len(images))

    def get_summary(
        self, valid_images: list[ImageInfo], invalid_images: list[ImageInfo]
    ) -> dict:
        """
        Gera um resumo da importacao.

        Args:
            valid_images: Lista de imagens validas
            invalid_images: Lista de imagens invalidas

        Returns:
            Dicionario com estatisticas
        """
        images_with_gps = sum(1 for img in valid_images if img.has_gps)
        images_without_gps = len(valid_images) - images_with_gps

        return {
            "total": len(valid_images) + len(invalid_images),
            "valid": len(valid_images),
            "invalid": len(invalid_images),
            "with_gps": images_with_gps,
            "without_gps": images_without_gps,
            "total_size_mb": sum(img.file_size for img in valid_images) / (1024 * 1024),
        }
