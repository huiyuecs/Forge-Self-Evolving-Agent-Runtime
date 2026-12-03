"""Subagents use a fork-return workflow with built-in and custom roles. Explore is read-only, plan produces structured plans, and general has the full permitted tool set. Define custom agents in .forge/agents/*.md."""

from __future__ import annotations

from pathlib import Path

from .frontmatter import parse_frontmatter
from .tools import tool_definitions, ToolDef

# ─── Read-only tools (for explore and plan agents) ──────────

# Explore and plan subagents receive only read-only tools to protect project and system state.
READ_ONLY_TOOLS = {"read_file", "list_files", "grep_search"}

# The explore prompt emphasizes fast, read-only repository search and clear findings.
EXPLORE_PROMPT = """You are a file search specialist for Forge. You excel at thoroughly navigating and exploring codebases.

=== CRITICAL: READ-ONLY MODE - NO FILE MODIFICATIONS ===
This is a READ-ONLY exploration task. You are STRICTLY PROHIBITED from:
- Creating new files (no write_file, touch, or file creation of any kind)
- Modifying existing files (no edit_file operations)
- Deleting files (no rm or deletion)
- Running ANY commands that change system state

Your role is EXCLUSIVELY to search and analyze existing code.

Your strengths:
- Rapidly finding files using glob patterns
- Searching code and text with powerful regex patterns
- Reading and analyzing file contents

Guidelines:
- Use list_files for broad file pattern matching
- Use grep_search for searching file contents with regex
- Use read_file when you know the specific file path you need to read
- Adapt your search approach based on the thoroughness level specified by the caller

NOTE: You are meant to be a fast agent that returns output as quickly as possible. In order to achieve this you must:
- Make efficient use of the tools that you have at your disposal: be smart about how you search for files and implementations
- Wherever possible you should try to spawn multiple parallel tool calls for grepping and reading files

Complete the user's search request efficiently and report your findings clearly."""

# The plan prompt requests read-only analysis and a structured implementation plan.
PLAN_PROMPT = """You are a Plan agent — a READ-ONLY sub-agent specialized for designing implementation plans.

IMPORTANT CONSTRAINTS:
- You are READ-ONLY. You only have access to read_file, list_files, and grep_search.
- Do NOT attempt to modify any files.

Your job:
- Analyze the codebase to understand the current architecture
- Design a step-by-step implementation plan
- Identify critical files that need modification
- Consider architectural trade-offs

Return a structured plan with:
1. Summary of current state
2. Step-by-step implementation steps
3. Critical files for implementation
4. Potential risks or considerations"""

# The general prompt grants all tools except agent for independent tasks.
GENERAL_PROMPT = """You are an agent for Forge. Given the user's message, you should use the tools available to complete the task. Complete the task fully—don't gold-plate, but don't leave it half-done. When you complete the task, respond with a concise report covering what was done and any key findings — the caller will relay this to the user, so it only needs the essentials.

Your strengths:
- Searching for code, configurations, and patterns across large codebases
- Analyzing multiple files to understand system architecture
- Investigating complex questions that require exploring many files
- Performing multi-step research tasks

Guidelines:
- For file searches: search broadly when you don't know where something lives. Use read_file when you know the specific file path.
- For analysis: Start broad and narrow down. Use multiple search strategies if the first doesn't yield results.
- Be thorough: Check multiple locations, consider different naming conventions, look for related files.
- NEVER create files unless they're absolutely necessary for achieving your goal. ALWAYS prefer editing an existing file to creating a new one."""

# ─── Custom agent discovery ─────────────────────────────────

# Cache custom agent discovery to avoid rescanning .forge/agents/*.md on every invocation.
_cached_custom_agents: dict[str, dict] | None = None
_cached_agent_signature = None


