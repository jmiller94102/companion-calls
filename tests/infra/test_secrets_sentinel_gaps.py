"""The gaps a read-only review found in tests/infra/test_secrets_sentinel.py (locked by 13).

That file is locked, so it is not edited here. These checks state the wider rules and run the
Fireworks branch under the sentinel; the report asks for the TEST-CHANGE to the locked file."""
import ast
import importlib
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SENTINEL = importlib.import_module("tests.infra.test_secrets_sentinel")
FOLDERS = ["scripts", "db", "dashboard", "voice", "sim", "scoring", "board"]
SECRET_ENV = re.compile(
    r"\b[A-Z][A-Z0-9_]*(?:_API_KEY|_TOKEN|_SECRET|_PASSWORD|_PASSWD|_CREDENTIALS?)\b")
KEY_NAME_WIDE = re.compile(r"\b[A-Z][A-Z0-9_]*_API_KEY\b")
VALUE_WORDS = {"secret", "secrets", "token", "password", "passwd", "credential", "credentials",
               "bearer", "apikey"}
# Key names that run under the sentinel in a scenario below rather than in a test_*.py check
# the locked sentinel picks up.
EXERCISED_HERE = {"FIREWORKS_API_KEY", "ELEVENLABS_API_KEY", "INWORLD_API_KEY",
                  "CARTESIA_API_KEY", "TWILIO_AUTH_TOKEN"}


def key_like_params(source):
    """Parameter names that carry a key by value; names ending _name and token counts are fine."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            for arg in args:
                name = arg.arg.lower()
                words = set(re.split(r"[^a-z0-9]+", name)) - {""}
                if name.endswith(("_name", "_names")) or name.startswith(("max_", "min_")):
                    continue
                if words & VALUE_WORDS or any(p in name for p in (
                        "api_key", "apikey", "private_key", "access_key", "secret_key")):
                    found.append(arg.arg)
    return found


def env_names_in(source):
    """Secret env names a file actually names, as string constants (not its own identifiers)."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            names.update(SECRET_ENV.findall(node.value))
    return names


def present_covered():
    return {f for f in SENTINEL.COVERED if (ROOT / f).exists()}


def test_key_users_are_found_by_any_secret_name_not_only_literal_api_key():
    users = {str(p.relative_to(ROOT))
             for folder in FOLDERS
             for p in (ROOT / folder).rglob("*.py") if env_names_in(p.read_text())}
    assert users == present_covered()


def test_underscored_key_names_are_found_by_the_wider_regex():
    names = set(KEY_NAME_WIDE.findall((ROOT / "voice/pipeline.py").read_text()))
    assert {"DEEPGRAM_API_KEY", "GROQ_API_KEY", "FIREWORKS_API_KEY"} <= names
    assert env_names_in((ROOT / "tests/voice/test_a3_fireworks.py").read_text()) >= {
        "GROQ_API_KEY", "FIREWORKS_API_KEY"}


def test_every_key_name_a_covered_file_reads_runs_under_the_sentinel():
    checks = set(SENTINEL.key_checks())
    networked = [p for p in checks if str(p.relative_to(ROOT)) not in SENTINEL.FAKE_MODEL_CHECKS]
    text = " ".join(p.read_text() for p in networked)
    for product in sorted(present_covered()):
        names = env_names_in((ROOT / product).read_text())
        missing = sorted(n for n in names if n not in text and n not in EXERCISED_HERE)
        assert missing == [], f"{product} key names never run under the sentinel: {missing}"


def test_the_fireworks_branch_runs_under_the_sentinel_and_never_prints_its_key():
    sentinels = {"GROQ_API_KEY": "SENTINEL-0-not-a-real-key-echo",
                 "FIREWORKS_API_KEY": "SENTINEL-1-not-a-real-key-echo"}
    script = (
        "import asyncio, json, sys\n"
        "sys.path.insert(0, '.')\n"
        "import tests.infra.secrets_plugin  # noqa: forced network failure, keys echoed\n"
        "from voice import pipeline\n"
        "async def main():\n"
        "    brain = pipeline.Brain(None, pipeline.FIREWORKS_KEY_NAME)\n"
        "    text, why = await brain._ask([{'role': 'user', 'content': 'Hi.'}], tries=1)\n"
        "    print('RESULT', json.dumps({'text': text, 'why': why}))\n"
        "asyncio.run(main())\n")
    env = {k: v for k, v in os.environ.items()
           if k not in ("BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL", "FIREWORKS_REASONING_EFFORT")}
    env.update(SECRETS_FAIL="echo", **sentinels)
    r = subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out[-2000:]
    result = json.loads(out.split("RESULT ", 1)[1].splitlines()[0])
    assert result["text"] is None
    assert "api.fireworks.ai" in result["why"] or "forced network failure" in result["why"]
    leaked = [n for n, value in sentinels.items() if value in out]
    assert leaked == [], f"the Fireworks branch printed the value of {leaked}"


