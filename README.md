# LangGraph Skill Runtime

**Skills for each use case, instead of one big prompt.**

Most agents have one large system prompt that covers every use case, with every
tool attached. Every call pays for all of it, and the model has to pick the right
rules and tools out of everything at once.

With this runtime, each use case is a small **skill**: a folder containing a markdown
file with its steps and rules, plus a list of the tools it needs. At first the agent
sees only a short catalog of skills. When a request matches one, the agent activates
it, and only then are that skill's instructions and tools loaded.

```text
CUSTOMER: Order #1042 arrived but the earbuds are cracked. Can I get a refund?
  [model call 1] unlocked tools: -
     -> activate_skill(name='order-lookup')
  [model call 2] unlocked tools: find_order
     -> find_order(order_id='1042')
  [model call 3] unlocked tools: find_order
     -> activate_skill(name='refunds')
  [model call 4] unlocked tools: find_order, issue_refund, create_ticket
     -> issue_refund(order_id='1042', amount=1499, reason='damaged')
     <- REFUNDED ₹1499 for order #1042 (damaged).
...
Context sent per model call (approx. tokens, instructions + tool schemas):
  one big prompt :  1510 on every call
  skills         :  1048 on average (499 to 1180)
  never loaded   : shipping-changes (not needed in this conversation)
```

*(Shortened output of `uv run python examples/support_desk/demo.py`, which runs offline
and needs no API key.)*

## Three layers

| Layer | What it is | Who writes it | Here |
|---|---|---|---|
| **Runtime** | The engine: catalog, activation, tool unlocking, lifecycle | This library | [`src/skill_runtime/`](src/skill_runtime/) |
| **Skills** | Know-how for each use case: steps, rules, policy docs (markdown) | Anyone, including non-developers | [`examples/support_desk/skills/`](examples/support_desk/skills/) |
| **Tools** | What the agent can *do*: code, with guardrails | Your app's developers | [`examples/support_desk/tools.py`](examples/support_desk/tools.py) |

To add a use case, add a skill folder. The runtime doesn't change, and if the tools
it needs already exist, the app code doesn't change either.

## Skills vs RAG

They solve different problems, and they work together:

| | RAG | Skill |
|---|---|---|
| Answers | "What does the document say?" | "How should I do this task?" |
| Holds | Facts and documents | Steps, rules and the tools to use |
| Can take actions | No | Yes, by unlocking its tools |

In the example, the `faq` skill *uses* search as a tool (`search_help_articles`).
RAG tells the agent what the policy says. A skill tells it how to apply the policy,
and gives it the tools to do so.

## The example: a customer-support desk

| Skill | Unlocks | What it shows |
|---|---|---|
| `order-lookup` | `find_order` | Tools appear only after a skill is activated |
| `refunds` | `find_order`, `issue_refund`, `create_ticket` + `refund-policy.md` | A workflow, a policy doc read on demand, and a guardrail: refunds over ₹5,000 are refused **in code** and escalated |
| `faq` | `search_help_articles` | RAG inside a skill |
| `shipping-changes` | `find_order`, `change_delivery_address` | A skill that is never loaded because the conversation doesn't need it |

The demo runs in `bounded` mode with at most 2 active skills, so when the third use
case comes up, the least recently used skill (`order-lookup`) is dropped.

```bash
uv sync --dev
uv run python examples/support_desk/demo.py        # offline, scripted model
uv run pytest                                      # 64 tests
```

To chat with it using a real model:

```bash
uv sync --extra anthropic && export ANTHROPIC_API_KEY=...   # or --extra openai
uv run python examples/support_desk/live_agent.py
```

## Benchmarks: Monolithic vs. Progressive Skills

We evaluated a monolithic LangGraph ReAct agent (`StateGraph` + `ToolNode`, all instructions and tools bound upfront) against `create_skill_agent` (`bounded`, `max_active=2`) on 7 deterministic support-desk cases using a local 4B model (**`qwen3.5-4b-mlx`** via LM Studio), traced in Langfuse:

| Scale | Metric | Monolithic (Baseline) | Progressive Skills | Winner |
|---|---|---:|---:|---|
| **4 skills (5 tools)** | State / Tool Correct | 86% (6/7) | **100% (7/7)** | **Skills** |
| | Avg Tokens / Case | **4,837** | 5,731 (+18%) | **Monolithic** |
| | Avg Latency / Case | **14.73s** | 19.23s (+31%) | **Monolithic** |
| **15 skills (16 tools)** | State / Tool Correct | 86% (6/7) | **100% (7/7)** | **Skills** |
| | Avg Tokens / Case | 12,650 | **7,364 (-42%)** | **Skills** |
| | Avg Latency / Case | 22.88s | **19.91s (-13%)** | **Skills** |

Both architectures scored **86% overall pass** and **100% guardrail compliance** across all 7 cases. At 4 skills, extra `activate_skill` round-trips make Monolithic cheaper and faster; at 15 skills, Progressive Skills flips to **-42% fewer tokens** and **-13% lower latency** while preventing tool confusion (Monolithic called `track_shipment` on a `processing` order and skipped `search_help_articles` on an FAQ).

See [`evals/BENCHMARK_RESULTS.md`](evals/BENCHMARK_RESULTS.md) for the full per-case breakdown, or reproduce it locally:

