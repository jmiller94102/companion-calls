#!/usr/bin/env bash
# The board loses its Reviewing column.
perl -pi -e 's/"reviewing", // if /^const COLUMNS/' board/index.html
