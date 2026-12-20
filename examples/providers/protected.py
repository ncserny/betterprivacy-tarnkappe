"""Server-side examples. Pass configured provider clients and a model ID."""


def protected_reply(bp, prompt, generate):
    safe = bp.protect(prompt)
    try:
        reply = generate(safe.text)
        if not isinstance(reply, str) or not reply:
            raise ValueError("Expected a complete text response")
        return safe.restore(reply)
    finally:
        safe.close()


def openai_reply(bp, client, model, prompt):
    def generate(text):
        result = client.responses.create(model=model, input=text, store=False)
        if result.status != "completed":
            raise ValueError("Incomplete response")
        return result.output_text

    return protected_reply(bp, prompt, generate)


def anthropic_reply(bp, client, model, prompt):
    def generate(text):
        result = client.messages.create(model=model, max_tokens=1024,
                                        messages=[{"role": "user", "content": text}])
        if result.stop_reason != "end_turn" or any(b.type != "text" for b in result.content):
            raise ValueError("Expected a complete text response")
        return "".join(b.text for b in result.content)

    return protected_reply(bp, prompt, generate)
