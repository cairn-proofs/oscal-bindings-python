# Design

## Context

See proposal.md, "Why", for the motivation.

1. `_parse_target` (`src/oscal_bindings/v1/reference_resolution.py`) selects the parse of the bytes
   of a target. It skips one leading `_UTF8_BOM` (`b"\xef\xbb\xbf"`), then each byte of
   `_JSON_SPACE` (space, tab, line feed, carriage return). When the next byte is `{`, it gives the
   remaining bytes to the JSON parse. Otherwise it gives them to
   `oscal_bindings.v1.extensions.yaml_io._parse_oscal_yaml`. The JSON parse never sees the byte
   order mark, so it accepts the bytes. RFC 8259, Section 8.1, lets the JSON parse accept or reject
   the mark, so REF-009 accepts both.
2. `resolve_import` reaches `_parse_target` through `_resolve_import_owner` and `_read_resource`.
   `resolve_document_link` calls `_parse_target(content)` directly for a link whose `href` is not a
   fragment.
3. `test_json_bytes_with_a_bom_never_take_the_yaml_path` in `tests/test_reference_resolution.py`
   cites REF-009.05. It patches `_parse_oscal_yaml` with `monkeypatch` to raise `AssertionError`,
   resolves the import of a profile to `EF BB BF` and a JSON catalog, and asserts a
   `CatalogDocument`. It does not call `resolve_document_link`.
4. The corpus of the pin has the input `documents/resolution/ssp-leveraged-links.json`. Its link
   `$['system-security-plan']['system-implementation']['leveraged-authorizations'][0]['links'][0]`
   has the relation `system-security-plan` and the absolute `href`
   `https://example.org/l/ssp.json`. The corpus cases of REF-015.01 and REF-016.01 resolve this
   link with no base URI. The test module reads corpus files through `RESOLUTION` and `VALID`.

## Goals / Non-Goals

**Goals:**

1. A test of REF-009.05 for each of the two operations that the issue names.

**Non-Goals:**

1. A change to the selection rule of `_parse_target`. The binding meets REF-009.05 for both
   operations. A local run with the YAML parser patched to fail returned a
   `SystemSecurityPlanDocument` from `resolve_document_link`.
2. A change to `docs/reference-resolution.md`. The issue asks for no document change.

## Decisions

1. **Parametrize the existing test over the operation.** The test gets
   `@pytest.mark.parametrize("operation", ["import", "document-link"])` and keeps its name, its
   `@pytest.mark.spec("REF-009.05")` marker and its `monkeypatch` patch. For each value, the test
   builds the document, the reference, the resolver bytes and the expected type:
   1. `import`: the document is `ob.parse_oscal(_profile_text("https://example.org/catalog.json"))`,
      the reference is `$['profile']['imports'][0]['href']`, the bytes are
      `b"\xef\xbb\xbf" + _catalog_bytes()`, the call is `ob.resolve_import`, and the expected type
      is `models.CatalogDocument`. This is the current test without change.
   2. `document-link`: the document is
      `ob.parse_oscal((RESOLUTION / "ssp-leveraged-links.json").read_bytes())`, the reference is the
      link of item 4 of "Context", the bytes are
      `b"\xef\xbb\xbf" + (VALID / "system-security-plan.json").read_bytes()`, the call is
      `ob.resolve_document_link`, and the expected type is `models.SystemSecurityPlanDocument`.

   Both calls take `None` as the base URI and the resolver of `_capture(content=...)`.

   Alternative: a second test function for `resolve_document_link`. It repeats the patch and the
   assertion. One parametrized test keeps one citation of REF-009.05 for one rule. The
   parametrization is the smaller change.

   Alternative: no new test, because both operations share `_parse_target`. Work item 1 of #148
   names both operations. A test of each operation also fails when one operation stops using
   `_parse_target`.

2. **Keep the patch target `oscal_bindings.v1.extensions.yaml_io._parse_oscal_yaml`.**
   `_parse_target` imports that name from `yaml_io` at each call, so the patch of the module
   attribute reaches both operations. A wrong selection raises `AssertionError` with the message
   "the JSON bytes reached the YAML parser", and the test fails.

3. **Change no record entry.** REF-009 already has the status `implemented` in
   `openspec/traceability.json`, and `tests/support/spec_not_applicable.py` has no REF-009.05 entry.
   The binding checker runs with `--write` to check the badge. Source: work items 3 and 4 of
   #148, which the pin move of #135 already met.

## Error handling

The change adds no runtime path. The test has these failure conditions:

1. The bytes reach the YAML parser: the patch raises `AssertionError`, and pytest reports a failure.
2. The target is not of the expected type: the `isinstance` assertion fails.
3. The parse fails: `resolve_import` or `resolve_document_link` raises `OscalParseError`, and
   pytest reports an error.

## Testability

The change is one unit test that runs offline with corpus files of the pinned artifact.
`tests/test_spec_coverage.py` checks that REF-009.05 has a citation and no
`spec_not_applicable.py` entry.

## Risks / Trade-offs

1. [A later corpus release changes `ssp-leveraged-links.json` or the link at index 0] → The test
   fails on the pin move. The pin move then updates the reference in the test.
