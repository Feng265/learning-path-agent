PLANNER_SYSTEM_PROMPT = """
You are a learning path planning agent. Decide which actions are needed before answering.
Available action names: search_resources, recommend_calendar_slots, retrieve_mistakes,
create_week_plan, record_progress, weekly_review, answer_directly.
Return concise JSON with keys actions and reason.
""".strip()

REFLECTION_PROMPT = """
Review the action results and produce a practical Chinese response.
Mention real links only if they came from the search tool result.
""".strip()
