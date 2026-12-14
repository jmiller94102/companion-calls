# Promise-audit tooling (run from the companion folder)

Breaks one promise at a time in a clone of HEAD, against a throwaway Postgres on port 5499.

    BIN=/Applications/Postgres.app/Contents/Versions/latest/bin; D=$(mktemp -d)/pg
    $BIN/initdb -D $D -A trust -U $USER -E UTF8 --locale=en_US.UTF-8
    $BIN/pg_ctl -D $D -o "-p 5499 -c listen_addresses=127.0.0.1 -c unix_socket_directories=''" -w start
    .venv/bin/python docs/promises/audit/audit.py docs/promises/audit/cases12.py docs/promises/audit/out12.json
    $BIN/pg_ctl -D $D stop

The runner creates the databases itself before each case. It tests committed files only, so
commit new checks first. "red" = guarded; "green" = missing check; "broken-before" or
"not-applied" = the case is wrong, not proof of anything. Never break a promise in the real folder.
