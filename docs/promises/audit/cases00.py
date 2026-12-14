import pathlib
S = str(pathlib.Path("docs/promises/audit").resolve())
D = f"tests/infra/test_00_deps.py -p fakes -k "
C = f"tests/infra/test_00_connections.py -p fakes -k "
AUDIT = "!python3 scripts/integrity.py audit"
T = "tests/infra/test_00_connections.py"
def br(key, promise, tests, what):
    return (key, promise, tests, f"echo {what} > .fake_break")
CASES = [
 br("py311", "Python is 3.11", D + "python_is", "python"),
 ("pin_eq", "Every package is pinned with ==", D + "pinned_and_hashed", "perl -0pi -e 's/==/>=/' requirements.lock"),
 ("pin_hash", "Every package has a sha256 hash", D + "pinned_and_hashed", "perl -pi -e 's/--hash=sha256:[0-9a-f]{64}//' requirements.lock"),
 ("in_in_lock", "Every package in requirements.in is in the lock", D + "pinned_and_hashed", "echo 'not-locked-package' >> requirements.in"),
 br("pip_check", "pip check is clean", D + "pip_check", "pip_conflict"),
 ("lock_equal", "Installed versions equal the lock", D + "installed_versions", "perl -0pi -e 's/^(annotated-types|anyio|certifi)==[0-9.]+/$1==0.0.1/m' requirements.lock"),
 br("pg17", "Postgres server is major 17", D + "postgres_major", "pg_major"),
 br("vector", "The vector extension is available", D + "postgres_major", "no_vector"),
 br("m_llama", "Ollama has llama3.1:8b", D + "ollama_has", "no_model_llama"),
 br("m_nomic", "Ollama has nomic-embed-text", D + "ollama_has", "no_model_nomic"),
 br("chromium", "Playwright's Chromium opens a page", D + "chromium", "no_chromium"),
 br("kokoro", "Kokoro turns text into audio", D + "kokoro", "no_kokoro"),
 br("pg_dbs", "Postgres opens companion and companion_fake_0", C + "postgres_opens", "no_fake_db"),
 br("dg_status", "Deepgram accepts the TEST key", C + "deepgram", "deepgram_status"),
 br("dg_words", "Deepgram hears 'hello' in the recording", C + "deepgram", "deepgram_words"),
 br("groq", "The Groq brain model replies", C + "groq_replies", "groq_reply"),
 br("judge", "The judge model replies", C + "judge_model", "judge_reply"),
 br("embed", "Ollama returns a 768-number embedding", C + "embeds", "embed_size"),
 br("ollama_reply", "Ollama replies", C + "ollama_replies", "ollama_reply"),
 ("family", "The judge is a different model family", C + "judge_model", [(T, 'JUDGE_MODEL = "groq/qwen/qwen3.8-27b"', 'JUDGE_MODEL = "groq/openai/gpt-oss-120b"')]),
 ("temp0", "Model calls run at temperature 0", AUDIT, [(T, "temperature=0, ", "")]),
 ("timeout", "Every call has a 30 s timeout", AUDIT, [(T, "TIMEOUT = 30", "TIMEOUT = 600")]),
 ("models_fixed", ".env cannot swap the models being proved", AUDIT, [(T, 'BRAIN_MODEL = "groq/openai/gpt-oss-20b"', 'BRAIN_MODEL = os.environ.get("BRAIN_MODEL", "groq/openai/gpt-oss-20b")')]),
 ("groq_address", "The Groq key goes only to Groq", AUDIT, [(T, "api_base=GROQ, ", "")]),
 ("no_key_printed", "No key is ever printed", "tests/infra/test_secrets_sentinel.py", [(T, "scrubbed(e)", "str(e)")]),
 ("mutant", "The 00 mutant turns the check red", AUDIT, [("tests/infra/mutants/00.sh", "requirements.lock", "no-such-file")]),
]
