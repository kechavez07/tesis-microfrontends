"""Read Compose files in tests: PyYAML does not know the Compose merge tags."""
import yaml


class _Loader(yaml.SafeLoader):
    pass


# `!override` replaces the inherited value instead of merging it. Tests read one file, so keep the value.
_Loader.add_constructor("!override", lambda loader, node: loader.construct_sequence(node, deep=True))


def cargar(ruta):
    return yaml.load(ruta.read_text(encoding="utf-8"), Loader=_Loader)
