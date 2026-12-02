"""Scenarios of the pinned spec artifact that no test of this binding cites.

Each entry maps a scenario identifier to the reason. ``tests/test_spec_coverage.py``
fails when a listed scenario is also cited by a test or a corpus case, or when
an identifier is not a scenario of the pinned artifact (a retired scenario, for
example). A scenario that applies to this binding and that the binding meets
gets a test with ``@pytest.mark.spec("<id>")`` instead of an entry here.

An entry has one of two kinds. A scenario that does not apply says why in a
specific statement, for example that it describes a process of the contract
store. A known gap starts its reason with ``KNOWN GAP`` and names the issue that
implements the behavior. That issue removes the entry and cites the scenario
with a test or a corpus case in the same pull request.

The sections follow the capabilities of the artifact, so that a change to one
capability touches one section.
"""

from __future__ import annotations

NOT_APPLICABLE: dict[str, str] = {
    # -- backmatter-builders ------------------------------------------------------
    # -- binding-surface ----------------------------------------------------------
    "SRF-008.01": (
        "The scenario checks a process of the contract store: the store puts "
        "docs/sticker.md in the spec artifact. The binding does not build the "
        "artifact."
    ),
    "SRF-008.02": (
        "The scenario checks a process of the contract store: docs/sticker.md of "
        "the store holds both badges. The binding reads no such file; the README "
        "of the binding holds its own version badge."
    ),
    "SRF-011.01": (
        "The scenario checks a process of the contract store: the store puts "
        "templates/binding/ in the spec artifact. The binding does not build the "
        "artifact."
    ),
    "SRF-011.02": (
        "The scenario checks a process of the contract store: a stale generated "
        "binding checker fails the checks of the store. The binding does not run "
        "the store checks."
    ),
    "SRF-011.05": (
        "The scenario checks a process of the contract store: the store checks "
        "fail when its agent guide template cites an unknown store identifier. "
        "The binding does not check the template."
    ),
    "SRF-014.01": (
        "The scenario checks a process of the contract store: a changed store "
        "config fails the store checks until the template follows. The binding "
        "does not run the store checks."
    ),
    "SRF-014.02": (
        "The scenario checks a process of the contract store: a stale replacement "
        "sentence of the template fails the store checks. The binding does not "
        "run the store checks."
    ),
    "SRF-014.03": (
        "The scenario checks a process of the contract store: the store writes "
        "the template config so that it names the binding checker. The binding "
        "does not generate the template."
    ),
    "SRF-009.03": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no test shows "
        "that the workflow of the status badge runs the corpus, and the README of "
        "the binding shows no status badge."
    ),
    "SRF-009.04": (
        "KNOWN GAP #103: the binding has no binding checker yet, so the sticker "
        "conditions are not checked as a whole yet, and no test shows that a "
        "listed expected failure keeps the binding eligible."
    ),
    "SRF-010.01": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "rejects a binding-local requirement that uses a store prefix."
    ),
    "SRF-010.02": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "accepts a binding-local requirement with a prefix of the binding."
    ),
    "SRF-011.03": (
        "KNOWN GAP #103: the binding has no binding checker yet, so the binding "
        "holds no copy of the binding checker, so no test runs it without "
        "installed packages."
    ),
    "SRF-011.04": (
        "KNOWN GAP #103: the binding has no binding checker yet, so the binding "
        "holds no copy of the pre-commit hook, so no test shows that a changed "
        "archive hash fails the hook."
    ),
    "SRF-012.01": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "fails a prefix of the store in the ledger of the binding."
    ),
    "SRF-012.02": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "resolves the citation of a store identifier in a binding spec."
    ),
    "SRF-012.03": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "fails the citation of an unknown store identifier in a binding spec."
    ),
    "SRF-012.04": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "applies the identifier rule of the store to the specs of the binding."
    ),
    "SRF-013.01": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "fails a record entry that mixes a contract identifier with a "
        "binding-local identifier."
    ),
    "SRF-013.02": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "fails a record entry that cites a retired contract identifier."
    ),
    "SRF-013.03": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "fails a record entry that cites an unknown binding-local identifier."
    ),
    "SRF-013.04": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "names an operation that two record entries hold."
    ),
    "SRF-013.05": (
        "KNOWN GAP #103: the binding has no binding checker yet, so no check "
        "reports a valid record as passing."
    ),
    "SRF-002.01": (
        "A rule that classifies an example operation: this binding exposes "
        "no asynchronous or other adaptation function, and its traceability "
        "record holds no binding-local entry."
    ),
    "SRF-003.02": (
        "The binding exposes no binding-local operation, so its "
        "traceability record has no binding-local entry to check."
    ),
    "SRF-005.01": (
        "The binding declares no binding-local operation, so no operation "
        "of it is promoted to a contract requirement."
    ),
    "SRF-005.02": (
        "The binding declares no binding-local operation, so no promoted "
        "operation exists that could need deprecation."
    ),
    "SRF-006.02": (
        "The store's own checks fail on a stale requirement index; the "
        "binding does not generate or check the index, it only reads the "
        "pinned one."
    ),
    # -- constraint-validation ----------------------------------------------------
    "CNS-001.01": (
        "The scenario checks a process of the contract store: the store checks "
        "the digests of its vendored metaschema modules. The binding vendors no "
        "module."
    ),
    "CNS-001.02": (
        "The scenario checks a process of the contract store: the spec artifact "
        "holds metaschema/1.2.3/. The binding does not build the artifact."
    ),
    "CNS-002.01": (
        "The scenario checks a process of the contract store: the store "
        "classifies a constraint whose target selects nothing as defective. The "
        "binding reads the manifest, which holds no defective constraint."
    ),
    "CNS-002.02": (
        "The scenario checks a process of the contract store: the store "
        "classifies a has-cardinality constraint with an excluded target as "
        "defective. The binding reads the manifest, which holds no defective "
        "constraint."
    ),
    "CNS-002.03": (
        "The scenario checks a process of the contract store: the store "
        "classifies a has-cardinality constraint that no document meets as "
        "defective. The binding reads the manifest, which holds no defective "
        "constraint."
    ),
    "CNS-003.01": (
        "The scenario checks a process of the contract store: the store checks "
        "that each item of its exclusion list names a vendored constraint. The "
        "binding keeps no exclusion list."
    ),
    "CNS-003.02": (
        "The scenario checks a process of the contract store: each item of the "
        "exclusion list of the store holds an issue URL. The binding keeps no "
        "exclusion list."
    ),
    "CNS-004.01": (
        "The scenario checks a process of the contract store: the store checks "
        "that the manifest is the result of its generation. The binding does not "
        "generate the manifest."
    ),
    "CNS-004.02": (
        "The scenario checks a process of the contract store: the store checks "
        "the manifest against its JSON Schema. The binding does not generate the "
        "manifest."
    ),
    "CNS-005.01": (
        "The scenario checks a process of the contract store: the store leaves a "
        "WARNING constraint out of the manifest when it generates the manifest. "
        "The binding does not generate the manifest."
    ),
    "CNS-005.02": (
        "The scenario checks a process of the contract store: the store leaves an "
        "excluded constraint out of the manifest when it generates the manifest. "
        "The binding does not generate the manifest."
    ),
    "CNS-019.01": (
        "The scenario checks a process of the contract store: the store checks "
        "the queries of an entry against a reference evaluator. The binding holds "
        "no reference evaluator."
    ),
    "CNS-020.01": (
        "The scenario checks a process of the contract store: the store checks "
        "that each reportable entry has a corpus case. The binding does not build "
        "the corpus."
    ),
    "CNS-020.02": (
        "The scenario checks a process of the contract store: the store checks "
        "that no valid corpus document fails an entry. The binding does not build "
        "the corpus."
    ),
    "CNS-020.03": (
        "The scenario checks a process of the contract store: the store checks "
        "the locations of the corpus cases against its reference evaluator. The "
        "binding does not build the corpus."
    ),
    "CNS-021.01": (
        "The scenario checks a process of the contract store: the store decides "
        "which entries are reportable when it builds the corpus. The binding does "
        "not build the corpus."
    ),
    "CNS-021.02": (
        "The scenario checks a process of the contract store: the store decides "
        "which entries are reportable when it builds the corpus. The binding does "
        "not build the corpus."
    ),
    "CNS-022.01": (
        "The scenario checks a process of the contract store: the store compares "
        "the failures of the manifest with its reference evaluator. The binding "
        "holds no reference evaluator."
    ),
    "CNS-006.01": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows that two queries of one entry that select the same node "
        "give that node once."
    ),
    "CNS-007.01": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows that the target queries select only the nodes of the same "
        "document."
    ),
    "CNS-007.02": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows that the element context queries of a type select the "
        "context nodes of its entries."
    ),
    "CNS-008.01": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows that an open entry lists a value that a closed entry of "
        "the same node does not list."
    ),
    "CNS-012.01": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows that a part with no key field value has no key."
    ),
    "CNS-012.02": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows that a key field with a prefix drops the prefix from the "
        "value."
    ),
    "CNS-014.02": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows that the index of a union of nodes of two documents is "
        "partial."
    ),
    "CNS-015.02": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows that a reference into a leveraged system gives no failure."
    ),
    "CNS-023.01": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows that the element context queries of an item type apply to "
        "each item of a list."
    ),
    "CNS-026.02": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows the order of two locations that differ at a name segment."
    ),
    "CNS-026.03": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows the order of two locations with names outside the Basic "
        "Multilingual Plane."
    ),
    "CNS-026.04": (
        "KNOWN GAP #102: the binding evaluates no metaschema constraint yet, so "
        "no test shows that a location that is a prefix of another comes first."
    ),
    # -- document-facade ----------------------------------------------------------
    # -- document-parsing ---------------------------------------------------------
    "PRS-010.01": (
        "The binding documents no limit on the bytes of a JSON input (docs/limits.md: "
        "no limit bounds the input size), so the scenario's "
        "precondition never holds."
    ),
    "PRS-011.01": (
        "Optional rule (PRS-011): the binding documents no limit on the number "
        "of structured entries of a parse error, so no entry limit stops a "
        "parse."
    ),
    "PRS-011.02": (
        "Optional rule (PRS-011): the binding documents no limit on the number "
        "of structured entries of a parse error, so there is no entry limit to "
        "stay within."
    ),
    "PRS-011.03": (
        "Optional rule (PRS-011): the binding documents no limit on the number "
        "of structured entries of a parse error, so there is no entry limit to "
        "reach."
    ),
    "PRS-012.02": (
        "The binding documents no limit on validation time, so no such limit "
        "stops a parse after a short list of entries."
    ),
    "PRS-012.03": (
        "The binding documents no limit on the bytes of a JSON input, so no "
        "byte limit applies to an invalid document."
    ),
    # -- element-validation -------------------------------------------------------
    "ELV-004.01": (
        "The scenario starts from a binding that documents a failure limit for element "
        "validation; this binding has no limit on the number of failures (its only "
        "documented limit for element validation is the depth limit, which ELV-004.02 "
        "covers), and ELV-004.03 pins that it lists every failure."
    ),
    # -- error-model --------------------------------------------------------------
    "ERR-001.08": (
        "The scenario compares two bindings in different languages; a single "
        "binding cannot show agreement between a raising binding and a "
        "returning binding."
    ),
    "ERR-010.01": (
        "The scenario compares two bindings in different languages; a single "
        "binding cannot show agreement between a raising binding and a "
        "returning binding."
    ),
    # -- model-derivation ---------------------------------------------------------
    "MDL-007.01": (
        "The derivation guard runs in the store, which writes the manifest; the "
        "binding reads the manifest and holds no wrapper derivation to abort."
    ),
    "MDL-007.02": (
        "The wrapper count guard belongs to the store's derivation; the binding "
        "reads the finished manifest and does not count derived wrappers."
    ),
    "MDL-007.03": (
        "Reporting uncovered name collisions is a step of the store's derivation; "
        "the binding checks the manifest for unique names (NAM-003), not collisions."
    ),
    "MDL-009.01": (
        "The scenario compares a Go binding and a Rust binding, so no test of "
        "this Python binding can run it."
    ),
    "MDL-021.01": (
        "A missing singular name aborts the store's derivation; the binding "
        "takes singular names from the finished manifest and derives none."
    ),
    "MDL-021.02": (
        "A branch without a distinguishing property aborts the store's derivation; "
        "the binding reads the finished manifest and derives no branches."
    ),
    "MDL-021.04": (
        "Reporting each missing singular name at once is a step of the store's "
        "derivation, which the binding does not run."
    ),
    # -- naming-manifest ----------------------------------------------------------
    "NAM-005.03": (
        "A name change is an edit of overrides.json in the spec store; the binding "
        "holds no override data and never writes names.json."
    ),
    "NAM-015.01": (
        "Override validation is a rule of the store generation; the binding reads "
        "no overrides.json and has no generation step."
    ),
    "NAM-015.02": (
        "Override validation is a rule of the store generation; the binding reads "
        "no overrides.json and has no generation step."
    ),
    "NAM-015.03": (
        "Override validation is a rule of the store generation; the binding reads "
        "no overrides.json and has no generation step."
    ),
    "NAM-006.01": (
        "The store check that regenerates names.json and compares it with the "
        "committed file is a store process; the binding has no generator of the "
        "manifest."
    ),
    "NAM-006.02": (
        "Reproducibility of the generation that writes names.json is a property of "
        "the store generator, which the binding does not run."
    ),
    "NAM-006.03": (
        "The store check on the manifest of a previous release is a store process; "
        "the binding pins one artifact and holds no previous manifest."
    ),
    "NAM-016.01": (
        "The check of the previous release manifest belongs to the store "
        "generation; the binding never reads a previous manifest."
    ),
    "NAM-007.01": (
        "Name stability across releases is kept by the store generation from the "
        "previous manifest; the binding takes names from the pinned manifest only."
    ),
    "NAM-007.02": (
        "Qualifying a new clashing definition is a rule of the store generation; "
        "the binding takes names from the pinned manifest only."
    ),
    "NAM-017.01": (
        "Reporting dropped names is output of the store generation; the binding has "
        "no generation step."
    ),
    "NAM-017.02": (
        "Reporting dropped names is output of the store generation; the binding has "
        "no generation step."
    ),
    "NAM-008.01": (
        "The name check against the latest released artifact is a store check on "
        "pull requests; the binding runs no such check."
    ),
    "NAM-008.02": (
        "The name check against the latest released artifact is a store check on "
        "pull requests; the binding runs no such check."
    ),
    "NAM-008.04": (
        "The name check against the latest released artifact is a store check on "
        "pull requests; the binding runs no such check."
    ),
    "NAM-018.01": (
        "Choosing the latest release tag is a rule of the store name check; the "
        "binding selects its artifact by an explicit pin."
    ),
    "NAM-019.01": (
        "Reading release tags and history is a step of the store name check; the "
        "binding does not read git tags of the store."
    ),
    "NAM-019.02": (
        "Reading release tags and history is a step of the store name check; the "
        "binding does not read git tags of the store."
    ),
    # -- schema-versioning --------------------------------------------------------
    "VER-003.01": (
        "The store decides how its artifact version increments; the binding "
        "only pins one version and never releases the artifact."
    ),
    "VER-003.02": (
        "The store decides how its artifact version increments for a corpus "
        "fixture fix; the binding does not release the artifact."
    ),
    "VER-003.03": (
        "The store decides how its artifact version increments for a "
        "stricter parse rule; the binding does not release the artifact."
    ),
    "VER-003.04": (
        "The store decides how its artifact version increments for an "
        "addition; the binding does not release the artifact."
    ),
    "VER-003.05": (
        "The store decides how its artifact version increments for a prose "
        "clarification; the binding does not release the artifact."
    ),
    "VER-004.02": (
        "The store sets the artifact version when it moves to a compatible "
        "OSCAL release; the binding only pins the resulting version."
    ),
    "VER-004.03": (
        "The store sets the artifact version when it moves to a new OSCAL "
        "major version; the binding only pins the resulting version."
    ),
    "VER-004.04": (
        "Version precedence is a Semantic Versioning comparison that the "
        "store applies to its releases; no code of the binding compares "
        "artifact versions."
    ),
    "VER-006.01": (
        "The scenario describes the store's own corpus:check; the binding "
        "runs no such check and its runner ignores known-defects."
    ),
    "VER-006.02": (
        "The scenario describes a check of the store's tracked files; the "
        "binding does not hold or check store content."
    ),
    "VER-006.03": (
        "The scenario describes a check of how the store lists known "
        "implementations; the binding does not hold or check store content."
    ),
    "VER-003.06": (
        "The scenario checks a process of the contract store: the store checks "
        "that its VERSION file has no pre-release label. The binding has no "
        "VERSION file for the spec artifact."
    ),
    "VER-008.01": (
        "The scenario checks a process of the contract store: the store checks "
        "that its next version is the latest release or one step above it. The "
        "binding does not version the spec artifact."
    ),
    "VER-008.02": (
        "The scenario checks a process of the contract store: the store checks "
        "that its next version is the latest release or one step above it. The "
        "binding does not version the spec artifact."
    ),
    "VER-008.03": (
        "The scenario checks a process of the contract store: the store checks "
        "that its next version is the latest release or one step above it. The "
        "binding does not version the spec artifact."
    ),
    "VER-008.04": (
        "The scenario checks a process of the contract store: the store checks "
        "that its next version is the latest release or one step above it. The "
        "binding does not version the spec artifact."
    ),
    "VER-008.05": (
        "The scenario checks a process of the contract store: the store checks "
        "that its next version is the latest release or one step above it. The "
        "binding does not version the spec artifact."
    ),
    "VER-008.06": (
        "The scenario checks a process of the contract store: the store checks "
        "that its next version is the latest release or one step above it. The "
        "binding does not version the spec artifact."
    ),
    "VER-008.07": (
        "The scenario checks a process of the contract store: the store checks "
        "that its next version is the latest release or one step above it. The "
        "binding does not version the spec artifact."
    ),
    # -- serialization ------------------------------------------------------------
    # -- yaml-documents -----------------------------------------------------------
    "YML-001.01": (
        "The scenario describes a binding that exposes no YAML operation; this binding "
        "offers the whole YAML capability and runs the YAML corpus cases."
    ),
    "YML-005.05": (
        "The scenario needs a documented limit on YAML input bytes; this binding "
        "documents none (docs/limits.md states that no limit bounds the input size), "
        "so no such limit exists."
    ),
}
