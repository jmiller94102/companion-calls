"""B2 against the real local model (make verify-live): the same tests and assertions as
test_b2_extractor.py. RECORD_REPLIES=1 also rewrites the replies make verify replays."""
import pytest

from tests.sim import replay
from tests.scoring.test_b2_extractor import *  # noqa: F403

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def model_mode():
    return replay.LIVE
