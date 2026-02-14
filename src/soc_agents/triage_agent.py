# In the name of GOD
import os
# os.environ.pop('http_proxy', None)
# os.environ.pop('https_proxy', None)
# os.environ.pop('all_proxy', None)
# os.environ.pop('HTTP_PROXY', None)
# os.environ.pop('HTTPS_PROXY', None)
# os.environ.pop('ALL_PROXY', None)
# os.environ.pop('no_proxy', None)
# os.environ.pop('NO_PROXY', None)

import json
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator, model_validator
from langchain_ollama import ChatOllama
from dotenv import load_dotenv, find_dotenv
from src.utils.prompt_loader import load_prompt

load_dotenv(find_dotenv())

ALERT_TYPES = {
    "authentication",
    "network",
    "process",
    "malware",
    "file",
    "api",
    "other",
}

# Structured Output Model
class Triage_Structure(BaseModel):
    """Structured output for TriageAgent decision."""
    needs_query: bool = Field(
        description="Whether this alert needs additional context from Elasticsearch."
    )
    reasoning: str = Field(
        description="Brief explanation of the decision"
    )
    alert_type: str = Field(
        description="Type of alert (e.g., 'authentication', 'malware', 'network')"
    )
    query_instruction: Optional[str] = Field(
        default=None,
        description=(
            "ONLY populated when needs_query is TRUE. "
            "A self-contained, natural-language investigation guide for the next AI Agent. "
            "CRITICAL: The next agent has ZERO access to the original alert. "
            "This field must contain ALL context it needs: exact values, index patterns, "
            "time windows, and step-by-step query logic. "
            "Structure MUST follow the 3-key format: Index → Time → Logic."
        ),
    )

    @field_validator("alert_type")
    @classmethod
    def validate_alert_type(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in ALERT_TYPES:
            return "other"
        return normalized

    @model_validator(mode="after")
    def validate_query_instruction(self) -> "Triage_Structure":
        if self.needs_query:
            if not self.query_instruction or not self.query_instruction.strip():
                raise ValueError("query_instruction is required when needs_query=true")
            self.query_instruction = self.query_instruction.strip()
        else:
            # Enforce a clean null field when no query is needed.
            self.query_instruction = None
        return self

# LLM with OllamaLLM
llm = ChatOllama(
    model="qwen2.5:32b-instruct",
    base_url=os.getenv("Amin_RAAY_API_BASE"),
    temperature=0.0,
    # num_predict=1024,
    # num_ctx=8192,
    # mirostat=0,
    # repeat_penalty=1.0,
    # format="json"
)

# TriageAgent
class TriageAgent:
    def __init__(self):
        self.llm = llm
        self.system_prompt = load_prompt("triage_agent_prompt.yaml")

    @staticmethod
    def _response_to_text(response: Any) -> str:
        """Convert LangChain response objects to plain text."""
        if isinstance(response, str):
            return response

        content = getattr(response, "content", response)
        if isinstance(content, str):
            return content

        if isinstance(content, list):
            chunks = []
            for item in content:
                if isinstance(item, str):
                    chunks.append(item)
                elif isinstance(item, dict):
                    text = item.get("text")
                    if isinstance(text, str):
                        chunks.append(text)
            return "".join(chunks).strip()

        return str(content)

    @staticmethod
    def _normalize_alert_input(alert_json: Any) -> str:
        """Normalize incoming alert text so the model sees valid JSON when possible."""
        if isinstance(alert_json, (dict, list)):
            return json.dumps(alert_json, indent=2, default=str)

        if not isinstance(alert_json, str):
            return str(alert_json)

        text = alert_json.strip()
        if not text:
            return "{}"

        try:
            parsed = json.loads(text)
            return json.dumps(parsed, indent=2, default=str)
        except json.JSONDecodeError:
            return text

    @staticmethod
    def _extract_first_json_object(text: str) -> Optional[str]:
        """Extract first valid JSON object candidate from free-form model text."""
        start = text.find("{")
        while start != -1:
            depth = 0
            in_string = False
            escape = False
            for idx in range(start, len(text)):
                char = text[idx]

                if in_string:
                    if escape:
                        escape = False
                    elif char == "\\":
                        escape = True
                    elif char == '"':
                        in_string = False
                    continue

                if char == '"':
                    in_string = True
                elif char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
                    if depth == 0:
                        return text[start : idx + 1]

            start = text.find("{", start + 1)

        return None

    @staticmethod
    def _normalize_output_keys(parsed: dict[str, Any]) -> dict[str, Any]:
        """Map common key variants from model output to expected schema keys."""
        normalized = dict(parsed)

        alias_map = {
            "needs_query": ["need_query", "needsquery", "requires_query", "require_query"],
            "reasoning": ["reason", "triage_reasoning", "explanation", "why"],
            "alert_type": ["type", "category", "alertcategory", "alertType"],
            "query_instruction": ["query", "instruction", "queryInstruction", "search_instruction"],
        }

        for target_key, aliases in alias_map.items():
            if target_key in normalized:
                continue
            for alias in aliases:
                if alias in normalized:
                    normalized[target_key] = normalized[alias]
                    break

        needs_query = normalized.get("needs_query")
        if isinstance(needs_query, str):
            low = needs_query.strip().lower()
            if low in {"true", "yes", "1"}:
                normalized["needs_query"] = True
            elif low in {"false", "no", "0"}:
                normalized["needs_query"] = False

        return normalized

    def _parse_llm_output(self, response_text: str) -> Triage_Structure:
        candidates = [response_text.strip()]

        if "```json" in response_text:
            code_block = response_text.split("```json", 1)[1].split("```", 1)[0].strip()
            candidates.insert(0, code_block)
        elif "```" in response_text:
            code_block = response_text.split("```", 1)[1].split("```", 1)[0].strip()
            candidates.insert(0, code_block)

        first_json = self._extract_first_json_object(response_text)
        if first_json:
            candidates.append(first_json)

        parse_error = None
        parsed_obj = None
        for candidate in candidates:
            if not candidate:
                continue
            try:
                parsed_obj = json.loads(candidate)
                break
            except json.JSONDecodeError as exc:
                parse_error = exc

        if parsed_obj is None:
            raise ValueError(f"Model output is not valid JSON: {parse_error}") from parse_error

        if isinstance(parsed_obj, list) and parsed_obj and isinstance(parsed_obj[0], dict):
            parsed_obj = parsed_obj[0]

        if not isinstance(parsed_obj, dict):
            raise ValueError(f"Expected JSON object, got {type(parsed_obj).__name__}")

        # Some models wrap the answer under an intermediate key.
        for wrapper_key in ("triage", "result", "output", "data"):
            nested = parsed_obj.get(wrapper_key)
            if isinstance(nested, dict):
                parsed_obj = nested
                break

        normalized = self._normalize_output_keys(parsed_obj)
        return Triage_Structure(**normalized)

    def _build_prompt(self, alert_json: str) -> str:
        schema = Triage_Structure.model_json_schema()
        return f"""{self.system_prompt}

You MUST return ONLY one JSON object that matches this schema exactly:
{json.dumps(schema, indent=2)}

Do NOT echo the alert.
Do NOT output extra keys.
Do NOT add markdown.

Alert to analyze:
{alert_json}

Return JSON only."""

    def triage(
        self,
        alert_json: str,
        callbacks: Optional[Any] = None,
    ) -> Triage_Structure:
        """Analyze alert and decide if Elasticsearch query is needed."""
        normalized_alert = self._normalize_alert_input(alert_json)
        full_prompt = self._build_prompt(normalized_alert)
        invoke_config = {"callbacks": callbacks} if callbacks is not None else None

        if invoke_config:
            response = self.llm.invoke(full_prompt, config=invoke_config)
        else:
            response = self.llm.invoke(full_prompt)
        response_text = self._response_to_text(response)

        try:
            return self._parse_llm_output(response_text)
        except Exception as first_error:
            # One repair attempt with tighter instruction.
            repair_prompt = (
                f"{full_prompt}\n\n"
                "Your previous reply was invalid because required keys were missing.\n"
                "Return ONLY this JSON object shape with exactly these keys:\n"
                '{"needs_query": true|false, "reasoning": "...", "alert_type": "authentication|network|process|malware|file|api|other", "query_instruction": "..." or null}'
            )
            if invoke_config:
                retry_response = self.llm.invoke(repair_prompt, config=invoke_config)
            else:
                retry_response = self.llm.invoke(repair_prompt)
            retry_text = self._response_to_text(retry_response)

            try:
                return self._parse_llm_output(retry_text)
            except Exception as second_error:
                # Fail open so the pipeline can still generate a report.
                short_reason = (
                    "Triage fallback: model did not return the required JSON schema "
                    f"({type(first_error).__name__}, {type(second_error).__name__})."
                )
                return Triage_Structure(
                    needs_query=False,
                    reasoning=short_reason,
                    alert_type="other",
                    query_instruction=None,
                )
