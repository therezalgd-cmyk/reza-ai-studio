import litellm
from typing import Annotated, TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_litellm import ChatLiteLLM
from langchain_core.messages import SystemMessage, HumanMessage
from app.agent_engine.tools import ALL_TOOLS

# যেকোনো মডেলের আনসাপোর্টেড প্যারামিটার অটোমেটিক ইগনোর করবে
litellm.drop_params = True

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]

def build_custom_agent(model_name: str, system_prompt: str, enabled_tools: list = ALL_TOOLS):
    """ডাইনামিকভাবে যেকোনো এজেন্ট তৈরি করার ফাংশন"""
    
    llm = ChatLiteLLM(model=model_name)
    llm_with_tools = llm.bind_tools(enabled_tools)

    def agent_node(state: AgentState):
        messages = [SystemMessage(content=system_prompt)] + state["messages"]
        response = llm_with_tools.invoke(messages)
        return {"messages": [response]}

    workflow = StateGraph(AgentState)
    workflow.add_node("agent", agent_node)
    workflow.add_node("tools", ToolNode(enabled_tools))

    workflow.add_edge(START, "agent")
    workflow.add_conditional_edges("agent", tools_condition)
    workflow.add_edge("tools", "agent")

    return workflow.compile()
def run_custom_agent(model_name: str, system_prompt: str, user_prompt: str) -> str:
    agent = build_custom_agent(model_name=model_name, system_prompt=system_prompt)
    result = agent.invoke({"messages": [HumanMessage(content=user_prompt)]})
    return result["messages"][-1].content
