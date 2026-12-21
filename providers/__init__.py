from providers.base import Provider, ProviderError, ProviderResult
from providers.gbif import GBIFProvider
from providers.wikipedia import WikipediaProvider
from providers.commons import CommonsProvider


def default_providers():
    return [GBIFProvider(), WikipediaProvider(), CommonsProvider()]
