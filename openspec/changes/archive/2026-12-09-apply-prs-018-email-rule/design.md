# Design

## Context

`OscalEmailAddress` is a `str` annotation that chains three pydantic-core patterns. The first two come from the pinned
schema. The third is the RFC 5321 `Mailbox` grammar with the RFC 6531 extension. PRS-018 permits the schema patterns
and requires the control-character rule. It forbids the third pattern. See `proposal.md` for the motivation.

The generated models, `validate_element`, and the back-matter builders all use the same datatype annotation. No builder
accepts an email-address field, so a builder has no separate email case. The existing builder check for DTC-009 stays
unchanged.

`openspec/traceability.json` already lists PRS-018 as `implemented`. The record needs a check, not a status change.

## Goals / Non-Goals

**Goals:**

1. Apply only the schema patterns and the control-character rule to an email address.
2. Keep the schema pattern literals equal to the output of `regex_translation.translate`.
3. Keep one validation path for parse, element validation, model construction, and builders.
4. Remove the local requirement and text that conflict with PRS-018.

**Non-Goals:**

1. Change the schema pin, the naming manifest, or generated model names.
2. Change URI or date-time validation.
3. Add an email validation API or a dependency such as `email-validator`.
4. Edit archived changes or historical review files.

## Decisions

### D1. Add a separate control-character pattern to the chain

Keep `_STRING_PATTERN` and `_EMAIL_PATTERN` unchanged. Add a local constant, for example
`_NO_CONTROL_CHARACTER: Final = r"^[^\x00-\x1F\x7F]*$"`, and chain it with the two schema patterns.

The constant is not a schema literal. Do not add it to the equality map of
`test_each_pattern_literal_is_the_translation_of_its_schema_pattern`.

Alternatives:

1. Fold the control-character class into `_EMAIL_PATTERN`. This breaks the drift test, because the literal no longer
   equals `translate` of the schema pattern.
2. Use a Python validator function. This adds a Python call to the JSON parse path. The module uses pydantic-core for
   the datatype checks.
3. Change `regex_translation.translate`. This affects each schema pattern and does not express an email-only rule.

### D2. Remove the Mailbox grammar and its private constants

Delete `_MAILBOX` and the constants that only the Mailbox grammar uses: `_NON_ASCII`, `_ATEXT`, `_DOT_STRING`,
`_QUOTED_STRING`, `_LET_DIG`, `_SUB_DOMAIN`, `_DOMAIN`, and `_ADDRESS_LITERAL`. Keep `_IPV4`, `_IPV6`, and the other
constants that the RFC 3986 grammar uses. Remove the Mailbox text from the module docstring and from the
`OscalEmailAddress` docstring.

### D3. Remove DTC-008 as a whole

The delta removes DTC-008 with a reason and a migration. It does not replace the requirement with a copy of PRS-018.
A local copy can drift from the contract and adds no behavior. The tests cite the contract scenarios directly.
DTC-001, DTC-004, and DTC-009 continue to cover the schema patterns, the unchanged value text, and the validation
paths.

### D4. Test the contract scenarios and the newly permitted values

Use exact scenario tests for the control characters and the international address:

1. `a@b`, U+0001, `.org` is rejected. Cite `PRS-018.01`.
2. `a@b`, U+007F, `.org` is rejected. Cite `PRS-018.03`.
3. `用户@例子.广告` is accepted. Cite `PRS-018.02`.

Update `EMAIL_CASES` in `tests/test_datatypes.py`. `Name <a@example.com>`, `a@@b`, `a..b@example.com`, `a@example-`, and
`a@-example` become accepted. Keep the rejected cases that the schema patterns reject.

Add path tests in `tests/test_datatype_constraints.py` for parse, `validate_element`, and a Python-built model. The
non-mailbox acceptance tests take no scenario marker. No PRS-018 scenario names those values. The exact scenario tests
above carry the markers.

### D5. Update only current documentation

Update `AGENTS.md` and the email rows in `.agents/summary/components.md` and `.agents/summary/data_models.md`. State
the schema patterns, the control-character rule, and the removal of the RFC grammar. A repository search found no
Mailbox text in `docs/` or `DEVELOPING.md`. A search of `scripts/` found no Mailbox rule. Leave archived changes and
review files unchanged.

## Risks / Trade-offs

1. More permissive email values → This is the behavior that PRS-018 requires. A consumer that needs an RFC 5321
   mailbox must apply its own check.
2. A control character passes the schema patterns but fails the new rule → The chained pattern rejects it in the same
   pydantic-core validation. The tests cover both ends of the control range.
3. The local control literal gets treated as a schema literal → The drift test maps only the four schema literals.
   Keep the new constant out of that map.
4. A leftover Mailbox reference remains → Run a repository search over current docs and source after the edits. Exclude
   archives, reviews, and `tmp/`.

## Migration Plan

No data migration or deployment step applies. The change ships as a behavior correction in the next library release.
Rollback means a revert of the change commit. No pin, schema, or generated-model change is needed.
