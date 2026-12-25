---
name: architecture-for-agents
description: "Architecture reviews, structural refactorings, or /improve-codebase-architecture, and code structure for agent-maintained codebases: module boundaries, feature layout, abstractions, validation, types, naming, Clean Code/hexagonal/DDD/SOLID verdicts, or agents missing cross-cutting files or copying bad patterns."
---

# Architecture for agents

An agent changes what code costs. Writing is nearly free. Reading is cheap but bounded: the context window is finite, and each session starts with no memory, like a newcomer. Verifying stays expensive unless a machine does it.

Agents fail in three typical ways. They miss what is far away: in the one study with data, they missed cross-cutting files in 44% of cases (one repo, 19 tasks). They take the shortest path that compiles. They copy the nearest pattern, good or bad.

**The test.** For each pattern, ask what cost it pays and what it buys. A pattern that paid writing cost to buy human reading comfort loses. A pattern that pays writing cost to buy a guarantee a machine checks wins.

## Verdicts

| Pattern | Verdict | Rule |
|---|---|---|
| DRY of knowledge | Keep. It matters more. | One fact or rule has one home. The agent does not know a copy exists. |
| DRY of shape | Drop. | Leave look-alike code duplicated unless the domain forces both to change together. |
| Tiny functions, many small classes (Clean Code) | Drop. | Inline a wrapper with one caller. Each hop is another file in context. |
| Deep modules | Keep. | A small interface over a lot of behavior. The caller learns the interface, not the implementation. |
| Layers by technical kind (controllers, services, repositories) | Drop. | Group by feature. |
| Hexagonal | Keep the idea. | Pure core, I/O and validation at the edges, which gives fast, deterministic tests. A port with one implementation and no fake is cost. |
| Strategic DDD | Keep. The most valuable row. | One term per concept, one meaning per bounded context. The language is the interface with the agent. |
| Tactical DDD | Keep only what guards an invariant. | An aggregate as a consistency boundary stays. A repository or factory that guards nothing goes. |
| Strong types, exhaustive matching, strict lint | Win. | The boilerplate is free now, and the compiler is an oracle. |

SOLID is uneven. Single responsibility and open-closed stay, because they limit how far a change spreads. The type checker watches substitution. Dependency inversion earns its place in two cases only: more than one real implementation today, or an I/O edge that a fake must replace so the change can be verified.

## One home per piece of knowledge

Knowledge is a decision of the domain: a fact, a rule, a constant, a format.

```python
STEEL_DENSITY = 7850  # kg/m3

def weight_for_takeoff(e):   return e.volume * STEEL_DENSITY * (1 + e.coating)
def weight_for_shipping(e):  return e.volume * STEEL_DENSITY + e.packing
```

The formulas once matched but change for different reasons. Merged into one `weight(e)`, the next takeoff change grows a conditional that breaks shipping. Ask: if this changes, must the other change by definition of the domain? If yes, give it one home. If they only coincide, leave the duplicate.

The same rule covers:

- **Hand-synced lists.** A new status means editing an enum, a switch and a dropdown. Derive the others from one list, or make the build fail when they disagree.
- **Parallel types.** When an OpenAPI spec, a migration or a protobuf owns a shape, derive the type from it.
- **Split ownership.** Give each piece of state one owner that writes it. Other modules read it or ask the owner.
- **Two ways to do one task.** The agent copies whichever it finds first. Keep one, and move the callers and delete the rest in the same change.

## Layers and state

A layer must hide a decision. Inline a wrapper with one caller, a method that forwards the same arguments to a method of the same shape, and an interface with one implementation and no test fake.

A module is too shallow when callers chain several of its methods to finish one operation. Move the work behind one call.

Make internals unreachable, so an outside import fails the build. Otherwise the agent imports them and they become interface.

To find where to deepen a module or where a seam goes, load the `codebase-design` skill.

Shrink the state a reader must hold: return values over mutation, locals over fields, fields over module state, module state over globals.

**Check:** can a reader answer "where does X come from?" and "what can change X?" from the open file and one hop away? If not, cut layers or state.

## Boundaries

A boundary is where data enters: CLI args, config, environment variables, HTTP payloads, database rows.

- At the boundary, parse raw input into domain types and return errors there.
- Inside, trust the types. No re-validation and no null checks deep in a call chain.
- A module's interface exposes domain types, never transport, storage or framework types.
- Business logic lives in pure functions with no framework imports. The shell around them stays thin.

## Model the domain in data

- A state machine or discriminated union instead of flags such as `is_paid` and `is_cancelled` that must stay in sync.
- A lookup table instead of an if/else chain that grows one branch per feature.
- A typed model instead of the same dict shape assumed in five files.
- Distinct types for semantic primitives: `UserId` and `OrderId` are both strings, but not interchangeable.

Match exhaustively, so a new variant fails the build everywhere it must be handled. An abstraction that removes no branch, duplicated rule or invalid state is cost.

## Group by feature

A layered app splits one change across `controllers/`, `services/`, `repositories/` and `dtos/`. The directory the agent misses is the bug. Grouped by feature, the change lives in `invoices/export/`.

- Put together what changes together.
- Group by the knowledge a module owns, not by execution order. Modules named `load`, `validate`, `transform` and `save` each repeat one representation and its rules.
- Move code to a shared place only when a second feature really uses it.

## One term per concept

The model calls a steel piece a "member", the analysis export calls it an "element", and the UI says "beam". An agent that greps for one word finds a third of the code. Name the concept once and use that name in the code, the docs and the prompts.

- The repo's glossary (such as `CONTEXT.md`) holds each term with the property that defines it.
- When one word means two things in two parts of the system, those are two bounded contexts. Each says which meaning it uses, and code that crosses between them translates on purpose.

## Caveats

- The evidence is thin. No benchmark varies code structure with the task fixed. Check these verdicts against interventions per change in real repos.
- Code stays legible to people. "For agents" means local and explicit, not unreadable.
- Performance (Muratori's argument against Clean Code) matters in hot loops, not in most code.
