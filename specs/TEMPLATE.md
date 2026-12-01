# ID-NNN — Descriptive behavior name

Use this template when preparing a specification. Register its real ID, status,
repository-relative document, dependencies, code and tests in `specs/index.json`.
The template itself is not an indexed product specification.

## Problem

Describe the concrete user problem and why the change is necessary.

## Behavior

State the observable behavior, error paths and restoration/privacy constraints.
Separate desired behavior from what the current implementation already does.

## Dependencies

Explain each prerequisite spec ID from the index and why this behavior needs it.
Use an explicit statement if this specification has no prerequisites.

## Acceptance criteria

List observable outcomes, negative cases and relevant compatibility boundaries.
Define hardware-free checks and separately identify coordinated physical trials.

## Validation evidence

Record actual evidence and its limits. Proposed work has no implementation
claim; implemented work has code/tests but does not imply physical validation.
Validated work must name the observed scope and link its checked-in evidence.

## Out of scope

State excluded behavior so future implementation does not silently broaden scope.
