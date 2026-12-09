# Proposal

## Why

The pinned error taxonomy adds reference, integrity, and resolution as independent error categories. This binding has
no class for any of these categories. A caller therefore cannot test for one of them before the resolution operations
exist.

## What Changes

1. Add `OscalReferenceError`, `OscalIntegrityError`, and `OscalResolutionError` as independent subclasses of
   `Exception`. Each class has no parent category.
2. Export the three classes from `oscal_bindings.v1` and the top-level `oscal_bindings` package. Add each name to the
   one public list, `oscal_bindings.v1.__all__`.
3. Map each class to its corpus category and test the scenario of each category as far as this change can. The tests
   cover category membership and the absence of a forbidden parent. They do not run the resolution situation that
   raises each error.
4. Document the three categories in the error guide.

## Capabilities

### New Capabilities

1. None.

### Modified Capabilities

1. `error-tests`: add the class-to-category rules for the reference, integrity, and resolution categories, including
   their independent class hierarchies.

## Impact

1. The public API gains three exception classes. This change removes no name and changes no existing behavior.
2. The conformance category mapping recognizes all eleven categories of the pinned taxonomy.
3. The public-surface snapshot and the error guide change with the API.
4. The resolution operations keep their own issues. The traceability statuses of ERR-014, ERR-015, and ERR-016 stay
   `not-implemented` while their corpus cases remain expected failures for those issues.