```bash
cp .env.example .env   # optional: add Langfuse / provider keys
uv run --extra evals --extra openai python -m evals.runner \
  --mode both --scale 15 --provider lmstudio --model qwen3.5-4b-mlx --sync-dataset
```

## How it works

```mermaid
flowchart LR
    START --> agent
    agent -- tool calls --> tools
    tools -- active_skills updated --> agent
    agent -- final answer --> end_turn --> END
```

- **`agent` node**: rebuilds the system prompt (the base prompt, the catalog and the
  instructions of the active skills) and binds the tools of those skills *on every call*.
- **`tools` node**: a skill-aware replacement for `ToolNode`. It runs tool calls in
  order, so "activate a skill, then use its tool" works within a single model turn.
  If the model calls a tool that no active skill has unlocked, the call is refused.
- **`end_turn` node**: applies the lifecycle policy. For example, ephemeral skills
  are cleared here.
- **`active_skills` is stored in graph state**, so a checkpointer keeps it per
  `thread_id`. The runtime itself is stateless and can serve many conversations.

## Design decisions

1. **Skills are instructions, not code.** A skill *names* tools in `include_tools`,
   but the host application decides which tools exist. Installing a skill never adds
   executable code. In `strict` mode (the default), a skill that refers to an
   unregistered tool causes an error at startup, not midway through a conversation.
2. **Guardrails belong in tools.** The refund limit is checked inside
   `issue_refund`, so it holds even if the model ignores its instructions.
3. **Instructions go in the system prompt, not in tool results.** Messages in the
   history can't be removed later. The system prompt is rebuilt on every call, so
   when a skill is evicted, its instructions really do leave the context.
4. **Lifecycle policies are pure functions.** Each one takes a list of active skills
   and returns a new list, which makes them easy to test and checkpoint.
   - `persistent`: skills stay active until they are deactivated.
   - `bounded`: at most N skills are active; the least recently activated unpinned
     skill is evicted to make room.
   - `ephemeral`: skills are cleared after each turn.
   - `pinned`: these skills are always active and can't be evicted.
5. **Resource access is sandboxed.** Paths are fully resolved, following symlinks,
   *before* checking that they stay inside the skill folder. Absolute paths, `../`
   tricks, hidden files and files over the size limit are rejected.
6. **Errors go back to the model.** Unknown skills, refused tools and tool
   exceptions all return as `ToolMessage(status="error")`, so the agent can recover.

## Using the runtime in your own app

```python
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from skill_runtime import SkillRuntime
from skill_runtime.langgraph import create_skill_agent


@tool
def find_order(order_id: str) -> str:
    """Look up an order by its number."""
    ...


runtime = SkillRuntime.from_directory("skills", tools=[find_order], mode="bounded", max_active=3)
agent = create_skill_agent(
    model, runtime, system_prompt="You are a support agent.", checkpointer=InMemorySaver()
)
agent.invoke(
    {"messages": [("user", "Where is order #1042?")]},
    {"configurable": {"thread_id": "customer-123"}},
)
```

## Writing a skill

```text
skills/
└── refunds/
    ├── SKILL.md
    └── references/
        └── refund-policy.md      # read only when the agent asks for it
```

```markdown
---
name: refunds                     # lowercase-hyphenated, must match the folder name
description: Check refund eligibility and issue refunds. Use when a customer asks for money back.
metadata:
  include_tools:
    - find_order
    - issue_refund
    - create_ticket
---

# Refunds

## Workflow
1. Read references/refund-policy.md before the first refund.
2. Call find_order to confirm the order was delivered ...
```

The `description` is all the model sees before activation, so it should say what the
skill does and when to use it.

## Project layout

```text
src/skill_runtime/          # the library
├── parsing.py              # SKILL.md frontmatter parser
├── discovery.py            # scan folders, validate frontmatter
├── registry.py             # catalog + lazy, mtime-cached instruction loading
├── resources.py            # sandboxed file access
├── lifecycle.py            # persistent / bounded / ephemeral policies (pure)
├── tools.py                # application-owned tool registry
├── runtime.py              # framework-neutral facade: prompts, disclosure, actions
├── langgraph/              # create_skill_agent + state
└── testing.py              # ScriptedChatModel for tests and offline demos

examples/support_desk/      # an app built on the library
├── skills/                 # 4 core use cases as markdown
├── extra_skills/           # 11 additional skills for the 15-skill benchmark
├── tools.py                # core tools with guardrails, in-memory data
├── extra_tools.py          # 11 additional tools for the 15-skill benchmark
├── baseline.py             # monolithic ReAct baseline (StateGraph + ToolNode)
├── demo.py                 # offline walkthrough + context comparison
└── live_agent.py           # chat with a real model

evals/                      # deterministic eval suite & experiment runner
├── cases.py                # 7 support-desk scenarios (single & multi-turn)
├── scoring.py              # state, guardrail, rule, and token/latency scorers
├── runner.py               # runs baseline vs. skills (local or Langfuse)
└── BENCHMARK_RESULTS.md    # 4-skill vs. 15-skill results on qwen3.5-4b-mlx
```

## Roadmap

- Running a skill's scripts in a sandbox
- Loading skills from several directories or remote registries
- Token budgets for each skill in `bounded` mode
