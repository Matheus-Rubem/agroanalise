"""
Modulo de integracao com OpenDroneMap via PyODM.

Implementa classes para processamento fotogrametrico
de imagens de drone.
"""

import logging
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)


class ODMPreset(Enum):
    """Presets de processamento ODM."""

    RAPIDO = "rapido"
    BALANCEADO = "balanceado"
    ALTA_PRECISAO = "alta_precisao"


@dataclass
class ODMOptions:
    """Opcoes de processamento ODM."""

    # Opcoes basicas
    dsm: bool = True
    orthophoto_resolution: float = 5.0
    fast_orthophoto: bool = False
    feature_quality: str = "medium"

    # Opcoes avancadas
    min_num_features: int = 10000
    matcher_neighbors: int = 8
    mesh_octree_depth: int = 11

    @classmethod
    def from_preset(cls, preset: ODMPreset) -> "ODMOptions":
        """
        Cria opcoes a partir de um preset.

        Args:
            preset: Preset de processamento

        Returns:
            Opcoes configuradas para o preset
        """
        if preset == ODMPreset.RAPIDO:
            return cls(
                dsm=False,
                orthophoto_resolution=10.0,
                fast_orthophoto=True,
                feature_quality="low",
                min_num_features=8000,
                matcher_neighbors=6,
                mesh_octree_depth=9,
            )
        elif preset == ODMPreset.BALANCEADO:
            return cls(
                dsm=True,
                orthophoto_resolution=5.0,
                fast_orthophoto=False,
                feature_quality="medium",
                min_num_features=10000,
                matcher_neighbors=8,
                mesh_octree_depth=11,
            )
        else:  # ALTA_PRECISAO
            return cls(
                dsm=True,
                orthophoto_resolution=2.0,
                fast_orthophoto=False,
                feature_quality="ultra",
                min_num_features=15000,
                matcher_neighbors=10,
                mesh_octree_depth=12,
            )

    def to_dict(self) -> dict:
        """Converte para dicionario de parametros ODM."""
        params = {
            "dsm": self.dsm,
            "orthophoto-resolution": self.orthophoto_resolution,
            "fast-orthophoto": self.fast_orthophoto,
            "feature-quality": self.feature_quality,
            "min-num-features": self.min_num_features,
            "matcher-neighbors": self.matcher_neighbors,
            "mesh-octree-depth": self.mesh_octree_depth,
        }
        return params

    def estimate_time(self, num_images: int) -> int:
        """
        Estima o tempo de processamento em minutos.

        Args:
            num_images: Numero de imagens

        Returns:
            Tempo estimado em minutos
        """
        # Fatores baseados em testes empiricos
        base_time = 5  # minutos minimo

        # Tempo por imagem varia com preset
        if self.feature_quality == "low":
            time_per_image = 0.15
        elif self.feature_quality == "medium":
            time_per_image = 0.3
        else:  # ultra
            time_per_image = 0.6

        # Fator de resolucao
        resolution_factor = 10.0 / self.orthophoto_resolution

        estimated = base_time + (num_images * time_per_image * resolution_factor)
        return int(estimated)


