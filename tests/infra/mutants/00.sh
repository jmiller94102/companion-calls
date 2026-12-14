#!/usr/bin/env bash
# A loosened pin: the first == in the lock becomes >=.
perl -0pi -e 's/==/>=/' requirements.lock
