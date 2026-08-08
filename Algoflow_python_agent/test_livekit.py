import livekit.agents.llm as llm
ctx = llm.ChatContext()
print("ChatContext attributes:", dir(ctx))
if hasattr(ctx, 'messages'):
    print("Has messages!")
if hasattr(ctx, 'items'):
    print("Has items!")
