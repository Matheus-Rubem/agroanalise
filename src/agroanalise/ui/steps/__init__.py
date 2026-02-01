"""
Widgets das etapas do wizard do AgroAnalise.
"""

from agroanalise.ui.steps.step_import import ImportStep
from agroanalise.ui.steps.step_configure import ConfigureStep
from agroanalise.ui.steps.step_process import ProcessStep
from agroanalise.ui.steps.step_analyze import AnalyzeStep
from agroanalise.ui.steps.step_export import ExportStep

__all__ = [
    "ImportStep",
    "ConfigureStep",
    "ProcessStep",
    "AnalyzeStep",
    "ExportStep",
]
