"""
Modelos de dados do AgroAnalise.

Define as dataclasses que representam as entidades
principais do sistema.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional


class ProjectStatus(Enum):
    """Status de um projeto."""

    CREATED = "created"
    IMPORTING = "importing"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"


class ProcessingStatus(Enum):
    """Status de um processamento."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ProcessingPreset(Enum):
    """Presets de processamento ODM."""

    RAPIDO = "rapido"
    BALANCEADO = "balanceado"
    ALTA_PRECISAO = "alta_precisao"


class IndexType(Enum):
    """Tipos de indices de vegetacao."""

    NDVI = "ndvi"
    SAVI = "savi"
    GNDVI = "gndvi"
    EXG = "exg"  # Fallback RGB-only


class ZoneClass(Enum):
    """Classes de zona de vigor vegetativo."""

    CRITICO = "critico"
    BAIXO = "baixo"
    MEDIO = "medio"
    ALTO = "alto"
    OTIMO = "otimo"


@dataclass
class Project:
    """
    Representa um projeto de processamento.

    Um projeto agrupa imagens de uma mesma area/voo
    e pode ter multiplos processamentos.
    """

    id: Optional[int] = None
    name: str = ""
    description: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    image_folder_path: str = ""
    status: ProjectStatus = ProjectStatus.CREATED

    def to_dict(self) -> dict:
        """Converte para dicionario."""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "image_folder_path": self.image_folder_path,
            "status": self.status.value,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        """Cria instancia a partir de dicionario."""
        return cls(
            id=data.get("id"),
            name=data.get("name", ""),
            description=data.get("description", ""),
            created_at=(
                datetime.fromisoformat(data["created_at"])
                if data.get("created_at")
                else datetime.now()
            ),
            updated_at=(
                datetime.fromisoformat(data["updated_at"])
                if data.get("updated_at")
                else datetime.now()
            ),
            image_folder_path=data.get("image_folder_path", ""),
            status=ProjectStatus(data.get("status", "created")),
        )


