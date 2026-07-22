"""Secret-collector fixture (Doc 10 breadth). Contains a single planted, well-known
AWS example access key id. The collector must DETECT it but must NEVER store the raw
value — only a non-reversible fingerprint (Doc 1 Secret, Doc 10 'value never stored').

The value below is the canonical AWS documentation example key, not a live credential.
"""

AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7EXAMPLE"
REGION = "us-east-1"