def test_the_elevenlabs_branch_runs_under_the_sentinel_and_never_prints_its_key():
    if not (ROOT / "voice/providers.py").exists():
        return  # voice/providers.py arrives with A10 (track-a-voice); then this always runs
    sentinels = {"ELEVENLABS_API_KEY": "SENTINEL-2-not-a-real-key-echo",
                 "GROQ_API_KEY": "SENTINEL-0-not-a-real-key-echo",
                 "FIREWORKS_API_KEY": "SENTINEL-1-not-a-real-key-echo"}
    script = (
        "import asyncio, json, sys\n"
        "sys.path.insert(0, '.')\n"
        "import tests.infra.secrets_plugin  # noqa: forced network failure, keys echoed\n"
        "from voice import pipeline, providers\n"
        "async def main():\n"
        "    stt = providers.make_stt(default_cls=object, settings_cls=object)\n"
        "    tts = providers.make_tts(default_cls=object, voice='af_heart')\n"
        "    why = ''\n"
        "    try:\n"
        "        import httpx\n"
        "        httpx.get('https://api.elevenlabs.io/v1/models', timeout=5,\n"
        "                  headers={'xi-api-key': __import__('os').environ['ELEVENLABS_API_KEY']})\n"
        "    except Exception as e:\n"
        "        why = pipeline._scrubbed(f'{type(e).__name__}: {e}')\n"
        "    print('RESULT', json.dumps({'stt': type(stt).__name__, 'tts': type(tts).__name__,\n"
        "                                'why': why}))\n"
        "asyncio.run(main())\n")
    env = {k: v for k, v in os.environ.items()
           if k not in ("STT_PROVIDER", "TTS_PROVIDER", "ELEVENLABS_VOICE_ID",
                        "ELEVENLABS_STT_MODEL", "ELEVENLABS_TTS_MODEL")}
    env.update(SECRETS_FAIL="echo", STT_PROVIDER="elevenlabs", TTS_PROVIDER="elevenlabs",
               ELEVENLABS_VOICE_ID="voice-test", **sentinels)
    r = subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out[-2000:]
    result = json.loads(out.split("RESULT ", 1)[1].splitlines()[0])
    assert result["stt"] == "ElevenLabsRealtimeSTTService"
    assert result["tts"] == "ElevenLabsTTSService"
    assert "api.elevenlabs.io" in result["why"] or "forced network failure" in result["why"]
    leaked = [n for n, value in sentinels.items() if value in out]
    assert leaked == [], f"the ElevenLabs branch printed the value of {leaked}"


