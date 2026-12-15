"""AI generation of table and column descriptions via Anthropic Claude.

Columns are processed in batches of BATCH_SIZE. Batches that return invalid JSON
are automatically split in half and retried.
"""

import json
import logging
import re

import anthropic as _anthropic

import config

logger = logging.getLogger(__name__)

BATCH_SIZE = 15  # columns per API call — auto-halves on truncation

_DOMAIN_CONTEXT = """You are a data catalog documentation expert for a clickstream and
digital behavioral analytics team. The data captures how customers interact with digital
experiences across web and mobile applications, including page views, searches, clicks,
product interactions, add-to-cart actions, orders, sessions, and visits.

Tables follow a fact/dimension structure:
- Fact tables contain event-level or aggregated behavioral metrics.
- Dimension tables provide descriptive context such as page, component, scenario,
  channel, device platform, and application details."""

_COLUMN_SYSTEM_PROMPT = _DOMAIN_CONTEXT + """

Rules for generating column descriptions:
- Be concise and business-friendly. Target a data catalog audience, not engineers.
- Tailor each description to the table's grain (event-level, session-level, etc.).
- Explain what the column represents and how it is used.
- Classify the column type when evident: business identifier, surrogate key,
  timestamp, date, metric, flag (explain Y/N values), status, or technical audit field.
- For categorical columns, list known valid values when they can be inferred
  (e.g. WEB, MOBILE, RETAIL, PHARMACY).
- Do not make assumptions when the meaning cannot be confidently determined from
  the column name, table schema, or available metadata — write a neutral description
  or omit speculation.
- Never include PII field names or example values in descriptions.
- Do not reference internal system names or implementation details.
- Do not repeat the column name or data type in the description.
- Return valid JSON only. No markdown fences, no extra text.

Output format:
{
  "column_descriptions": {
    "<column_name>": "<description>",
    ...
  }
}"""

_TABLE_SYSTEM_PROMPT = _DOMAIN_CONTEXT + """

Rules for generating table documentation:
- Be concise and business-friendly. Target a data catalog audience, not engineers.
- Base your documentation only on the table name, schema context, and column metadata provided.
- Do not invent columns, relationships, or values not evident from the metadata.
- Do not add disclaimers, commentary, or any text outside the requested format.
- Return plain text only. No markdown fences, no JSON, no extra text before or after the sections."""


# ── Anthropic Claude generation ───────────────────────────────────────────

_ANTHROPIC_DEFAULT_MODEL = "claude-sonnet-4-6"


def _call_anthropic(api_key: str, full_name: str, columns: list[dict], model: str = _ANTHROPIC_DEFAULT_MODEL) -> dict[str, str]:
    """Single Anthropic API call for a batch of columns. Returns {col_name: description}."""
    col_lines = "\n".join(
        f"  - {c['name']} ({c['type']})"
        + (f": currently '{c['current_comment']}'" if c.get("current_comment") else "")
        for c in columns
    )
    user_msg = (
        f"Generate column descriptions for the table `{full_name}`.\n\n"
        f"Columns:\n{col_lines}\n\n"
        f"Return JSON with column_descriptions for every column listed above."
    )

    client = _anthropic.Anthropic(
        api_key=api_key,
        **({"base_url": config.ANTHROPIC_BASE_URL} if config.ANTHROPIC_BASE_URL else {}),
    )
    with client.messages.stream(
        model=model,
        max_tokens=4096,
        temperature=0.2,
        system=_COLUMN_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_msg}],
    ) as stream:
        content = stream.get_final_message().content[0].text.strip()

    if content.startswith("```"):
        content = re.sub(r'^```[a-z]*\n?', '', content)
        content = re.sub(r'\n?```$', '', content)

    try:
        parsed = json.loads(content)
        return parsed.get("column_descriptions", {})
    except json.JSONDecodeError as e:
        logger.error("Anthropic returned non-JSON for batch ending at %s: %s",
                     columns[-1]["name"], content[:300])
        raise _JSONParseError(
            f"Anthropic response was not valid JSON (batch ending at '{columns[-1]['name']}'): {e}"
        ) from e


