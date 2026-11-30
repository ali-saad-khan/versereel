"""versereel: calm text-only poem and quote videos with original ambient music."""
from .bed import make_bed, write_bed
from .render import Poem, render

__version__ = "0.1.1"
__all__ = ["Poem", "render", "make_bed", "write_bed", "__version__"]
