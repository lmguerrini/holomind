"""The two registered lens implementations: pure ``project`` functions the runtime dispatches to.

Each module here declares exactly one function, ``project``, carrying the call shape
``holomind.mathesis.lens_runtime.LensFunction``. Neither module imports the other, and neither imports a
runtime or storage module: a lens reads the admitted assertions and the mathesis registries it is handed
and returns a ``LensProjection``, nothing else.
"""

from __future__ import annotations
