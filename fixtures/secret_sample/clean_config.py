"""Secret-collector SILENT-polarity fixture (Doc 10 breadth, CLAUDE.md §1.4).

The true-negative twin of config_with_secret.py: a realistic, credential-ADJACENT
config that contains NO real secret. The collector must stay SILENT here — and for
the RIGHT reason. This file deliberately carries near-misses a sloppy detector would
false-positive on:
  * a human placeholder operators fill in at deploy time,
  * an 'AKIA'-prefixed string of the WRONG length (a real key id is AKIA + 16 chars),
  * a lowercased lookalike (the pattern is anchored to uppercase base32).
None matches the AWS access-key-id pattern (\\bAKIA[0-9A-Z]{16}\\b), so a correct
detector emits zero Secret nodes. A silence from an EMPTY file would be a false
negative dressed as a true negative; this fixture is non-trivial on purpose so the
silence proves the detector DISCRIMINATES.
"""

REGION = "us-east-1"
ENDPOINT = "https://s3.us-east-1.amazonaws.com"

# Placeholder, not a credential — operators inject the real value at deploy time.
AWS_ACCESS_KEY_ID = "YOUR_AWS_ACCESS_KEY_ID_HERE"

# Near-miss: 'AKIA' prefix but the wrong length (a real key id is AKIA + 16 chars).
EXAMPLE_KEY_TOO_SHORT = "AKIASHORT"

# Near-miss: lowercase — the detector pattern is anchored to uppercase base32.
LOOKALIKE_LOWERCASE = "akiaiosfodnn7example"

# A non-secret config flag (the kind the ConfigCollector handles, not this one).
DEBUG = False
