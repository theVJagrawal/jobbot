from jobbot.sources.base import Source
from jobbot.sources.linkedin import LinkedInSource

# config.yaml `sources:` key  ->  class. Add new sites here.
SOURCES: dict[str, type[Source]] = {
    "linkedin": LinkedInSource,
}

__all__ = ["SOURCES", "Source"]
