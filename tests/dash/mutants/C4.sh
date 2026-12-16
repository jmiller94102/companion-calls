#!/usr/bin/env bash
# The preview shows the email while the resident is on hold.
cat >> dashboard/family.py <<'PY'


_as_decided = preview


def preview(mode, *args):
    shown = _as_decided(UpdateMode.NORMAL if mode == UpdateMode.HOLD else mode, *args)
    return dict(shown, mode=mode)
PY
