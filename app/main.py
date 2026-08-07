from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from schema import ChatRequest, ChatResponse
from agent import agent_app
from langchain_core.messages import HumanMessage

app = FastAPI(title="Traffic Rules Agentic API", version="1.0.0")

# Security: Configure CORS for web and mobile clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Restrict this to your frontend domain in production
    allow_methods=["POST"],
    allow_headers=["*"],
)

@app.get("/")
async def health_check():
    """
    AWS Application Load Balancer health check endpoint.
    """
    return {"status": "healthy", "service": "Traffic Rules Agentic API"}

@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    try:
        config = {"configurable": {"thread_id": request.session_id}}
        
        # Stream the graph execution to get the final state
        events = agent_app.stream(
            {"messages": [HumanMessage(content=request.query)]},
            config,
            stream_mode="values"
        )
        
        final_message = None
        for event in events:
            final_message = event["messages"][-1]
            
        response_text = final_message.content
        
        # Logic to flag the UI for follow-ups
        needs_follow_up = "Do you wish to know all the rules" in response_text
            
        return ChatResponse(
            response=response_text,
            needs_follow_up=needs_follow_up
        )
        
    except Exception as e:
        # Production Grade: Never expose raw stack traces to the client
        raise HTTPException(status_code=500, detail="Internal processing error occurred.")