@dataclass
class Processing:
    """
    Representa um processamento fotogrametrico.

    Vinculado a um projeto, contem os parametros usados
    e caminhos para os resultados.
    """

    id: Optional[int] = None
    project_id: int = 0
    preset: ProcessingPreset = ProcessingPreset.BALANCEADO
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    orthomosaic_path: str = ""
    dsm_path: str = ""
    status: ProcessingStatus = ProcessingStatus.PENDING
    parameters: dict = field(default_factory=dict)
    progress: int = 0
    log: str = ""

    def to_dict(self) -> dict:
        """Converte para dicionario."""
        return {
            "id": self.id,
            "project_id": self.project_id,
            "preset": self.preset.value,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "orthomosaic_path": self.orthomosaic_path,
            "dsm_path": self.dsm_path,
            "status": self.status.value,
            "parameters": str(self.parameters),
            "progress": self.progress,
            "log": self.log,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Processing":
        """Cria instancia a partir de dicionario."""
        parameters = data.get("parameters", {})
        if isinstance(parameters, str):
            try:
                import ast
                parameters = ast.literal_eval(parameters)
            except (ValueError, SyntaxError):
                parameters = {}

        return cls(
            id=data.get("id"),
            project_id=data.get("project_id", 0),
            preset=ProcessingPreset(data.get("preset", "balanceado")),
            started_at=(
                datetime.fromisoformat(data["started_at"])
                if data.get("started_at")
                else None
            ),
            completed_at=(
                datetime.fromisoformat(data["completed_at"])
                if data.get("completed_at")
                else None
            ),
            orthomosaic_path=data.get("orthomosaic_path", ""),
            dsm_path=data.get("dsm_path", ""),
            status=ProcessingStatus(data.get("status", "pending")),
            parameters=parameters,
            progress=data.get("progress", 0),
            log=data.get("log", ""),
        )


@dataclass
class IndexMap:
    """
    Representa um mapa de indice de vegetacao.

    Vinculado a um processamento, contem o tipo de indice
    e caminho para o arquivo GeoTIFF.
    """

    id: Optional[int] = None
    processing_id: int = 0
    index_type: IndexType = IndexType.NDVI
    file_path: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    min_value: float = 0.0
    max_value: float = 0.0
    mean_value: float = 0.0

    def to_dict(self) -> dict:
        """Converte para dicionario."""
        return {
            "id": self.id,
            "processing_id": self.processing_id,
            "index_type": self.index_type.value,
            "file_path": self.file_path,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "mean_value": self.mean_value,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "IndexMap":
        """Cria instancia a partir de dicionario."""
        return cls(
            id=data.get("id"),
            processing_id=data.get("processing_id", 0),
            index_type=IndexType(data.get("index_type", "ndvi")),
            file_path=data.get("file_path", ""),
            created_at=(
                datetime.fromisoformat(data["created_at"])
                if data.get("created_at")
                else datetime.now()
            ),
            min_value=data.get("min_value", 0.0),
            max_value=data.get("max_value", 0.0),
            mean_value=data.get("mean_value", 0.0),
        )


@dataclass
class Zone:
    """
    Representa uma zona segmentada de vigor vegetativo.

    Vinculada a um mapa de indice, contem estatisticas
    e limites da zona.
    """

    id: Optional[int] = None
    index_map_id: int = 0
    zone_class: ZoneClass = ZoneClass.MEDIO
    area_hectares: float = 0.0
    percentage: float = 0.0
    mean_value: float = 0.0
    threshold_min: float = 0.0
    threshold_max: float = 0.0

    def to_dict(self) -> dict:
        """Converte para dicionario."""
        return {
            "id": self.id,
            "index_map_id": self.index_map_id,
            "zone_class": self.zone_class.value,
            "area_hectares": self.area_hectares,
            "percentage": self.percentage,
            "mean_value": self.mean_value,
            "threshold_min": self.threshold_min,
            "threshold_max": self.threshold_max,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Zone":
        """Cria instancia a partir de dicionario."""
        return cls(
            id=data.get("id"),
            index_map_id=data.get("index_map_id", 0),
            zone_class=ZoneClass(data.get("zone_class", "medio")),
            area_hectares=data.get("area_hectares", 0.0),
            percentage=data.get("percentage", 0.0),
            mean_value=data.get("mean_value", 0.0),
            threshold_min=data.get("threshold_min", 0.0),
            threshold_max=data.get("threshold_max", 0.0),
        )


@dataclass
class ImageInfo:
    """
    Representa informacoes de uma imagem importada.

    Contem metadados EXIF/GPS e status de validacao.
    """

    path: str = ""
    filename: str = ""
    has_gps: bool = False
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    altitude: Optional[float] = None
    timestamp: Optional[datetime] = None
    thumbnail_path: str = ""
    width: int = 0
    height: int = 0
    file_size: int = 0
    is_valid: bool = True
    validation_message: str = ""

    def to_dict(self) -> dict:
        """Converte para dicionario."""
        return {
            "path": self.path,
            "filename": self.filename,
            "has_gps": self.has_gps,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "altitude": self.altitude,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "thumbnail_path": self.thumbnail_path,
            "width": self.width,
            "height": self.height,
            "file_size": self.file_size,
            "is_valid": self.is_valid,
            "validation_message": self.validation_message,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ImageInfo":
        """Cria instancia a partir de dicionario."""
        return cls(
            path=data.get("path", ""),
            filename=data.get("filename", ""),
            has_gps=data.get("has_gps", False),
            latitude=data.get("latitude"),
            longitude=data.get("longitude"),
            altitude=data.get("altitude"),
            timestamp=(
                datetime.fromisoformat(data["timestamp"])
                if data.get("timestamp")
                else None
            ),
            thumbnail_path=data.get("thumbnail_path", ""),
            width=data.get("width", 0),
            height=data.get("height", 0),
            file_size=data.get("file_size", 0),
            is_valid=data.get("is_valid", True),
            validation_message=data.get("validation_message", ""),
        )
