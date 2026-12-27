# Checking a release

## What CI signs

The release pipeline signs three files on each tag run:

1. The wheel and the sdist. They are attached to the GitHub release and uploaded to PyPI.
2. `api-docs.zip`. It is attached to the GitHub release and deployed to GitHub Pages.

The `attest` job of `.github/workflows/build.yml` signs these files after the `checks` job and each
`test` job passed. The test jobs run the conformance corpus of the pinned spec artifact. The
`build` job fails when an upstream job failed or was cancelled, and `attest` needs `build`.

A file from PyPI has the same bytes as the release asset. The same command thus checks a file from
either source.

## What you need

You need the GitHub CLI `gh`, signed in with `gh auth login`.

## Check a file

Download the three files of a release. Replace `<version>` with the version that you want to check:

```bash
gh release download v<version> \
  --repo cairn-proofs/oscal-bindings-python \
  --pattern '*.whl' \
  --pattern '*.tar.gz' \
  --pattern 'api-docs.zip'
```

Check one downloaded file for each run:

```bash
gh attestation verify <file> \
  --repo cairn-proofs/oscal-bindings-python \
  --signer-workflow cairn-proofs/oscal-bindings-python/.github/workflows/build.yml \
  --source-ref refs/tags/v<version>
```

Replace `<file>` with the wheel, the sdist, or `api-docs.zip`.

Exit code 0 means that `build.yml` of this repository signed this exact file on the tag
`v<version>`. A file with one changed byte fails, because no attestation exists for its digest.

## Read the repository, the tag and the commit

Add the JSON output options to the same command. It prints the repository, the tag, and the commit
that the attestation records:

```bash
gh attestation verify <file> \
  --repo cairn-proofs/oscal-bindings-python \
  --signer-workflow cairn-proofs/oscal-bindings-python/.github/workflows/build.yml \
  --source-ref refs/tags/v<version> \
  --format json \
  --jq '.[0].verificationResult.signature.certificate | {sourceRepositoryURI, sourceRepositoryRef, sourceRepositoryDigest}'
```

Print the commit that the tag points to now, and compare it with `sourceRepositoryDigest`:

```bash
gh api repos/cairn-proofs/oscal-bindings-python/commits/v<version> --jq .sha
```
