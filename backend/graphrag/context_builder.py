from __future__ import annotations

import logging
from typing import Any, Dict, List, Set

logger = logging.getLogger(__name__)

# Properties to show prominently (ordered by importance)
KEY_PROPS = [
    "subject", "circularId", "circularRefNo", "dateIssued", "validFrom",
    "rateValue", "rateUnit", "rateCurrency", "gstRate", "splitRatio",
    "penalRateFormula", "submissionDeadlineDays", "maxPensionTransactionsPerYear",
    "institutionName", "officeType", "jurisdiction", "transactionMode",
]

# Properties to always skip in context
SKIP_PROPS = {
    "embedding", "textForEmbedding", "uri", "localName",
    "rdfsLabel", "rdfsComment",
}


def _format_props(props: Dict[str, Any], seed: bool = True) -> str:
    """Format node properties as a bullet list."""
    lines = []
    # Show key props first
    for key in KEY_PROPS:
        if key in props and props[key] not in (None, "", False):
            lines.append(f"   - {_humanize(key)}: {props[key]}")
    # Then remaining props (only for seed nodes)
    if seed:
        for key, val in props.items():
            if key in KEY_PROPS or key in SKIP_PROPS:
                continue
            if val not in (None, "", False):
                lines.append(f"   - {_humanize(key)}: {val}")
    return "\n".join(lines)


def _humanize(key: str) -> str:
    """camelCase → Title Case words."""
    import re
    return re.sub(r"([A-Z])", r" \1", key).strip().title()


def _rel_sentence(edge: Dict[str, str], nodes: Dict[str, Any]) -> str:
    """Render an edge as a natural-language sentence."""
    from_node = nodes.get(edge["from_uri"], {})
    to_node = nodes.get(edge["to_uri"], {})
    from_label = from_node.get("label") or edge["from_uri"].rsplit("#", 1)[-1]
    to_label = to_node.get("label") or edge["to_uri"].rsplit("#", 1)[-1]
    rel = edge["rel_type"].replace("_", " ").title()
    return f"• {from_label}  --[{rel}]-->  {to_label}"


class ContextBuilder:
    """
    Converts a subgraph dict into a structured text block for Claude.

    Priority rendering:
    - Seed nodes: full property set + rdfsComment
    - 1-hop neighbors: label + key properties only
    - 2-hop neighbors: label only
    - All edges: natural-language sentences
    """

    def build(self, subgraph: Dict[str, Any], query: str) -> str:
        nodes = subgraph["nodes"]      # {uri: node_dict}
        edges = subgraph["edges"]      # [{from_uri, rel_type, to_uri}]
        seed_uris: Set[str] = set(subgraph["seed_uris"])

        sections: List[str] = []
        sections.append("=== REGULATORY KNOWLEDGE GRAPH CONTEXT ===\n")
        sections.append(f"Query: {query}\n")

        # --- Entities section ---
        sections.append("[ENTITIES FOUND]\n")
        for i, (uri, node) in enumerate(nodes.items(), 1):
            is_seed = uri in seed_uris
            hop = node.get("hop", 0)
            score = node.get("score", 0)

            type_str = ", ".join(node.get("types", [])) or "Entity"
            label = node.get("label") or uri.rsplit("#", 1)[-1]
            comment = node.get("properties", {}).get("rdfsComment", "") or ""

            if is_seed or hop == 0:
                # Full detail for seed nodes
                score_note = f" [relevance: {score:.2f}]" if is_seed else ""
                sections.append(f"{i}. {type_str}: \"{label}\"{score_note}")
                if comment:
                    sections.append(f"   {comment}")
                prop_text = _format_props(node.get("properties", {}), seed=True)
                if prop_text:
                    sections.append(prop_text)
            elif hop == 1:
                # Key props only for 1-hop neighbors
                sections.append(f"{i}. {type_str}: \"{label}\"")
                prop_text = _format_props(node.get("properties", {}), seed=False)
                if prop_text:
                    sections.append(prop_text)
            else:
                # Label only for 2-hop
                sections.append(f"{i}. {type_str}: \"{label}\"")

        # --- Relationships section ---
        if edges:
            sections.append("\n[RELATIONSHIPS]\n")
            for edge in edges:
                sections.append(_rel_sentence(edge, nodes))

        # --- rdfsComment from seed nodes (regulatory rules) ---
        rule_texts = []
        for uri in seed_uris:
            node = nodes.get(uri, {})
            comment = node.get("properties", {}).get("rdfsComment", "")
            if comment and len(comment) > 20:
                label = node.get("label", "")
                rule_texts.append(f"• [{label}] {comment}")

        if rule_texts:
            sections.append("\n[REGULATORY RULES / DEFINITIONS]\n")
            sections.extend(rule_texts)

        context = "\n".join(sections)
        token_est = len(context.split()) * 1.3
        logger.info(
            "Context built: %d chars, ~%d tokens, %d nodes, %d edges",
            len(context), int(token_est), len(nodes), len(edges),
        )
        return context
