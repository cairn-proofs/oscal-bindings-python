# Tasks

## 1. Email datatype and tests

- [ ] 1.1 In `src/oscal_bindings/v1/_datatypes.py`, chain a local `_NO_CONTROL_CHARACTER` pattern with
  `_STRING_PATTERN` and `_EMAIL_PATTERN`. Remove `_MAILBOX` and the constants that only the Mailbox grammar uses. Keep
  the RFC 3986 constants. Update the module docstring and the `OscalEmailAddress` docstring. In
  `tests/test_datatypes.py`, update `EMAIL_CASES`: accept `Name <a@example.com>`, `a@@b`, `a..b@example.com`,
  `a@example-`, and `a@-example`. Reject a value with a control character from U+0000 to U+001F or U+007F. Keep the
  cases that the schema patterns reject. Keep the drift-test map limited to the four schema literals. Verify with
  `hatch test tests/test_datatypes.py`.
- [ ] 1.2 In `tests/test_datatype_constraints.py`, replace the Mailbox tests with the exact PRS-018 scenario tests:
  `PRS-018.01` for U+0001, `PRS-018.03` for U+007F, and `PRS-018.02` for `用户@例子.广告`. Add acceptance tests for
  `Name <a@example.com>` and `a@@b`. Exercise parse, `validate_element` on a `metadata-party-with-addresses` element,
  and construction of `MetadataPartyWithAddresses` by field name. Keep the DTC-009 builder test unchanged. Verify with
  `hatch test tests/test_datatype_constraints.py`.

## 2. Current documentation and generation text

- [ ] 2.1 Update the datatype bullet in `AGENTS.md`. State that email uses the schema patterns and the
  control-character rule. Keep the RFC 3986 statement for the URI types. Update the email rows in
  `.agents/summary/components.md` and `.agents/summary/data_models.md`. Search `src/`, `scripts/`, `tests/`, `docs/`,
  `DEVELOPING.md`, `AGENTS.md`, and `.agents/summary/` for `Mailbox`, `5321`, and `6531`. Remove each current
  reference. Do not edit archives, reviews, or `tmp/`. Verify that the search finds no reference outside `__pycache__`.

## 3. Traceability record

- [ ] 3.1 Confirm that `openspec/traceability.json` marks PRS-018 as `implemented`. Set the status if it is not set.
  Run the binding checker of the pinned archive with `--write` to refresh `badge`, then run it without `--write`.
  Verify that both runs succeed after the write and that the record diff holds only the intended status or badge
  change.

## 4. Integration gate

- [ ] 4.1 Run `hatch run release > ./tmp/release.log 2>&1; echo "EXIT: $?"`. Verify that the exit code is 0 and that
  `tests/test_spec_coverage.py` passes. Then run
  `git diff --exit-code -- src/oscal_bindings/v1/models.py src/oscal_bindings/v1/constraints.json` and verify that
  generation changes neither file.
- [ ] 4.2 Run `openspec validate --all --strict` and the binding checker of the pinned archive without `--write`.
  Verify that both exit 0.

## Workflow follow-up

- Sync the `datatype-constraints` delta into `openspec/specs/datatype-constraints/spec.md` with the OpenSpec
  sync/archive workflow. Do not edit the main spec by hand.
- Retire DTC-008 in the spec-id ledger in the sync or archive commit, as the project rules require.
- Archive the change after review.
