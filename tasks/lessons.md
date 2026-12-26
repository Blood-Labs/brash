# Lessons

## 2026-12-26: fish probes must be bounded

The `parser` worker ran `fish --no-config -c 'while true; ...'` while probing
syntax and hung until the harness killed it. Fish snippets run by a card must
either use `--no-execute` (accept/reject only) or be wrapped as
`timeout 5 fish --no-config -c '<snippet>'`.
