Complete one card of the Brash fish-parity plan: {{CARD_ID}}

Read first
1. /home/kevin/coding/blood/brash/plans/fish-parity.md: the sections "Scope", "Design", "How parity is judged", "Run it" (for Shared wiring), and card {{CARD_ID}} only.
2. The files your card names, and the contract files they import.
3. For Blood syntax: ~/.blood/toolchains/v0.0.22/share/skill/SKILL.md. For exact signatures, search std.sig and pkg.sig in that directory. Do not guess an API.

Setup
export PATH="$HOME/.blood/bin:$PATH" BLOOD_TOOLCHAIN=0.0.22

Work
1. Run the card's done-check. Confirm it fails because the feature is missing. Save the output.
2. Write the card's unit tests, then the smallest code that passes them.
3. When unsure how fish behaves, run it: fish --no-config -c '<snippet>'. Its output is the specification.
4. Run blood check, the done-check, then blood test.
5. Commit only your card's files, using the card's commit subject. Do not push.

Limits
- Edit only the files your card lists, plus the "Shared wiring" files in the plan's "Run it" section to connect your feature. If you need another file, stop and report which one and why.
- Do not edit fixtures unless your card lists them. Never weaken a test. If a fixture looks wrong, report the fish output that shows it.
- Do not open anything under /usr/share/fish or any fish source code. It is GPL.
- Do not write to ~/.config/fish or ~/.local/share/fish. Do not print or commit their contents.
- An unsupported fish feature prints "brash: <feature> is not supported" to stderr and returns 2. Never ignore it silently.
- After three failed attempts at one step, stop and report.

Report, in this order
Status: done, blocked or failed
Files: path and lines changed
RED: command, exit code, the line that shows the missing feature
GREEN: each command and its exit code
Differences from fish that remain
Risks
