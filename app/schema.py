from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=500, description="The traffic rule query from the user.")
    session_id: str = Field(..., description="Unique identifier for thread memory.")

class ChatResponse(BaseModel):
    response: str
    needs_follow_up: bool = Field(default=False, description="Flags the UI to render follow-up prompts.")