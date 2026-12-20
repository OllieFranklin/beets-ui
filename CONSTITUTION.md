# Engineering Constitution

## 1. Correctness by construction

Prefer technologies, types and architectures that prevent invalid behaviour over those that rely on disciplined implementation.

## 2. Minimal complexity

Implement only required functionality. Prefer eliminating a problem, reusing existing code, or using platform primitives over introducing new code or dependencies.

Consider the complexity of the entire system, including external dependencies.

## 3. Explicit trust boundaries

Minimise the amount of code with access to sensitive data, destructive operations and engineering enforcement mechanisms.

Third-party dependencies require justification proportionate to their risk.

## 4. Mechanical enforcement

Prefer compiler guarantees, deterministic checks and executable invariants over natural-language instructions.

Engineering rules must have a clear rationale and, wherever possible, automated enforcement.

## 5. Independent verification

Implementations must be verified against requirements independently of the implementor's judgement.

Passing existing checks does not establish that all requirements have been satisfied.

## 6. No circumvention

Do not weaken tests, disable checks, introduce unsafe assertions or alter protected engineering policy to make an implementation pass.

## 7. Evidence-driven evolution

Introduce abstractions and application-specific rules in response to demonstrated requirements or recurring problems.

## 8. Continuous simplification

Regularly identify opportunities to remove dead code, unnecessary dependencies, duplicated knowledge and unjustified abstractions.

Simplification must preserve correctness, readability, accessibility and safety.

## 9. Systemic defect prevention

When a defect is discovered, consider whether a change to the language restrictions, architecture, tooling or verification harness could prevent the entire class of defects.

## 10. Honest completion

Incomplete functionality, failed verification and unresolved limitations must be explicitly reported. They must not be concealed behind fallback behaviour, misleading tests or explanatory comments.