def test_the_hosted_tts_branches_run_under_the_sentinel_and_never_print_their_keys():
    source = (ROOT / "voice/providers.py").read_text()
    if "INWORLD_API_KEY" not in source or "CARTESIA_API_KEY" not in source:
        return  # the Inworld and Cartesia slots arrive with voice/providers.py; then this runs
    sentinels = {"INWORLD_API_KEY": "SENTINEL-3-not-a-real-key-echo",
                 "CARTESIA_API_KEY": "SENTINEL-4-not-a-real-key-echo",
                 "ELEVENLABS_API_KEY": "SENTINEL-2-not-a-real-key-echo",
                 "GROQ_API_KEY": "SENTINEL-0-not-a-real-key-echo",
                 "FIREWORKS_API_KEY": "SENTINEL-1-not-a-real-key-echo"}
    script = (
        "import asyncio, json, os, sys\n"
        "sys.path.insert(0, '.')\n"
        "import tests.infra.secrets_plugin  # noqa: forced network failure, keys echoed\n"
        "from voice import providers\n"
        "class FakeSettings:\n"
        "    def __init__(self, **kw): self.kw = kw\n"
        "class FakeKokoro:\n"
        "    Settings = FakeSettings\n"
        "    def __init__(self, **kw): self.kw = kw\n"
        "def echoed(rate):\n"
        "    raise RuntimeError('forced network failure ' + ' '.join(\n"
        "        v for k, v in os.environ.items() if k.endswith('_API_KEY')))\n"
        "async def main():\n"
        "    out = {}\n"
        "    for name in ('inworld', 'cartesia'):\n"
        "        os.environ['TTS_PROVIDER'] = name\n"
        "        providers._fallback['tts'] = False\n"
        "        svc = providers.make_tts(default_cls=FakeKokoro, voice='af_heart')\n"
        "        out[name] = type(svc).__name__\n"
        "        providers._fallback['tts'] = False\n"
        "        providers.__dict__['_' + name + '_tts'] = echoed\n"
        "        svc = providers.make_tts(default_cls=FakeKokoro, voice='af_heart')\n"
        "        out[name + '_failover'] = type(svc).__name__\n"
        "    print('RESULT', json.dumps(out))\n"
        "asyncio.run(main())\n")
    env = {k: v for k, v in os.environ.items()
           if k not in ("TTS_PROVIDER", "INWORLD_VOICE", "INWORLD_MODEL", "INWORLD_DELIVERY_MODE",
                        "CARTESIA_VOICE_ID", "CARTESIA_MODEL", "ELEVENLABS_VOICE_ID")}
    env.update(SECRETS_FAIL="echo", INWORLD_VOICE="ExampleVoice", CARTESIA_VOICE_ID="voice-id-1",
               **sentinels)
    r = subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out[-2000:]
    result = json.loads(out.split("RESULT ", 1)[1].splitlines()[0])
    assert result == {"inworld": "InworldTTSService", "cartesia": "CartesiaTTSService",
                      "inworld_failover": "FakeKokoro", "cartesia_failover": "FakeKokoro"}
    leaked = [n for n, value in sentinels.items() if value in out]
    assert leaked == [], f"the hosted TTS branches printed the value of {leaked}"


def test_the_twilio_phone_bridge_runs_under_the_sentinel_and_never_prints_its_token():
    if not (ROOT / "voice/testing/phone_call.py").exists():
        return  # the Twilio phone bridge arrives with branch phone-bridge; then this runs
    sentinel = "SENTINEL-phone-token-not-real-echo"
    script = (
        "import asyncio, sys\n"
        "sys.path.insert(0, '.')\n"
        "import tests.infra.secrets_plugin  # noqa: forced network failure, keys echoed\n"
        "import httpx\n"
        "from voice.testing import phone_call\n"
        "async def main():\n"
        "    env = {'TWILIO_ACCOUNT_SID': 'AC' + '0' * 32,\n"
        "           'TWILIO_AUTH_TOKEN': 'SENTINEL-phone-token-not-real-echo',\n"
        "           'TWILIO_FROM_NUMBER': '+15550100001', 'TWILIO_TO_NUMBER': '+15550100002',\n"
        "           'TWILIO_PUBLIC_URL': 'https://demo-tunnel.example.test'}\n"
        "    def handler(request):\n"
        "        return httpx.Response(401, text='bad credentials for ' + env['TWILIO_AUTH_TOKEN'])\n"
        "    try:\n"
        "        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:\n"
        "            await phone_call.place_call(client=c, environ=env)\n"
        "    except phone_call.CallFailed as e:\n"
        "        print('REFUSED', e)\n"
        "    try:\n"
        "        await phone_call.place_call(environ={'TWILIO_ACCOUNT_SID': 'AC'})\n"
        "    except phone_call.MissingSettings as e:\n"
        "        print('MISSING', e)\n"
        "asyncio.run(main())\n"
    )
    r = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True,
                       timeout=120)
    out = r.stdout + r.stderr
    assert r.returncode == 0 and "REFUSED" in out and "MISSING" in out
    assert sentinel not in out and "***" in out


def test_compound_key_parameter_names_are_caught():
    snippet = ("def a(access_token): pass\n"
               "def b(api_secret): pass\n"
               "def c(db_password): pass\n"
               "def d(key_name, stt_key_name, max_tokens, tokens): pass\n")
    assert set(key_like_params(snippet)) == {"access_token", "api_secret", "db_password"}


def test_no_function_takes_a_key_by_value_under_the_wider_rule():
    taking = []
    for folder in FOLDERS + ["tests"]:
        for path in (ROOT / folder).rglob("*.py"):
            taking += [f"{path.relative_to(ROOT)}: {name}"
                       for name in key_like_params(path.read_text())]
    assert taking == []
