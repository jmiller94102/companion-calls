#!/usr/bin/env bash
# One column lost from the schema file.
perl -ni -e 'print unless /^\s*mood\s+smallint/' db/schema.sql
