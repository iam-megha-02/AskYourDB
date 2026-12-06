"""Schema-constrained responses without tool calling, with bounded format retries."""
import json
import time

from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError

FORMAT_RETRIES = 2
OUTPUT_METHOD = "json_schema_strict"


def build_structured_model(llm, schema):
    definition = schema.model_json_schema()
    definition["additionalProperties"] = False
    model = llm.bind(response_format={
        "type": "json_schema",
        "json_schema": {"name": schema.__name__, "strict": True, "schema": definition},
    })

    def validate(message):
        # Strict local validation remains necessary even with provider constraints.
        return schema.model_validate(json.loads(message.content), strict=True)

    return model | RunnableLambda(validate)


def is_format_error(error):
    if isinstance(error, (json.JSONDecodeError, ValidationError)):
        return True
    body = getattr(error, "body", None)
    if isinstance(body, dict):
        detail = body.get("error", body)
        return isinstance(detail, dict) and detail.get("code") in {
            "tool_use_failed", "json_validate_failed",
        }
    return False


def invoke_structured(chain, inputs, *, attempts=None, max_retries=FORMAT_RETRIES):
    """Retry format errors only; authentication/configuration failures fail immediately."""
    for index in range(max_retries + 1):
        try:
            result = chain.invoke(inputs)
        except Exception as error:
            retryable = is_format_error(error)
            if attempts is not None:
                attempts.append({"status": "format_error" if retryable else "error",
                                 "error": str(error)})
            if not retryable or index == max_retries:
                raise
            time.sleep(0.5 * (index + 1))
        else:
            if attempts is not None:
                attempts.append({"status": "success"})
            return result
