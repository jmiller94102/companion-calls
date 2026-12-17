"""The one live run for A4. Run once: .venv/bin/python -m tests.voice.record_a4

Plays the 4 resident clips through the real pipeline (Deepgram streaming, Groq gpt-oss-20b, at
most RECORD_LIMIT brain requests, no fallback model) and writes tests/voice/recorded/a4_run.json.
The calls it saves stay in this session's fake database."""
from voice.testing import file_caller


def main():
    file_caller.main(["--record"])


if __name__ == "__main__":
    main()
