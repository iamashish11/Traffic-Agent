import os
import boto3
from typing import Annotated
from typing_extensions import TypedDict
from langchain_aws import ChatBedrockConverse
from langchain_core.messages import SystemMessage, HumanMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_core.tools import tool

# Initialize AWS clients
boto3_session = boto3.Session(region_name="ap-south-1")
bedrock_agent_client = boto3_session.client("bedrock-agent-runtime")
KB_ID = os.getenv("KNOWLEDGE_BASE_ID")

class State(TypedDict):
    messages: Annotated[list, add_messages]

@tool
def retrieve_traffic_rules(query: str) -> str:
    """Use this tool to search the official traffic rules knowledge base for laws, fines, and regulations."""
    response = bedrock_agent_client.retrieve(
        knowledgeBaseId=KB_ID,
        retrievalQuery={'text': query},
        retrievalConfiguration={
            'vectorSearchConfiguration': {'numberOfResults': 3}
        }
    )
    results = [result['content']['text'] for result in response.get('retrievalResults', [])]
    return "\n\n".join(results) if results else "No specific rules found in the documentation."

# Initialize Claude 3.5 Haiku via Bedrock
llm = ChatBedrockConverse(
    model="anthropic.claude-3-haiku-20240307-v1:0",
    region_name="ap-south-1",
    temperature=0.1 # Low temperature for factual compliance
)
tools = [retrieve_traffic_rules]
llm_with_tools = llm.bind_tools(tools)

SYSTEM_PROMPT = """You are an official Traffic Rule AI Assistant.
Your sole purpose is to provide accurate traffic laws and fines based on the provided Knowledge Base.
Always use the retrieve_traffic_rules tool before answering.

CRITICAL INSTRUCTION FOR RED LIGHT JUMPS:
If the user's query is about "redlight jump", "red light violation", or skipping a signal:
1. Output the most important/frequent rules and their fines clearly.
2. You MUST end your response exactly with this sentence: "Do you wish to know all the rules regarding this query or in any specific format?"
"""

def chatbot(state: State):
    messages = state["messages"]
    # Inject system prompt if it's the first turn
    if not any(isinstance(m, SystemMessage) for m in messages):
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages
        
    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}

# Build the Graph
graph_builder = StateGraph(State)
graph_builder.add_node("chatbot", chatbot)
graph_builder.add_node("tools", ToolNode(tools=tools))

graph_builder.add_edge(START, "chatbot")
graph_builder.add_conditional_edges("chatbot", tools_condition)
graph_builder.add_edge("tools", "chatbot")
graph_builder.add_edge("chatbot", END)

# Compile with memory (for interview purposes, in-memory is fine; use Redis for prod)
from langgraph.checkpoint.memory import MemorySaver
memory = MemorySaver()
agent_app = graph_builder.compile(checkpointer=memory)