"""Model registry: import every feature's ORM models here so Alembic autogenerate
and Base.metadata see them. Feature slices append their imports below.
"""

from src.domain.clinic import models as _clinic  # noqa: F401
from src.domain.patient import models as _patient  # noqa: F401
from src.domain.scribe import models as _scribe  # noqa: F401
from src.domain.knowledge_base import models as _kb  # noqa: F401
from src.domain.report import models as _report  # noqa: F401
# Report slice → from src.domain.report import models as _report  # noqa: F401
# KB slice → from src.domain.knowledge_base import models as _kb  # noqa: F401

__all__: list[str] = []
