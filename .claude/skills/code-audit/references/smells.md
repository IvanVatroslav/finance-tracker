# Smell tables

The full taxonomy behind [`../SKILL.md`](../SKILL.md) (Smell taxonomy). Each smell has exactly one tier. Long parameter list is Critical. A single boolean parameter is its own Moderate smell; booleans inside a long list are counted by that list. Module-level and global mutable state are one Serious smell.

## Critical smells (never allow to ship)

| Smell | Symptom | Detection heuristic | Fix |
|---|---|---|---|
| **Duplicate code** | Same logic exists in 2+ places, modulo trivial variation. | Grep for distinctive identifiers, literals, or shapes. Two functions with the same control flow and similar names are duplicates even if variable names differ. | Extract a shared function or pull the logic to a common layer. Exception: 2 unrelated config constants; inline duplication is fine when extraction adds more complexity than it removes. |
| **Dead code** | Unreferenced symbol, unreachable branch, commented-out block. | Search for references. Look for `if false`, early `return` followed by code, `// TODO` blocks dated >6 months. | Delete it. Version control remembers. Never "comment out, just in case." |
| **Long function** | Function does many things at different abstraction levels. | >50 lines is a yellow flag; >100 is red. Multiple distinct verbs in the body. Multiple unrelated arguments. Comment headers acting as section dividers ("// Step 2 ..."). | Extract sub-functions, each with one responsibility named after what it does. |
| **Long parameter list** | 4+ positional parameters, or parameters in an order that's hard to remember. | Count params. Booleans among them often mean a second function squeezed into one. | Introduce a parameter object, or split into two functions. |
| **Primitive obsession** | Bare primitives (`string`, `int`) where a domain value would carry meaning. | Same primitive appears in many signatures with the same name (`userId: string`, `currency: string`, `email: string`). Validation is repeated wherever the primitive is touched. | Define a domain type / newtype / branded type. Centralize validation at the type's boundary. |
| **Reinvented wheel** | Custom code re-implements a framework or stdlib feature. | Look for hand-rolled URL parsers, retry loops, deep-clone, debounce/throttle, date formatters. If the project uses a framework, ask: "does the framework already have this?" | Replace with the framework/stdlib equivalent. If you can't find one and it's non-trivial, note the search and the doc page you checked in the audit/PR text, not in an inline code comment that will age (see `verify-not-assume` pillar 2). |

## Serious smells (avoid unless justified)

| Smell | Symptom | Detection heuristic | Fix |
|---|---|---|---|
| **Feature envy** | Method on type A reads/writes type B's data far more than A's own. | Body of a method touches `other.x`, `other.y`, `other.z` while ignoring `this.*`. | Move the method to type B, or extract a free function. |
| **Data clumps** | The same 3+ fields travel together through many signatures. | Search for repeated parameter sequences: `(street, city, zip, country)` in multiple functions. | Define a struct/type and pass that. Often reveals a missing domain concept (`Address`). |
| **Middle man** | A type's methods almost all just delegate to one other type. | >70% of public methods are 1-line passthroughs. | Inline the delegation. Either expose the inner type directly, or pull the few non-trivial methods up. |
| **Improper names** | Names that are generic (`data`, `value`, `manager`, `handler`), abbreviated (`btn`, `usr`, `cfg`), or misleading (`getUser` that also mutates). | Read names cold. If a name could fit equally on 5 different things in the codebase, it's too generic. Any short form not in industry shorthand (`id`, `url`, `http`) is an abbreviation. | Rename to a specific, descriptive name. No `Utils` / `Helpers` / `Manager`: move functions to a module named after what they do (`dateFormatters`, `validators`). |
| **Comments explaining what** | Comments restate code. | `// increments counter` above `counter++`. Comments paraphrasing the function name. | Delete the comment; if the code wasn't clear without it, fix the names. Keep comments only for **why** non-obvious things are the way they are: workarounds, surprising perf choices, external constraints. |
| **Empty / swallowed catches** | `catch { }`, `catch(_) { return null }`, `.catch(() => null)`. | Grep for catch blocks; flag any whose body doesn't either rethrow, log, or set explicit error state. | Re-raise, propagate, or set a typed error: `coding-principles` (Fail loud) has the acceptable-handler patterns. |
| **Mutable module-level or global state** | Variables declared at module scope and mutated across calls (caches, counters, singletons of convenience); `process.env` mutated at runtime; global registries. | Look for `let`/`var` at top level outside config blocks, and anything that's mutable and visible everywhere. | Move state into a request/session scope, or behind a clearly-named cache with a TTL invariant; otherwise pass it explicitly (dependency injection). Config is validated at startup and treated as effectively immutable afterwards. `coding-principles` (State) has the full stance. |
| **Redundant dependency** | A dependency doing what the platform, runtime, or language already does. | For each dependency the code leans on, ask whether the platform ships the feature natively (a date library used only for formatting the runtime already does, an HTTP wrapper where the runtime has a built-in client). | Use the native feature and drop the dependency. Delete-list tag: `native:`. |
| **Scattered special case** | An ad-hoc conditional inserted into a flow it does not belong to: a one-off boolean, a nullable mode, a feature check in the middle of a busy function. | New `if` branches in code paths the feature does not own; the same discriminant tested in several unrelated places; a flag threaded through signatures to reach one branch. | Move the logic behind its own abstraction, state model or dispatch table so the existing flow stays straight. Often a `reframe:` finding: the branch disappears instead of moving (ADR 0096). |
| **Leaked layer** | Feature logic in a shared path, or a bespoke helper beside the canonical one; implementation detail showing through an API. | A general-purpose module gained a feature-specific branch; a new helper whose name or shape matches an existing utility elsewhere; a caller reaching into another layer's internals. | Move the logic to the package, service or module that owns the concept; reuse the canonical helper. |

