# A3 mutant: a 2 s sleep before the companion's first audio.
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/pipeline.py")
text = path.read_text()
assert "async def respond(" in text, "the mutant no longer matches the code"
path.write_text(text + '''

_respond_in_time = respond


async def respond(microphone, speaker):
    import asyncio
    last = [None]

    async def late(pcm, sample_rate):
        now = asyncio.get_running_loop().time
        if last[0] is None or now() - last[0] > 0.5:
            await asyncio.sleep(2)
        await speaker(pcm, sample_rate)
        last[0] = now()

    return await _respond_in_time(microphone, late)
''')
PY
