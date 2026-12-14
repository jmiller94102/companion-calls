"""split_speakers.py reaches Deepgram and hears the recording; the key sentinel runs this file.

The script reads DEEPGRAM_API_KEY itself."""
import pytest

from scripts import split_speakers
from tests.contract.docspec import ROOT

pytestmark = pytest.mark.live


def test_the_split_script_reaches_deepgram():
    answer = split_speakers.transcribe(ROOT / "fixtures/infra/hello.wav")
    said = answer["results"]["channels"][0]["alternatives"][0]["transcript"]
    assert "hello" in said.lower()