## Moderate smells (case-by-case judgement)

| Smell | Symptom | Detection heuristic | Fix |
|---|---|---|---|
| **Large class/module** | One file owns too many responsibilities. | >500 lines, or >10 public methods that don't share a single coherent purpose. Past 1500 lines the contract wall refuses the push at the Pro stop (ADR 0096): a file crossing it in a diff is a finding before it is a refusal. | Split along responsibility lines. Often the data model is already two concepts pretending to be one. |
| **Speculative generality** | Abstractions with one and only one implementer, no second use case in sight. | Generic interfaces / type parameters used by exactly one consumer. `EnumStrategyFactory` for two cases. | Inline the abstraction back into the concrete code. Reintroduce when a second use case actually appears. |
| **Temporary field** | A field on a type is meaningful only in certain states / lifecycles. | Field is conditionally `null`/`undefined`. Multiple methods check "if X is set, then ...". | Extract a separate type for the state that needs the field, or use a sum/variant type. |
| **Message chains** | `a.b.c.d.e.f()`: traversing several objects to reach the value you want. | Look for chains of `.` access more than 3 deep on non-fluent APIs. | Add a delegate method on the closer object (`a.f()` that internally walks the chain), or restructure data. Fluent builders (`query.filter(...).limit(...).execute()`) are not this smell. |
| **Repeated type checks / switch on type** | `if (x.kind === 'A') ... else if (x.kind === 'B') ...` repeated in many places. | Search for the discriminant identifier. If the same switch appears 3+ times, it's a smell. | Polymorphic dispatch (methods on each variant), or a dispatch map keyed by the discriminant. |
| **Boolean parameter** | A function takes a `bool` whose two values trigger meaningfully different behavior. | Look for `(...args, true)` / `(...args, false)` call sites where you can't tell from the call what `true` means. | Split into two functions with descriptive names (`fetchUser` / `fetchUserIncludingDeleted`). |
| **Inconsistent style within a file/module** | Some functions are arrows, some declarations; some errors are thrown, some returned; some names use one casing, some another. | Eyeball comparison within a file. Linters catch some, design-level consistency they don't. | Pick one pattern (the dominant one if there is one) and convert the rest. Consistency is the design choice; the specific pattern matters less. In a diff audit, the new code matches the dominant pattern and the old code is not converted: it is out of scope. |

## Detection heuristics that work across audits

- **Grep for repeated literals and shapes.** Most duplication leaves a fingerprint.
- **Read names cold.** A name that could fit anywhere fits nowhere well.
- **Count parameters.** 4+ is a strong signal something is missing: usually a type, sometimes two functions pretending to be one.
- **Count abstraction layers.** Interface → abstract → concrete with one concrete is speculative generality.
- **Watch for boolean parameters.** Each one is a 50-50 chance the call site reads wrong.
- **Watch for `null` checks repeated on the same value across many functions.** Often a missing domain type that could enforce the invariant once.
- **Watch comments.** Each one is a tiny confession that the code didn't quite say what it meant.
