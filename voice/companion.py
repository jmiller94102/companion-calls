"""The companion config: the one place the prompt, voice and tone live (voice/companion.yaml).

docs/architecture-future.md F2: the prompt and voice are a config file, not code, so a later
archetype can be another file without a rewrite. There is one file and no catalogue, and it is
not a character."""
import pathlib

import yaml

CONFIG_PATH = pathlib.Path(__file__).resolve().with_name("companion.yaml")
FIELDS = ("version", "voice", "speaking_rate", "tone", "prompt")


def load(path=None) -> dict:
    """The companion config as a dict with exactly the five F2 fields, in that order."""
    data = yaml.safe_load(pathlib.Path(path or CONFIG_PATH).read_text())
    if not isinstance(data, dict):
        raise ValueError("companion config must be a mapping")
    missing = [field for field in FIELDS if field not in data]
    if missing:
        raise ValueError(f"companion config is missing {missing}")
    extra = sorted(set(data) - set(FIELDS))
    if extra:
        raise ValueError(f"companion config has unknown keys {extra}")
    return {field: data[field] for field in FIELDS}
