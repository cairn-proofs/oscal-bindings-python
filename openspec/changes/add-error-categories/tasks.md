# Tasks

## 1. Public error categories

- [x] 1.1 Create `src/oscal_bindings/v1/_errors.py` with `OscalReferenceError`, `OscalIntegrityError`, and
  `OscalResolutionError`. Give each class `Exception` as its only base. Import all three into `oscal_bindings.v1`, add
  each name to `v1.__all__`, and add the names to the published-surface snapshot in `tests/support/version_package.py`.
  Add one `operations` entry for each new class to `openspec/traceability.json`, each with
  `"requirements": ["ERR-001"]`. Verify with
  `hatch test tests/test_oscal_bindings.py tests/test_prop_version_package.py tests/test_traceability.py`.

## 2. Category mapping and scenario coverage

- [x] 2.1 In `tests/test_conformance.py`, map the three classes to `reference-error`, `integrity-error`, and
  `resolution-error`. Delete `NOT_YET_MAPPED_CATEGORIES` and make `test_every_category_is_mapped` compare all mapped
  categories with the corpus index. Add one test for each of ERR-014.01, ERR-015.01, and ERR-016.01, with no
  `@pytest.mark.spec` marker: the tests do not run the scenarios' resolution situations, and the pinned corpus cases
  already cover the contract scenarios. Each test instantiates its category class, asserts
  `cls.__bases__ == (Exception,)`, and uses `assert_category_tree` to check its category and the absence of a forbidden
  parent. Verify with `hatch test tests/test_conformance.py`.

## 3. User documentation

- [x] 3.1 Add the three categories to the `Error categories` section of `docs/errors.md`. Give each class, its category,
  and its lack of a parent category. State that no current parse operation raises these errors. Verify that the
  section names all three classes and gives the same parent rules as ERT-007.

## 4. Integration checks

- [x] 4.1 Run `openspec validate --all --strict` and capture `hatch run release` to `tmp/release.log` with its exit
  status. Confirm that validation and the full generate, lint, typing, security, test-matrix, and documentation gate
  pass. Check that `build/api-docs/oscal_bindings/v1.html` names all three classes. Record the commands and results in
  the commit message.

## Workflow follow-up

- Archive the change after review. In the archive commit, add ERT-006 and ERT-007 to `openspec/spec-ids.yaml` and set
  `ERT.next` to `8`.
- Verify the archived result and leave `tests/support/expected_failures.py` unchanged. `openspec/traceability.json`
  gains only the three new operation entries from task 1.1; its requirement statuses stay unchanged.
