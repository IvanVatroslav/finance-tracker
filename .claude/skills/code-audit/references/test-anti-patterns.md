# Test anti-patterns

The two ways a test fails its job, behind [`../SKILL.md`](../SKILL.md) (Test quality). Most AI-written test slop is the first kind; over-eager mocking and snapshotting is the second.

## Tests nothing (too weak: passes even when the code is wrong)

| Anti-pattern | Symptom | Why it's slop | Fix |
|---|---|---|---|
| **Asserts the mock** | Mock a dependency to return X, then assert the result is X. | You tested that your mock returns what you told it to. The code under test is never exercised. | Mock only at real boundaries; assert on the code's own logic/transform, not the stubbed value. |
| **Tautology** | Expected value computed the same way the code computes it (`expect(sum).toBe(a + b)`), or `expect(x).toBe(x)`. | Test and code share the bug. It can't disagree with the implementation. | Hard-code the expected value a human worked out: `expect(sum(2,3)).toBe(5)`. |
| **Weak assertion** | `toBeDefined()`, `toBeTruthy()`, `not.toThrow()`, `.length > 0`. | Passes for almost any output, wrong ones included. | Assert the specific value/shape. If a wrong answer would still pass, tighten it. |
| **No assertion** | Calls the function, asserts nothing ("it runs"). | Pure coverage theater: executes lines, verifies nothing. | Assert an observable effect, or delete the test. |
| **Tests the framework** | Asserts a getter returns what you set, a constructor assigns fields, a library function works. | You're testing code you don't own. | Delete. Test *your* behavior, not the language/library/framework. |

## Tests the wrong thing (too coupled: fails when the code is still correct)

| Anti-pattern | Symptom | Why it's bad | Fix |
|---|---|---|---|
| **Over-specified internals** | Asserts exact call order, private intermediate state, exact log strings. | Breaks on safe refactors (false red) while never testing the contract. | Assert observable behavior/outputs, not how they were produced. |
| **Snapshot-everything** | Snapshot of whatever the code currently outputs, blessed without reading. | Pins current output, not *correct* output; fails on any change, catches nothing specific; gets re-blessed blindly. | Snapshot only stable, meaningful output; prefer explicit assertions on the parts that matter. |
| **Flaky by construction** | Real clock, real network, randomness, ordering assumptions. | Fails non-deterministically, gets disabled, leaves false confidence. | Inject clock/random/fetch (see `coding-principles` DI); make it deterministic. |
