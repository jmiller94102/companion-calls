"""The bench line recorder's --out-dir and Cartesia speed payload, all offline.

bench/record_lines.py records the 14 test lines on Inworld and Cartesia. A re-record at a new
speed must land in its own folder (audio/ + timings.json) so the earlier clips and their
timings.json are never touched. These checks pin:
  - resolve_out_dir keeps bench/<provider>/ by default, and puts --out-dir under the checkout
    root (relative) or takes it as given (absolute), for both providers;
  - the Cartesia request payload carries generation_config.speed only when a speed is given,
    and takes the voice and model from the environment (made-up values here, no key used);
  - the plan is 14 plain lines plus tagged lines only for the lines that carry a tag
    (3, 5, 13, 14), with Cartesia's inline markup.
"""
import pathlib

import pytest

from tests.voice import record_lines as rl

ROOT = pathlib.Path(__file__).resolve().parents[2]

SAMPLE = [
    "Good morning, Margaret. It’s so nice to hear your voice today.",
    "How did you sleep last night?",
    "Oh, <sigh> I’m so sorry. Losing Harold must still feel very fresh.",
    "That’s wonderful news about your granddaughter’s wedding!",
    "<chuckle> Your cat stole the whole sandwich? That’s quite a cat.",
    "Take your time. I’m right here, and there’s no rush at all.",
    "Did you get a chance to take your afternoon pills at two o’clock?",
    "Your daughter Linda said she’ll call you on Sunday around 4 PM.",
    "Something lovely happened this morning.",
    "Hmm, I’m not sure I followed. Could you tell me that part again?",
    "It sounds like today has been a lonely one. Would you like to talk about it?",
    "It was lovely talking with you. I’ll call again tomorrow morning.",
    "<breathe> Let’s take a slow breath together before we start.",
    "You did so well today. <breathe> I’m really proud of you.",
]


def test_default_out_dir_is_the_provider_folder():
    assert rl.resolve_out_dir("cartesia") == ROOT / "bench/cartesia"
    assert rl.resolve_out_dir("inworld") == ROOT / "bench/inworld"


def test_out_dir_relative_is_under_the_checkout_root():
    got = rl.resolve_out_dir("cartesia", "bench/cartesia-085")
    assert got == ROOT / "bench/cartesia-085"
    assert got != rl.resolve_out_dir("cartesia")


def test_out_dir_absolute_is_taken_as_given():
    got = rl.resolve_out_dir("cartesia", "/tmp/somewhere/else")
    assert got == pathlib.Path("/tmp/somewhere/else")


@pytest.mark.parametrize("provider", ["cartesia", "inworld"])
def test_out_dir_applies_to_both_providers(provider):
    assert rl.resolve_out_dir(provider, "bench/new") == ROOT / "bench/new"


def test_cartesia_payload_sends_speed_only_when_given():
    env = {"CARTESIA_VOICE_ID": "voice-id-1", "CARTESIA_MODEL": "sonic-3.6"}
    plain = rl.cartesia_payload("Hello.", env=env)
    assert "generation_config" not in plain
    assert plain["voice"] == {"mode": "id", "id": "voice-id-1"}
    assert plain["model_id"] == "sonic-3.6"
    assert plain["output_format"] == {"container": "wav", "encoding": "pcm_s16le",
                                      "sample_rate": 24000}

    fast = rl.cartesia_payload("Hello.", speed=0.85, env=env)
    assert fast["generation_config"] == {"speed": 0.85}
    assert fast["transcript"] == "Hello."


def test_cartesia_payload_defaults_model_to_sonic_3_6():
    payload = rl.cartesia_payload("Hello.", speed=0.7, env={"CARTESIA_VOICE_ID": "v"})
    assert payload["model_id"] == "sonic-3.6"
    assert payload["generation_config"] == {"speed": 0.7}


def test_plan_is_14_plain_plus_tagged_lines_3_5_13_14():
    entries = list(rl.plan("cartesia", SAMPLE))
    plain = [n for v, n, _ in entries if v == "plain"]
    tagged = [(n, t) for v, n, t in entries if v == "tagged"]
    assert plain == list(range(1, 15))
    assert [n for n, _ in tagged] == [3, 5, 13, 14]
    by_line = dict(tagged)
    assert by_line[3] == 'Oh, <break time="600ms"/> I’m so sorry. Losing Harold must still feel very fresh.'
    assert by_line[5] == "[laughter] Your cat stole the whole sandwich? That’s quite a cat."
    assert by_line[13] == '<break time="600ms"/> Let’s take a slow breath together before we start.'
    assert by_line[14] == 'You did so well today. <break time="600ms"/> I’m really proud of you.'
    assert "<" not in "".join(t for v, _, t in entries if v == "plain")
