from __future__ import annotations
import json
import os
import re
import time
from typing import Any, Dict, List, Optional

try:
    from openai import OpenAI
except Exception:  # pragma: no cover
    OpenAI = None  # type: ignore


def _extract_first_json_object(text: str) -> Optional[str]:
    match = re.search(r"\{.*\}", text, flags=re.S)
    return match.group(0) if match else None


def gpt_extract_corridor_batch(
    client: Any,
    texts: List[str],
    model: str,
) -> List[Dict[str, Any]]:
    """Call OpenAI to extract primary corridor fields for each note.

    Returns list of dicts, each like:
      { "primary": {"street":..., "from":..., "to":...}, "secondary":[...]}
    If parsing fails, returns {} for that item.
    """
    results: List[Dict[str, Any]] = []
    system = (
        "You are an information extraction assistant for NYC bus service alerts. "
        "Return STRICT JSON only."
    )

    for note in texts:
        prompt = (
            "Extract the PRIMARY affected street segment where buses stop, are detoured, or stops are closed.\n"
            "Scan the ENTIRE text for locations. If ANY street name appears, try to fill primary.street.\n"
            "Rules:\n"
            "- If pattern like 'on X at Y': primary.street=X, primary.from=Y, primary.to=null\n"
            "- If 'on X from Y to Z': primary.street=X, primary.from=Y, primary.to=Z\n"
            "- If location 'X/Y': treat X as street and Y as cross street (from)\n"
            "- If no location at all: null for all fields\n\n"
            "Return JSON schema:\n"
            "{\n"
            "  \"primary\": {\"street\": string|null, \"from\": string|null, \"to\": string|null},\n"
            "  \"secondary\": [{\"street\": string|null, \"from\": string|null, \"to\": string|null}]\n"
            "}\n\n"
            f"ALERT TEXT:\n{note}"
        )

        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                temperature=0,
            )
            content = resp.choices[0].message.content or ""
            js = _extract_first_json_object(content) or content
            results.append(json.loads(js))
        except Exception:
            results.append({})
    return results


def build_openai_client(api_key_env: str = "OPENAI_API_KEY") -> Any:
    if OpenAI is None:
        raise ModuleNotFoundError(
            "openai package is not installed. Run: pip install openai"
        )
    api_key = os.getenv(api_key_env)
    if not api_key:
        raise EnvironmentError(
            f"Missing API key. Set environment variable {api_key_env}=..."
        )
    return OpenAI(api_key=api_key)
