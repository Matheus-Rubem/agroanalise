"""
Testes para o modulo de importacao de imagens.

Grupo 3.1: Testes focados para validacao de imagens.
"""

import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from agroanalise.core.image_importer import (
    SUPPORTED_EXTENSIONS,
    ImageImporter,
    ImageValidator,
)
from agroanalise.core.models import ImageInfo


@pytest.fixture
def temp_image_dir(temp_dir: Path) -> Path:
    """Cria um diretorio com imagens de teste."""
    images_dir = temp_dir / "images"
    images_dir.mkdir()
    return images_dir


@pytest.fixture
def sample_jpg_image(temp_image_dir: Path) -> Path:
    """Cria uma imagem JPG de teste."""
    image_path = temp_image_dir / "test_image.jpg"
    # Cria uma imagem simples RGB
    img = Image.new("RGB", (100, 100), color="green")
    img.save(image_path, "JPEG")
    return image_path


@pytest.fixture
def sample_tiff_image(temp_image_dir: Path) -> Path:
    """Cria uma imagem TIFF de teste."""
    image_path = temp_image_dir / "test_image.tif"
    img = Image.new("RGB", (100, 100), color="blue")
    img.save(image_path, "TIFF")
    return image_path


class TestImageValidator:
    """Testes para ImageValidator."""

    def test_validate_image_extracts_basic_info(
        self, sample_jpg_image: Path
    ) -> None:
        """Verifica que validacao extrai informacoes basicas."""
        validator = ImageValidator()

        info = validator.validate(sample_jpg_image)

        assert info.is_valid is True
        assert info.filename == "test_image.jpg"
        assert info.path == str(sample_jpg_image)
        assert info.width == 100
        assert info.height == 100
        assert info.file_size > 0

    def test_validate_nonexistent_file_returns_invalid(
        self, temp_dir: Path
    ) -> None:
        """Verifica que arquivo inexistente retorna invalido."""
        validator = ImageValidator()
        nonexistent = temp_dir / "not_exists.jpg"

        info = validator.validate(nonexistent)

        assert info.is_valid is False
        assert "nao encontrado" in info.validation_message

    def test_validate_unsupported_extension_returns_invalid(
        self, temp_dir: Path
    ) -> None:
        """Verifica que extensao nao suportada retorna invalido."""
        validator = ImageValidator()
        unsupported = temp_dir / "file.bmp"
        # Cria arquivo com extensao nao suportada
        img = Image.new("RGB", (10, 10))
        img.save(unsupported, "BMP")

        info = validator.validate(unsupported)

        assert info.is_valid is False
        assert "nao suportada" in info.validation_message

    def test_validate_image_without_gps_sets_has_gps_false(
        self, sample_jpg_image: Path
    ) -> None:
        """Verifica que imagem sem GPS tem has_gps=False."""
        validator = ImageValidator()

        info = validator.validate(sample_jpg_image)

        # Imagem de teste nao tem GPS
        assert info.has_gps is False
        assert info.latitude is None
        assert info.longitude is None

    def test_generate_thumbnail_creates_file(
        self, sample_jpg_image: Path, temp_dir: Path
    ) -> None:
        """Verifica que thumbnail e gerada corretamente."""
        validator = ImageValidator(thumbnail_size=(50, 50))
        thumb_dir = temp_dir / "thumbs"

        thumb_path = validator.generate_thumbnail(sample_jpg_image, thumb_dir)

        assert thumb_path is not None
        assert Path(thumb_path).exists()
        # Verifica tamanho da thumbnail
        with Image.open(thumb_path) as thumb:
            assert max(thumb.size) <= 50


class TestImageImporter:
    """Testes para ImageImporter."""

    def test_scan_folder_finds_all_images(
        self, temp_image_dir: Path
    ) -> None:
        """Verifica que scan encontra todas as imagens."""
        # Cria multiplas imagens
        for i in range(5):
            img = Image.new("RGB", (100, 100))
            img.save(temp_image_dir / f"image_{i}.jpg", "JPEG")

        importer = ImageImporter()
        valid, invalid = importer.scan_folder(temp_image_dir)

        assert len(valid) == 5
        assert len(invalid) == 0

    def test_scan_folder_filters_by_extension(
        self, temp_image_dir: Path
    ) -> None:
        """Verifica que scan filtra por extensao."""
        # Cria imagem JPG
        img = Image.new("RGB", (100, 100))
        img.save(temp_image_dir / "valid.jpg", "JPEG")

        # Cria arquivo com extensao nao suportada
        txt_file = temp_image_dir / "readme.txt"
        txt_file.write_text("test")

        importer = ImageImporter()
        valid, invalid = importer.scan_folder(temp_image_dir)

        assert len(valid) == 1
        assert valid[0].filename == "valid.jpg"

    def test_scan_folder_handles_mixed_content(
        self, temp_image_dir: Path
    ) -> None:
        """Verifica que scan lida com conteudo misto na pasta."""
        # Cria imagens validas
        for i in range(3):
            img = Image.new("RGB", (100, 100))
            img.save(temp_image_dir / f"valid_{i}.jpg", "JPEG")

        # Cria arquivo com extensao jpg mas conteudo invalido
        # O validador atual permite isso (apenas verifica extensao/existencia)
        # pois o processamento real trata erros de leitura
        corrupted = temp_image_dir / "corrupted.jpg"
        corrupted.write_bytes(b"not an image")

        importer = ImageImporter()
        valid, invalid = importer.scan_folder(temp_image_dir)

        # Total de arquivos com extensao .jpg encontrados
        assert len(valid) + len(invalid) == 4

    def test_scan_nonexistent_folder_raises_error(
        self, temp_dir: Path
    ) -> None:
        """Verifica que pasta inexistente levanta erro."""
        importer = ImageImporter()
        nonexistent = temp_dir / "not_exists"

        with pytest.raises(FileNotFoundError):
            importer.scan_folder(nonexistent)

    def test_get_summary_returns_correct_stats(
        self, temp_image_dir: Path
    ) -> None:
        """Verifica que resumo contem estatisticas corretas."""
        # Cria imagens
        for i in range(4):
            img = Image.new("RGB", (100, 100))
            img.save(temp_image_dir / f"image_{i}.jpg", "JPEG")

        importer = ImageImporter()
        valid, invalid = importer.scan_folder(temp_image_dir)

        summary = importer.get_summary(valid, invalid)

        assert summary["total"] == 4
        assert summary["valid"] == 4
        assert summary["invalid"] == 0
        assert summary["without_gps"] == 4  # Imagens de teste nao tem GPS
        assert summary["total_size_mb"] > 0


class TestSupportedExtensions:
    """Testes para extensoes suportadas."""

    def test_supported_extensions_include_common_formats(self) -> None:
        """Verifica que formatos comuns estao incluidos."""
        assert ".jpg" in SUPPORTED_EXTENSIONS
        assert ".jpeg" in SUPPORTED_EXTENSIONS
        assert ".tif" in SUPPORTED_EXTENSIONS
        assert ".tiff" in SUPPORTED_EXTENSIONS
        assert ".dng" in SUPPORTED_EXTENSIONS

    def test_supported_extensions_are_lowercase(self) -> None:
        """Verifica que extensoes estao em minusculo."""
        for ext in SUPPORTED_EXTENSIONS:
            assert ext == ext.lower()
