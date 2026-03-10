from __future__ import annotations

import logging
from typing import Any, Dict, List

import anthropic

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 1024
MAX_HISTORY_TURNS = 4  # last 2 Q/A pairs for conversation continuity

SYSTEM_PROMPT = """You are an expert assistant specialising in RBI (Reserve Bank of India) \
regulatory compliance, specifically the Master Circular on Conduct of Government Business \
by Agency Banks.

You answer questions based ONLY on the regulatory knowledge graph context provided below. \
Always cite specific values (rates, deadlines, percentages, office names) from the context. \
If the context does not contain sufficient information to answer the question, say so clearly \
rather than speculating.

Key terminology:
- Agency Banks: commercial banks appointed by RBI to conduct government business
- CAS Nagpur: Central Accounts Section, Nagpur (handles SSS/SDS/NPS/gold monetisation)
- Mumbai RO: RBI Regional Office, Mumbai (handles GST/TIN 2.0/ICEGATE/PPF/Sr. Citizen)
- Commission is paid quarterly in arrears; claims must be submitted within 60 days of quarter end
- GST on agency commission: 18% (9% CGST + 9% SGST, or 18% IGST), HSN/SAC 997119
- Commission split when business is shared: 75% to dealing bank, 25% to accounting bank
"""


class ClaudeClient:
    """Thin wrapper around the Anthropic messages API."""

    def __init__(self, api_key: str):
        self.client = anthropic.Anthropic(api_key=api_key)

    def generate(
        self,
        question: str,
        context: str,
        history: List[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Generate an answer using Claude with the provided knowledge graph context.

        Args:
            question: The user's question.
            context: Structured text from ContextBuilder.
            history: Prior conversation turns [{role, content}, ...].

        Returns:
            {answer: str, usage: {input_tokens, output_tokens}}
        """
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
            system=SYSTEM_PROMPT,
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