class DockerChecker:
    """
    Verificador de disponibilidade do Docker e ODM.

    Verifica se Docker esta instalado, rodando e se
    a imagem do ODM esta disponivel.
    """

    ODM_IMAGE = "opendronemap/odm"

    def check_docker_installed(self) -> tuple[bool, str]:
        """
        Verifica se Docker esta instalado.

        Returns:
            Tupla (disponivel, mensagem)
        """
        try:
            result = subprocess.run(
                ["docker", "--version"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                return True, f"Docker instalado: {result.stdout.strip()}"
            return False, "Docker nao esta respondendo corretamente"
        except FileNotFoundError:
            return False, "Docker nao esta instalado no sistema"
        except subprocess.TimeoutExpired:
            return False, "Tempo esgotado ao verificar Docker"
        except Exception as e:
            return False, f"Erro ao verificar Docker: {str(e)}"

    def check_docker_running(self) -> tuple[bool, str]:
        """
        Verifica se o servico Docker esta rodando.

        Returns:
            Tupla (rodando, mensagem)
        """
        try:
            result = subprocess.run(
                ["docker", "info"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                return True, "Docker esta rodando"
            return False, "Docker nao esta rodando. Inicie o servico Docker."
        except FileNotFoundError:
            return False, "Docker nao esta instalado"
        except subprocess.TimeoutExpired:
            return False, "Tempo esgotado ao verificar servico Docker"
        except Exception as e:
            return False, f"Erro ao verificar Docker: {str(e)}"

    def check_odm_image(self) -> tuple[bool, str]:
        """
        Verifica se a imagem ODM esta disponivel.

        Returns:
            Tupla (disponivel, mensagem)
        """
        try:
            result = subprocess.run(
                ["docker", "images", "-q", self.ODM_IMAGE],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0 and result.stdout.strip():
                return True, f"Imagem {self.ODM_IMAGE} esta disponivel"
            return (
                False,
                f"Imagem {self.ODM_IMAGE} nao encontrada. "
                f"Execute: docker pull {self.ODM_IMAGE}",
            )
        except Exception as e:
            return False, f"Erro ao verificar imagem ODM: {str(e)}"

    def check_all(self) -> tuple[bool, list[str]]:
        """
        Executa todas as verificacoes.

        Returns:
            Tupla (tudo_ok, lista_de_mensagens)
        """
        messages = []

        installed, msg = self.check_docker_installed()
        messages.append(msg)
        if not installed:
            return False, messages

        running, msg = self.check_docker_running()
        messages.append(msg)
        if not running:
            return False, messages

        has_image, msg = self.check_odm_image()
        messages.append(msg)

        return has_image, messages


@dataclass
class ProcessingResult:
    """Resultado de um processamento ODM."""

    success: bool = False
    orthomosaic_path: str = ""
    dsm_path: str = ""
    error_message: str = ""
    log: str = ""
    processing_time: float = 0.0


class ODMProcessor:
    """
    Processador de imagens via OpenDroneMap.

    Utiliza PyODM para comunicacao com servidor ODM
    ou executa diretamente via Docker.
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 3000,
        use_docker_direct: bool = True,
    ) -> None:
        """
        Inicializa o processador ODM.

        Args:
            host: Host do servidor ODM
            port: Porta do servidor ODM
            use_docker_direct: Se True, usa Docker diretamente
        """
        self._host = host
        self._port = port
        self._use_docker_direct = use_docker_direct
        self._docker_checker = DockerChecker()
        self._current_task = None
        self._cancelled = False

    def check_availability(self) -> tuple[bool, str]:
        """
        Verifica se ODM esta disponivel para uso.

        Returns:
            Tupla (disponivel, mensagem)
        """
        if self._use_docker_direct:
            ok, messages = self._docker_checker.check_all()
            return ok, "\n".join(messages)

        # Verificacao via PyODM
        try:
            from pyodm import Node

            node = Node(self._host, self._port)
            info = node.info()
            return True, f"Servidor ODM disponivel: {info.version}"
        except Exception as e:
            return False, f"Servidor ODM nao disponivel: {str(e)}"

    def process(
        self,
        image_folder: Path,
        output_folder: Path,
        options: ODMOptions,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> ProcessingResult:
        """
        Processa imagens e gera ortomosaico.

        Args:
            image_folder: Pasta com imagens de entrada
            output_folder: Pasta para resultados
            options: Opcoes de processamento
            progress_callback: Callback para progresso (percentual, mensagem)

        Returns:
            Resultado do processamento
        """
        self._cancelled = False
        result = ProcessingResult()
        start_time = time.time()

        try:
            if self._use_docker_direct:
                result = self._process_docker(
                    image_folder, output_folder, options, progress_callback
                )
            else:
                result = self._process_pyodm(
                    image_folder, output_folder, options, progress_callback
                )
        except Exception as e:
            result.success = False
            result.error_message = f"Erro no processamento: {str(e)}"
            logger.exception("Erro ao processar imagens")

        result.processing_time = time.time() - start_time
        return result

    def _process_docker(
        self,
        image_folder: Path,
        output_folder: Path,
        options: ODMOptions,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> ProcessingResult:
        """Processa usando Docker diretamente."""
        result = ProcessingResult()

        # Cria pasta de saida
        output_folder.mkdir(parents=True, exist_ok=True)

        # Monta comando Docker
        cmd = self._build_docker_command(image_folder, output_folder, options)

        if progress_callback:
            progress_callback(0, "Iniciando processamento ODM...")

        log_lines = []

        try:
            # Executa o comando
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )

            self._current_task = process
            progress = 0

            # Le output em tempo real
            while True:
                if self._cancelled:
                    process.terminate()
                    result.error_message = "Processamento cancelado pelo usuario"
                    break

                line = process.stdout.readline()
                if not line and process.poll() is not None:
                    break

                if line:
                    log_lines.append(line.strip())
                    # Tenta extrair progresso do log
                    new_progress = self._parse_progress(line, progress)
                    if new_progress != progress:
                        progress = new_progress
                        if progress_callback:
                            progress_callback(progress, line.strip()[:100])

            # Verifica resultado
            return_code = process.returncode

            result.log = "\n".join(log_lines)

            if return_code == 0 and not self._cancelled:
                # Localiza arquivos de saida
                ortho_path = self._find_output_file(
                    output_folder, "odm_orthophoto", "odm_orthophoto.tif"
                )
                dsm_path = self._find_output_file(
                    output_folder, "odm_dem", "dsm.tif"
                )

                if ortho_path:
                    result.orthomosaic_path = str(ortho_path)
                    result.success = True
                    if progress_callback:
                        progress_callback(100, "Processamento concluido!")
                else:
                    result.error_message = "Ortomosaico nao foi gerado"

                if dsm_path:
                    result.dsm_path = str(dsm_path)

            elif not self._cancelled:
                result.error_message = f"Processamento falhou (codigo {return_code})"

        except Exception as e:
            result.error_message = f"Erro ao executar Docker: {str(e)}"
            logger.exception("Erro no processamento Docker")

        finally:
            self._current_task = None

        return result

    def _process_pyodm(
        self,
        image_folder: Path,
        output_folder: Path,
        options: ODMOptions,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> ProcessingResult:
        """Processa usando PyODM."""
        result = ProcessingResult()

        try:
            from pyodm import Node

            node = Node(self._host, self._port)

            # Lista imagens
            images = list(image_folder.glob("*.jpg")) + list(image_folder.glob("*.JPG"))
            images += list(image_folder.glob("*.tif")) + list(image_folder.glob("*.TIF"))

            if not images:
                result.error_message = "Nenhuma imagem encontrada na pasta"
                return result

            if progress_callback:
                progress_callback(5, f"Enviando {len(images)} imagens...")

            # Cria task
            task = node.create_task(
                [str(img) for img in images],
                options.to_dict(),
            )
            self._current_task = task

            # Monitora progresso
            while True:
                if self._cancelled:
                    task.cancel()
                    result.error_message = "Processamento cancelado"
                    break

                info = task.info()

                if info.status.value == "COMPLETED":
                    if progress_callback:
                        progress_callback(95, "Baixando resultados...")

                    # Download dos resultados
                    output_folder.mkdir(parents=True, exist_ok=True)
                    task.download_assets(str(output_folder))

                    # Localiza arquivos
                    ortho_path = output_folder / "odm_orthophoto" / "odm_orthophoto.tif"
                    dsm_path = output_folder / "odm_dem" / "dsm.tif"

                    if ortho_path.exists():
                        result.orthomosaic_path = str(ortho_path)
                        result.success = True
                    if dsm_path.exists():
                        result.dsm_path = str(dsm_path)

                    if progress_callback:
                        progress_callback(100, "Processamento concluido!")
                    break

                elif info.status.value == "FAILED":
                    result.error_message = f"Task falhou: {info.last_error}"
                    break

                elif info.status.value == "CANCELED":
                    result.error_message = "Task foi cancelada"
                    break

                else:
                    progress = int(info.progress * 100) if info.progress else 0
                    if progress_callback:
                        progress_callback(progress, f"Processando... {progress}%")

                time.sleep(5)

        except ImportError:
            result.error_message = "PyODM nao esta instalado"
        except Exception as e:
            result.error_message = f"Erro PyODM: {str(e)}"
            logger.exception("Erro no processamento PyODM")
        finally:
            self._current_task = None

        return result

    def _build_docker_command(
        self,
        image_folder: Path,
        output_folder: Path,
        options: ODMOptions,
    ) -> list[str]:
        """Monta o comando Docker para processamento."""
        # ODM escreve resultados na mesma pasta do projeto
        # Precisamos criar estrutura: output_folder/images/ com as imagens
        # E montar output_folder como /datasets/project
        images_dest = output_folder / "images"
        images_dest.mkdir(parents=True, exist_ok=True)

        # Copia imagens para a pasta de saída (se ainda não estiverem lá)
        self._copy_images_if_needed(image_folder, images_dest)

        cmd = [
            "docker", "run", "--rm",
            "-v", f"{output_folder}:/datasets/project",
            DockerChecker.ODM_IMAGE,
            "--project-path", "/datasets",
            "project",
            f"--orthophoto-resolution={options.orthophoto_resolution}",
            f"--feature-quality={options.feature_quality}",
            f"--min-num-features={options.min_num_features}",
            f"--matcher-neighbors={options.matcher_neighbors}",
            f"--mesh-octree-depth={options.mesh_octree_depth}",
        ]

        if options.dsm:
            cmd.append("--dsm")

        if options.fast_orthophoto:
            cmd.append("--fast-orthophoto")

        return cmd

    def _copy_images_if_needed(self, src_folder: Path, dest_folder: Path) -> None:
        """Copia imagens da pasta de origem para a pasta de destino se necessário."""
        # Extensões suportadas
        extensions = [".jpg", ".JPG", ".jpeg", ".JPEG", ".tif", ".TIF", ".tiff", ".TIFF", ".png", ".PNG"]

        # Lista imagens de origem (busca recursiva para encontrar em subpastas)
        src_images = []
        for ext in extensions:
            src_images.extend(src_folder.rglob(f"*{ext}"))

        if not src_images:
            return

        # Verifica se já existem imagens no destino
        dest_images = []
        for ext in extensions:
            dest_images.extend(dest_folder.glob(f"*{ext}"))

        # Se já tem imagens e são da mesma pasta, não copia novamente
        if dest_images and len(dest_images) == len(src_images):
            logger.info(f"Imagens já presentes em {dest_folder}")
            return

        # Copia imagens
        logger.info(f"Copiando {len(src_images)} imagens para {dest_folder}")
        for img in src_images:
            dest_path = dest_folder / img.name
            if not dest_path.exists():
                shutil.copy2(img, dest_path)

    def _find_output_file(
        self, output_folder: Path, subdir: str, filename: str
    ) -> Optional[Path]:
        """Localiza um arquivo de saida."""
        # Tenta caminho direto
        direct_path = output_folder / subdir / filename
        if direct_path.exists():
            return direct_path

        # Tenta dentro de project
        project_path = output_folder / "project" / subdir / filename
        if project_path.exists():
            return project_path

        # Busca recursiva
        for path in output_folder.rglob(filename):
            return path

        return None

    def _parse_progress(self, log_line: str, current_progress: int) -> int:
        """Tenta extrair progresso de uma linha de log."""
        # Padroes comuns de progresso no log ODM
        line_lower = log_line.lower()

        if "running opensfm" in line_lower:
            return max(current_progress, 20)
        elif "running mvs" in line_lower or "running openmvs" in line_lower:
            return max(current_progress, 40)
        elif "running odm_meshing" in line_lower:
            return max(current_progress, 60)
        elif "running odm_texturing" in line_lower:
            return max(current_progress, 70)
        elif "running odm_dem" in line_lower:
            return max(current_progress, 80)
        elif "running odm_orthophoto" in line_lower:
            return max(current_progress, 90)
        elif "finished" in line_lower or "completed" in line_lower:
            return 95

        return current_progress

    def cancel(self) -> None:
        """Cancela o processamento atual."""
        self._cancelled = True
        if self._current_task:
            try:
                if hasattr(self._current_task, "terminate"):
                    self._current_task.terminate()
                elif hasattr(self._current_task, "cancel"):
                    self._current_task.cancel()
            except Exception as e:
                logger.warning(f"Erro ao cancelar task: {e}")
