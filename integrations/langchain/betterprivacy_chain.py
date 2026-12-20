"""Single-turn, synchronous LangChain text adapter."""
from langchain_core.runnables import RunnableLambda


def protected_chain(bp, model):
    def run(prompt: str) -> str:
        if not isinstance(prompt, str):
            raise TypeError("Only text prompts are supported")
        safe = bp.protect(prompt)
        try:
            response = model.invoke(safe.text)
            if getattr(response, "tool_calls", None) or not isinstance(response.content, str):
                raise ValueError("Expected a plain text reply")
            return safe.restore(response.content)
        finally:
            safe.close()

    return RunnableLambda(run)
