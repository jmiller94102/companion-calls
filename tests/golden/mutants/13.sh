#!/usr/bin/env bash
# The two roles swapped: the resident's words would count as the companion's.
perl -pi -e 's/resident/TMP/g; s/companion/resident/g; s/TMP/companion/g' fixtures/golden/speaker_roles.json
