# Putting the companion's voice on a phone call (Twilio bridge)

`voice/testing/phone_call.py` is a small bridge that lets someone hear the companion on a real
phone call. It has been built and tested **offline only**: with fake phone audio, a fake HTTP
layer and made-up settings. No Twilio account exists yet, no call has been placed and no money
has been spent.

## What it does

1. **Places one call** (only when asked): tells Twilio's REST API to call `TWILIO_TO_NUMBER`
   from `TWILIO_FROM_NUMBER`, with its webhook at `{TWILIO_PUBLIC_URL}/twiml`.
2. **Serves TwiML** at `/twiml`: tells Twilio to stream the call's sound to
   `{wss://TWILIO_PUBLIC_URL}/ws`.
3. **Answers Twilio's media stream** at `/ws`: converts the phone's 8 kHz mu-law audio into
   what the companion's voice loop expects (16 kHz PCM) and her voice back into mu-law for
   the phone, using Pipecat's own `TwilioFrameSerializer` (already installed — no new package).
4. **Speaks first**: the same approved opening line as the browser call page
   ("Hi, this is Elise, your AI companion. Is this still a good time for a short chat?").
5. **Stops cleanly when the caller hangs up** (Twilio's `stop` event or a closed socket).
6. **Records nothing**: no audio files, no transcript, no database rows, no voice-consistency
   tap. Deepgram and the voice provider still hear the audio in the moment, as on the browser
   call page. The bridge never accepts a setting that would turn saving on.

The local server listens on `127.0.0.1` only. `/call` refuses any request that came through the
public tunnel (it carries a forwarding header), so a stranger who finds the tunnel address can
reach the Twilio webhook but cannot make this Mac ring a phone.

## Running it (after the setup below)

```bash
# 1. In one terminal: open the temporary public tunnel to the bridge's port (8768)
cloudflared tunnel --url http://127.0.0.1:8768
#    copy the https://....trycloudflare.com address it prints into TWILIO_PUBLIC_URL in .env

# 2. In a second terminal, from the repo folder: start the bridge and place ONE call
python -m voice.testing.phone_call --call
```

Without `--call` the bridge only waits for a call (it prints the address to paste into the
Twilio console if you prefer to place the call there). One run serves one call, then exits.
Stop the tunnel when the call ends.

## Settings (names only; values go in `.env`, never in chat, logs or git)

| Name | What it is |
|---|---|
| `TWILIO_ACCOUNT_SID` | Twilio account id (starts with `AC`) |
| `TWILIO_AUTH_TOKEN` | Twilio auth token |
| `TWILIO_FROM_NUMBER` | the Twilio number you bought (caller ID) |
| `TWILIO_TO_NUMBER` | the phone to call — your own or a friend who agreed |
| `TWILIO_PUBLIC_URL` | the `https://…` address of the temporary tunnel |

A missing or blank name stops the bridge with a message naming the missing settings only;
values are never printed. Existing voice settings (`DEEPGRAM_API_KEY`, the brain and voice
keys, `TTS_PROVIDER`, `DATA_MODE`) are reused unchanged.

## What JM does when he wants a real demo call

1. **Create a Twilio account** and **buy one US local number** (about $1.15/month; a billing
   card is needed). Cancel the number after the demo if you do not need it.
2. **Paste the five names above into `.env`** in the repo folder (values only there).
3. **Approve the temporary tunnel for one evening.** Twilio has to reach this Mac from the
   internet, so `cloudflared` opens a public web address to port 8768. It breaks the
   "127.0.0.1 only" rule for the demo; start it just before the call and stop it right after.
4. **One test call to your own phone** (or a friend who said yes). Listen for the opening
   line, hold a 2–3 turn chat, then hang up: the terminal prints `heard:` / `said:` and the
   first-audio timing line from the pipeline, and the bridge exits on its own.
5. Note: a new Twilio account is a trial account — it can only call verified numbers and
   plays a short trial message first. Turn on `DEEPGRAM_OPT_OUT` / `DEEPGRAM_REDACT_USAGE`
   in `.env` for the demo call if you want the listening provider not to keep the audio.

## Tests (offline, no network, no keys)

```bash
.venv/bin/pytest tests/voice/test_x_phone_call.py -q
```

They cover: mu-law round trip through the serializer (8 kHz ↔ 16 kHz, 20 ms frames, no
clipping); missing settings fail closed without echoing values; call placement against a fake
HTTP layer; `/call`, `/twiml` and one full fake call over `/ws` (opening first, her voice back
as Twilio media messages, barge-in `clear`, clean stop on `stop` and on hang-up, nothing
written). The full-call test uses a stand-in for `pipeline.respond` so no provider is billed;
`pipeline.respond` itself is covered by the existing voice tests and the browser call page.
