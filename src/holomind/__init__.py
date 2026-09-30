"""HoloMind — the knowledge and meaning engine of the HoloVision ecosystem.

The package is organised by the layers of the canonical architecture: ``domain`` (the storage-independent model),
``persistence``, ``provenance``, ``corpus``, ``distiller``, ``retrieval``, ``mathesis``, ``epistemic``, ``projection``,
``spec``, ``internal`` and ``api``. Each subpackage documents its own boundary; none of them imports a database driver at import
time, so the model can be reasoned about without any running service.
"""

__version__ = "0.1.0"

SUBPACKAGES = (
    "domain",
    "persistence",
    "provenance",
    "corpus",
    "distiller",
    "retrieval",
    "mathesis",
    "epistemic",
    "projection",
    "spec",
    "internal",
    "api",
)
