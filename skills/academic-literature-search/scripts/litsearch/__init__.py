"""litsearch — multi-source academic search, ranking & Obsidian knowledge base."""
from .models import Paper, Author
from .config import Config, load_config

__version__ = "0.1.0"
__all__ = ["Paper", "Author", "Config", "load_config", "__version__"]
