# Proposal

## Why

Spec artifact `0.9.0+oscal.1.2.3` added PRS-018. It forbids a binding from applying an email format rule beyond the
schema pattern and the ASCII control-character rule. `OscalEmailAddress` also applies the RFC 5321 `Mailbox` grammar,
as RFC 6531 extends it. It rejects values that the contract permits, such as `Name <a@example.com>` and `a@@b`.
The local spec and tests currently require this extra rule. No corpus case covers these values, so the conformance run
does not show the gap.

## What Changes

1. Change `OscalEmailAddress` so that it applies the two schema patterns and the control-character rule only. It
   rejects a value that holds a character from U+0000 to U+001F or U+007F.
2. **BREAKING**: remove the RFC 5321 `Mailbox` check, including its RFC 6531 extension. A value that matches the schema
   patterns and holds no control character is accepted, even if it is not an RFC 5321 mailbox. This includes a display
   name and two at signs.
3. Remove requirement DTC-008 and its scenarios from the local `datatype-constraints` spec. Keep each requirement that
   PRS-018 does not contradict.
4. Update the datatype tests. Add coverage for the control-character rule, the permitted international address, and the
   values that the `Mailbox` rule rejected. Cite PRS-018.01 to PRS-018.03.
5. Remove the `Mailbox` grammar from the docs and from the text of `_datatypes.py`. Check the generation scripts for the
   same text.
6. Keep the schema pattern literals equal to the output of `scripts/regex_translation.translate`.
7. Confirm that the traceability record marks PRS-018 as `implemented`, and refresh the badge if the checker requires it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `datatype-constraints`: remove DTC-008, which requires the RFC 5321 `Mailbox` grammar with the RFC 6531 extension.
  The other requirements stay unchanged. The contract requirement PRS-018 governs the email format.

## Impact

1. Code: `src/oscal_bindings/v1/_datatypes.py`. The change removes the mailbox patterns and constants and updates the
   module docstring. No public operation or signature changes.
2. Tests: `tests/test_datatypes.py` and `tests/test_datatype_constraints.py`. The existing pattern-drift test continues
   to compare the schema literals with `regex_translation.translate`.
3. Specs and docs: the `datatype-constraints` delta, `AGENTS.md`, and the `.agents/summary/` pages that describe the
   email rule. A repository search found no `Mailbox` text in `docs/` or `DEVELOPING.md`.
4. Traceability: `openspec/traceability.json` and the badge text, if the checker changes it.
5. Dependencies: none.