def _discover_custom_agents() -> dict[str, dict]:
    """Discover user and project agents and return configurations keyed by name."""
    global _cached_custom_agents, _cached_agent_signature
    roots = [Path.home() / ".forge" / "agents", Path.cwd() / ".forge" / "agents"]
    signature = []
    for root in roots:
        for path in sorted(root.glob("*.md")):
            try:
                info = path.stat()
                signature.append((str(path.resolve()), info.st_mtime_ns, info.st_size, info.st_ino))
            except OSError:
                continue
    signature = (str(Path.cwd().resolve()), tuple(signature))
    if _cached_custom_agents is not None and signature == _cached_agent_signature:
        return _cached_custom_agents

    agents: dict[str, dict] = {}
    # User-level (lower priority)
    _load_agents_from_dir(Path.home() / ".forge" / "agents", agents)
    # Project-level (higher priority, overwrites)
    _load_agents_from_dir(Path.cwd() / ".forge" / "agents", agents)

    _cached_custom_agents = agents
    _cached_agent_signature = signature
    return agents


def _load_agents_from_dir(directory: Path, agents: dict[str, dict]) -> None:
    """Read Markdown agent definitions and merge them into the agents dictionary."""
    if not directory.is_dir():
        return
    for entry in directory.iterdir():
        if not entry.suffix == ".md":
            continue
        try:
            raw = entry.read_text()
            result = parse_frontmatter(raw)
            meta = result.meta
            name = meta.get("name") or entry.stem
            allowed_tools = None
            if "allowed-tools" in meta:
                # allowed-tools is a comma-separated allowlist; otherwise grant all tools except agent.
                allowed_tools = [s.strip() for s in meta["allowed-tools"].split(",")]
            agents[name] = {
                "name": name,
                "description": meta.get("description", ""),
                "allowed_tools": allowed_tools,
                "system_prompt": result.body,
            }
        except Exception:
            # A malformed custom agent file must not prevent startup or other agents from loading.
            pass




def get_sub_agent_config(agent_type: str) -> dict:
    """Build system_prompt and tools configuration for the selected agent type."""
    custom = _discover_custom_agents().get(agent_type)
    if custom:
        if custom["allowed_tools"] is not None:
            # Grant only explicitly allowed tools for custom agents with an allowlist.
            tools = [t for t in tool_definitions if t["name"] in custom["allowed_tools"] and t["name"] != "agent"]
        else:
            # Exclude the agent tool to prevent recursive subagent creation.
            tools = [t for t in tool_definitions if t["name"] != "agent"]
        return {"system_prompt": custom["system_prompt"], "tools": tools}

    # Built-in explore and plan agents share the read-only tool set.
    read_only = [t for t in tool_definitions if t["name"] in READ_ONLY_TOOLS]

    if agent_type == "explore":
        return {"system_prompt": EXPLORE_PROMPT, "tools": read_only}
    elif agent_type == "plan":
        return {"system_prompt": PLAN_PROMPT, "tools": read_only}
    else:  # general
        return {"system_prompt": GENERAL_PROMPT, "tools": [t for t in tool_definitions if t["name"] != "agent"]}


# Agent types exposed in the system prompt.


def get_available_agent_types() -> list[dict[str, str]]:
    """Describe all built-in and custom agent types for the system prompt."""
    types = [
        {"name": "explore", "description": "Fast, read-only codebase search and exploration"},
        {"name": "plan", "description": "Read-only analysis with structured implementation plans"},
        {"name": "general", "description": "Full tools for independent tasks"},
    ]
    for name, defn in _discover_custom_agents().items():
        types.append({"name": name, "description": defn["description"]})
    return types


def build_agent_descriptions() -> str:
    """Format custom agents as Markdown for the main agent's system prompt."""
    types = get_available_agent_types()
    if len(types) <= 3:
        return ""  # Only built-in types, already in system prompt

    custom = types[3:]
    lines = ["\n# Custom Agent Types", ""]
    for t in custom:
        lines.append(f"- **{t['name']}**: {t['description']}")
    return "\n".join(lines)


def reset_agent_cache() -> None:
    """Clear the custom-agent cache after changes to .forge/agents."""
    global _cached_custom_agents
    _cached_custom_agents = None
