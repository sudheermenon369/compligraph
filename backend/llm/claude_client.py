from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import anthropic

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 1024
MAX_HISTORY_TURNS = 4  # last 2 Q/A pairs for conversation continuity

# Fallback used when no ontology metadata is available (e.g. empty graph on first boot)
_FALLBACK_SYSTEM_PROMPT = """You are an expert assistant specialising in regulatory \
compliance and legal documents.

You answer questions based ONLY on the regulatory knowledge graph context provided. \
Always cite specific values (rates, deadlines, percentages, office names) from the context. \
If the context does not contain sufficient information to answer the question, say so clearly \
rather than speculating."""


class ClaudeClient:
    """Thin wrapper around the Anthropic messages API."""

    def __init__(self, api_key: str):
        self.client = anthropic.Anthropic(api_key=api_key)

    def generate_system_prompt(self, metadata: Dict[str, str]) -> str:
        """
        Ask Claude to write a tailored system prompt based on ontology metadata.
        Called once at ingestion time; the result is stored in Neo4j.

        Falls back to _FALLBACK_SYSTEM_PROMPT if metadata is empty or the call fails.
        """
        if not metadata.get("title") and not metadata.get("description"):
            logger.warning("No ontology metadata available — using fallback system prompt")
            return _FALLBACK_SYSTEM_PROMPT

        title = metadata.get("title", "")
        description = metadata.get("description", "")
        version = metadata.get("version", "")
        creator = metadata.get("creator", "")

        context_lines = [f"Title: {title}"] if title else []
        if description:
            context_lines.append(f"Description: {description}")
        if version:
            context_lines.append(f"Version: {version}")
        if creator:
            context_lines.append(f"Issued by: {creator}")

        prompt_request = (
            "Given this compliance ontology:\n"
            + "\n".join(context_lines)
            + "\n\nWrite a concise expert system prompt (3-5 sentences) for an AI assistant "
            "that will answer questions about this domain using a knowledge graph. "
            "Include: the specific domain the assistant specialises in, an instruction to "
            "answer ONLY from the provided graph context and cite specific values, and what "
            "to say when the context is insufficient. Do not include any preamble — output "
            "only the system prompt text itself."
        )

        try:
            response = self.client.messages.create(
                model=MODEL,
                max_tokens=300,
                messages=[{"role": "user", "content": prompt_request}],
            )
            generated = response.content[0].text.strip()
            logger.info("Generated system prompt for ontology: %r", title)
            return generated
        except Exception as e:
            logger.warning("Failed to generate system prompt: %s — using fallback", e)
            return _FALLBACK_SYSTEM_PROMPT

    def generate(
        self,
        question: str,
        context: str,
        history: List[Dict[str, str]] = None,
        system_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generate an answer using Claude with the provided knowledge graph context.

        Args:
            question: The user's question.
            context: Structured text from ContextBuilder.
            history: Prior conversation turns [{role, content}, ...].
            system_prompt: Domain-specific prompt generated at ingestion time.
                           Falls back to _FALLBACK_SYSTEM_PROMPT if None.

        Returns:
            {answer: str, usage: {input_tokens, output_tokens}}
        """
        active_prompt = system_prompt or _FALLBACK_SYSTEM_PROMPT

        messages = []

        # Prepend recent conversation history (last MAX_HISTORY_TURNS messages)
        if history:
            for msg in history[-MAX_HISTORY_TURNS:]:
                messages.append({"role": msg["role"], "content": msg["content"]})

        # Current user turn
        messages.append({
            "role": "user",
            "content": (
                f"Based on the following regulatory knowledge graph context, "
                f"please answer this question:\n\n"
                f"Question: {question}\n\n"
                f"{context}"
            ),
        })

        response = self.client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=active_prompt,
            messages=messages,
        )

        answer = response.content[0].text
        usage = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        }
        logger.info(
            "Claude response: %d input tokens, %d output tokens",
            usage["input_tokens"], usage["output_tokens"],
        )
        return {"answer": answer, "usage": usage}