class _JSONParseError(RuntimeError):
    """Raised when the model returns non-JSON — signals that splitting the batch may help."""


def _call_anthropic_resilient(api_key: str, full_name: str, columns: list[dict], model: str = _ANTHROPIC_DEFAULT_MODEL) -> dict[str, str]:
    """Call Anthropic for a batch; if JSON is truncated, split in half and retry."""
    try:
        return _call_anthropic(api_key, full_name, columns, model)
    except _JSONParseError:
        if len(columns) <= 1:
            raise
        mid = len(columns) // 2
        left = _call_anthropic_resilient(api_key, full_name, columns[:mid], model)
        right = _call_anthropic_resilient(api_key, full_name, columns[mid:], model)
        return {**left, **right}


def generate_table_description_anthropic(
    api_key: str,
    full_name: str,
    columns: list[dict],
    current_comment: str = "",
    model: str = _ANTHROPIC_DEFAULT_MODEL,
) -> str:
    """Generate structured table documentation via Anthropic Claude."""
    parts_ctx = full_name.split(".")
    schema_ctx = ".".join(parts_ctx[:-1]) if len(parts_ctx) > 1 else ""

    col_section = ""
    if columns:
        col_lines = "\n".join(
            f"  - {c['name']} ({c['type']})"
            + (f": currently '{c['current_comment']}'" if c.get("current_comment") else "")
            for c in columns[:50]
        )
        col_section = f"Columns available:\n{col_lines}\n\n"

    existing_section = f"Existing description: {current_comment}\n\n" if current_comment else ""

    columns_format_block = (
        "COLUMNS:\n\n"
        "- <column_name> (<data_type>): <plain-language description>\n"
        "(one line per column)\n\n"
    ) if columns else ""

    user_msg = (
        f"Write structured documentation for the Unity Catalog table `{full_name}`.\n\n"
        f"{col_section}"
        f"{existing_section}"
        f"When referencing related tables in JOIN KEYS, use schema-qualified names "
        f"(e.g. `{schema_ctx}.other_table`) where possible.\n\n"
        "Return the documentation in EXACTLY this format — no extra text, no markdown fences:\n\n"
        "<2–3 sentence plain language overview of what the table contains and its role in the data model>\n\n"
        "GRAIN: <what one row represents and the primary key>\n\n"
        "PURPOSE: <intended use cases and how this table fits into the broader data model>\n\n"
        "JOIN KEYS:\n\n"
        "- <table.column_name> → <schema.table.column_name> (<plain-language relationship label>)\n"
        "(one per line; write 'None identified from available metadata.' if no joins are evident)\n\n"
        f"{columns_format_block}"
        "EXAMPLE QUERY PATTERN:\n\n"
        "<Representative SQL snippet showing a typical way to use this table>"
    )

    client = _anthropic.Anthropic(
        api_key=api_key,
        **({"base_url": config.ANTHROPIC_BASE_URL} if config.ANTHROPIC_BASE_URL else {}),
    )
    with client.messages.stream(
        model=model,
        max_tokens=2000,
        temperature=0.2,
        system=_TABLE_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_msg}],
    ) as stream:
        return stream.get_final_message().content[0].text.strip()


def generate_column_descriptions_anthropic(
    api_key: str,
    full_name: str,
    columns: list[dict],
    model: str = _ANTHROPIC_DEFAULT_MODEL,
) -> dict[str, str]:
    """Generate descriptions for all columns via Anthropic, batching to stay within token limits."""
    results: dict[str, str] = {}
    batches = [columns[i:i + BATCH_SIZE] for i in range(0, len(columns), BATCH_SIZE)]
    for batch in batches:
        results.update(_call_anthropic_resilient(api_key, full_name, batch, model))
    return results
