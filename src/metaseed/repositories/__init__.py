"""Repository module for entity and dataset storage.

This module provides abstract interfaces and implementations for
entity and dataset persistence, following the same DI pattern as SpecPersistence.
"""

from metaseed.repositories.base import EntityData, EntityRepository
from metaseed.repositories.dataset_repository import (
    AsyncDatasetRepository,
    DatasetData,
    DatasetInfo,
    DatasetRepository,
    validate_dataset_name,
)
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.repositories.helpers import (
    derive_label,
    get_identifier,
    update_parent_reference,
)
from metaseed.repositories.memory import MemoryEntityRepository

__all__ = [
    "AsyncDatasetRepository",
    "DatasetData",
    "DatasetInfo",
    "DatasetRepository",
    "EntityData",
    "EntityRepository",
    "FilesystemDatasetRepository",
    "MemoryEntityRepository",
    "derive_label",
    "get_identifier",
    "update_parent_reference",
    "validate_dataset_name",
]
