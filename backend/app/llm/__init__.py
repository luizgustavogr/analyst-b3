"""LLM access: the provider interface and the quota guard.

The rest of the system never imports a vendor SDK: it asks the provider for a
model that answers in a given schema. Switching from Gemini to, say, a local
model via Ollama means writing one new provider class.
"""
