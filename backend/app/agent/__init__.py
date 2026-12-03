"""Research agent (/agent): a LangGraph ReAct loop over our tools.

The LLM decides which tools to call, sees their results and repeats, at most
`agent_max_llm_calls` times; it answers by calling the `responder` tool, so the
final answer is structured and cites the ids of what the tools returned.
"""
