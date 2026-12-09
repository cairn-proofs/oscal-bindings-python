# Design

## Context

The change adds the three categories that the pinned `v0.11.0+oscal.1.2.3` error taxonomy introduced. The
taxonomy gives no parent category to reference error, integrity error, or resolution error. The `error-model`
specification of the pinned artifact defines these categories.

The binding exposes error categories as exception classes, and a caller tests a category with `isinstance`. The
existing classes live in the modules that raise them. No resolution module exists yet. Issue
[#113](https://github.com/cairn-proofs/oscal-bindings-python/issues/113) adds reference resolution, and issue
[#114](https://github.com/cairn-proofs/oscal-bindings-python/issues/114) adds profile resolution. This change supplies
only their public error categories. It also names them `OscalReferenceError`, `OscalIntegrityError`, and
`OscalResolutionError`, which follows the existing category-to-class naming convention.

## Goals / Non-Goals

**Goals:**

1. Give each new category one public exception class with no parent category.
2. Make the top-level and version-package API expose the same class objects through one public list.
3. Make the conformance category map recognize all ten categories of the pinned corpus.
4. Give each new contract scenario a test of the behavior that exists now.

**Non-Goals:**

1. Add a reference-resolution or profile-resolution operation, or raise one of the new classes.
2. Change the traceability statuses of ERR-014, ERR-015, or ERR-016.
3. Change an existing error class, category mapping, or conformance expected-failure rule.

## Decisions

### D1: Each class inherits directly from `Exception`

`OscalReferenceError`, `OscalIntegrityError`, and `OscalResolutionError` each have `Exception` as their only base.
No shared custom base joins them. This makes each category independent under `isinstance`.

Alternatives considered:

1. Inherit from `OscalParseError`: reject because each new category is explicitly outside parse error.
2. Inherit from `OscalReferenceError` for integrity or resolution: reject because neither category has a parent
   category.
3. Inherit from `OSError`, `ValueError`, or `FileNotFoundError`: reject because the issue requires each new class to
   stay outside `FileNotFoundError`, and the other built-in bases add no required behavior.

### D2: Define the classes in a private taxonomy module

Define all three classes in `src/oscal_bindings/v1/_errors.py`. Import them into `oscal_bindings.v1` and list them in
`v1.__all__`. The top-level package then re-exports the same objects through its existing star import.

This placement keeps the version package's rule that `v1/__init__.py` only re-exports definitions. It also gives the
future reference-resolution and profile-resolution modules one neutral import location. Neither domain imports the
other through the parser module.

Alternatives considered:

1. Define the classes in `parser.py`: reject because this suggests that parsing owns categories that parsing never
   raises.
2. Define each class in its future operation module: reject because this creates modules for operations that do not
   exist and splits one taxonomy decision across files.
3. Define the classes in `v1/__init__.py`: reject because that module only re-exports definitions.

### D3: Extend the existing conformance category map

Add the three classes to `tests/test_conformance.py` and map them to `reference-error`, `integrity-error`, and
`resolution-error` in `_CATEGORIES`. Delete `NOT_YET_MAPPED_CATEGORIES`, then make the mapped-set test compare the
corpus categories directly with the categories that `category()` returns.

Keep `assert_category_tree` as the check that a new error belongs only to its own category. Add one test for each
contract scenario ERR-014.01, ERR-015.01, and ERR-016.01. Each test instantiates its category class and checks the
category tree. The tests carry no `@pytest.mark.spec` marker: they do not run the resolution situation of the
scenarios, and the pinned corpus cases already cite ERR-014.01, ERR-015.01, and ERR-016.01, so the contract scenarios
stay covered. Each test checks the part that this binding now implements: category identity and the absence of a
forbidden parent.

The public-surface snapshot in `tests/support/version_package.py` gains the three names. The existing snapshot tests
then check the top-level package, the version package, and object identity without a new test helper.

Alternative considered: add a separate test module for category classes. Reject because `test_conformance.py` already
owns category mapping, the complete category set, and the parent-tree assertion.

### D4: Leave traceability statuses unchanged

The record follows the rule of the archived `adopt-binding-templates-checker` design. A requirement stays
`not-implemented` while an expected-failure rule selects a corpus case that cites it. The
expected-failure rules for the reference and profile operations still select the cases for ERR-014, ERR-015, and
ERR-016. This change only adds classes, so the statuses remain `not-implemented`.

Each new public class is a public operation, so SRF-003 requires one `operations` entry for it in
`openspec/traceability.json`. Each entry cites `ERR-001`, the `implemented` requirement that lists the error
categories. No entry cites ERR-014, ERR-015, or ERR-016, because SRF-016 requires each cited requirement to be
`implemented`.

### D5: Document the public categories in the error guide

Add the three classes to the `Error categories` section of `docs/errors.md`. State the class, the category, and the
absence of a parent. State that no current parse operation raises them. The generated API documentation includes
them through the public exports.

## Risks / Trade-offs

1. [A caller expects the classes to be raised immediately] → The guide names the categories and states that the
   resolution operations arrive separately.
2. [A future operation imports a category from another operation's module] → The neutral private module gives both
   operations one import location.
3. [An API addition breaks the published-surface snapshot tests] → Update the literal snapshot in the same change.
4. [The new module exposes implementation names through the API docs] → The module is private, and only the three
   class names enter `v1.__all__`.

## Migration Plan

The API addition needs no data migration. Revert the change to remove the classes and restore the prior category map.

## Open Questions

None.
