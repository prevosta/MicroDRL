# The version is the number of commits

The version is `v` plus the number of git commits, such as `v12`. It needs no bookkeeping, and it can be shown in every video.

## Consequences

- History is never squashed or rewritten. That would change the count, and the versions in published videos would point to other code.
- Two branches can have the same version with different code. Only on `main` does a version name one state of the project.
- Uncommitted changes do not show in the version, so commit before making a video.
