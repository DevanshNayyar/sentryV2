"""Secret-collector breadth SILENT fixture (Doc 10): NO GitHub token. The true-negative
twin of github_token.py, carrying near-misses a sloppy detector would false-positive on:
  * a human placeholder (underscores, too short),
  * a 'ghp_' prefix of the wrong length,
  * a different-prefix OAuth token ('gho_', not 'ghp_').
None matches the GitHub PAT pattern (\\bghp_[0-9A-Za-z]{36}\\b), so a correct detector
emits zero Secret nodes — silent because it DISCRIMINATES, not because the file is empty.
"""

GITHUB_TOKEN = "ghp_REPLACE_WITH_REAL_TOKEN"     # placeholder: underscores + too short
SHORT_LOOKALIKE = "ghp_abc123"                    # near-miss: ghp_ prefix, wrong length
OAUTH_TOKEN = "gho_0123456789abcdefghijklmnopqrstuvwxyz"  # different prefix (gho_, not ghp_)
