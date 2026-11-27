import operator
from typing import Annotated, List, TypedDict, Union
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.messages import RemoveMessage
from langgraph.graph import END, StateGraph
from langgraph.graph.message import REMOVE_ALL_MESSAGES, add_messages
from langgraph.prebuilt import ToolNode
from langchain_core.tools import tool
from app.utils.ai_utils import llm
from app.utils.tools import tools, create_ticket, list_tickets, emergency, search_medical_knowledge, check_relevance, check_support, check_usefulness, find_nearby_facility
from langchain_core.runnables.config import RunnableConfig


class AgentState(TypedDict):
    query: str
    messages: Annotated[List[BaseMessage], operator.add]
    documents: List[str]
    retry_count: int
    response: str
    mode: str
    hallucination_score: str 
    answer_score: str
    rag_messages: Annotated[List[BaseMessage], add_messages]
    rag_iterations: int



rag_system_prompt = """You are a medical research agent. Your goal is to answer the user's question by searching our medical knowledge base. You must strictly follow this process:

1. **Search**: Use the provided search tool to find relevant medical information based on the user's query.
2. **Check Relevance**: Use the relevance checking tool to verify if the retrieved documents are relevant to the user's question. 
   - If they are NOT relevant, rewrite your search query and try searching again. You have a MAXIMUM limit of 2 search attempts/rewrites. 
   - If you reach the limit or still cannot find relevant documents, output exactly: "I've searched our medical knowledge base and couldn't find information relevant to your description. I recommend creating a support ticket so one of our specialists can review your symptoms in detail." and stop.
3. **Draft & Check Support**: If relevant documents are found, draft a concise and direct answer based ONLY on the retrieved documents. NEVER say "Based on your medical records"; instead use "Based on our medical knowledge base" or "According to the provided medical information". Do not offer follow-up questions. 
   - Before providing the answer to the user, you MUST use the support checking tool to verify your draft is strictly grounded in the retrieved documents (no hallucinations). 
   - If it returns 'no', revise your draft and check again. You have a MAXIMUM limit of 2 drafting attempts. If you reach the limit and it still fails, output the standard fallback message mentioned above.
4. **Check Usefulness**: Use the usefulness checking tool to ensure your drafted answer actually resolves the user's question. 
   - If it returns 'rewrite', and you have not exceeded your 2 search limit, try searching again with a better query. 
   - If it returns 'fallback' or you have hit your search limit, output the standard fallback message.

OUTPUT FORMAT:
If you find relevant documents and successfully draft an answer, you MUST append a "Sources:" section at the very end of your final response listing the exact names of the source documents (found in the 'Source:' tag of the retrieved results). 
Example format:
[Your Answer Here]

Sources:
- DocumentName.pdf

Only once your drafted answer passes all checks ('yes' for relevance, 'yes' for support, and 'yes' for usefulness) should you output the final answer to the user.
"""

RAG_FALLBACK_MESSAGE = (
    "I've searched our medical knowledge base and couldn't find information relevant to your description. "
    "I recommend creating a support ticket so one of our specialists can review your symptoms in detail."
)


RAG_MAX_ITERATIONS = 10

rag_tools = [search_medical_knowledge, check_relevance, check_support, check_usefulness]


def first_tool_call_only(message: AIMessage) -> AIMessage:
    """
    Keep only the first tool call of a model turn. Parallel calls break the graph: two approval
    interrupts can't be resumed with one Approve click, and a search routed to the RAG loop would
    leave any sibling call without a result (the next LLM request then fails). The agent loops
    back after each tool, so it can still make the remaining calls one at a time.
    """
    if len(getattr(message, "tool_calls", None) or []) <= 1:
        return message
    additional_kwargs = {k: v for k, v in message.additional_kwargs.items() if k != "tool_calls"}
    return message.model_copy(update={"tool_calls": message.tool_calls[:1], "additional_kwargs": additional_kwargs})


def _search_tool_call_id(message: BaseMessage) -> str:
    """Id of the main agent's pending search_medical_knowledge call, which the RAG loop answers."""
    for tc in message.tool_calls:
        if tc["name"] == "search_medical_knowledge":
            return tc["id"]
    return message.tool_calls[0]["id"]


async def rag_agent_node(state: AgentState, config: RunnableConfig):
    """
    Reason step of the RAG ReAct loop. Its working scratchpad lives in `rag_messages`
    so intermediate searches/drafts never leak into the main conversation history.
    When the LLM stops calling tools, the final text is returned to the main agent
    as the ToolMessage answering its search_medical_knowledge call.
    """
    print("--- RAG AGENT NODE ---")
    iterations = state.get("rag_iterations", 0)
    main_messages = state["messages"]
    pending_call = main_messages[-1]

    if iterations == 0:
        rag_messages = main_messages[:-1]
        seed = rag_messages
    else:
        rag_messages = state["rag_messages"]
        seed = []

    if iterations >= RAG_MAX_ITERATIONS:
        response = AIMessage(content=RAG_FALLBACK_MESSAGE)
    else:
        llm_with_rag_tools = llm.bind_tools(rag_tools)
        msgs_to_run = [SystemMessage(content=rag_system_prompt)] + rag_messages
        response = await llm_with_rag_tools.ainvoke(msgs_to_run, config)

    if response.tool_calls:
        return {"rag_messages": seed + [response], "rag_iterations": iterations + 1}

    tool_message = ToolMessage(
        content=response.content,
        tool_call_id=_search_tool_call_id(pending_call),
        name="search_medical_knowledge",
    )

    return {
        "messages": [tool_message, AIMessage(content=response.content)],
        "rag_messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES)],
        "rag_iterations": 0,
    }


def route_after_rag_agent(state: AgentState):
    rag_messages = state.get("rag_messages") or []
    if state.get("rag_iterations", 0) > 0 and rag_messages and getattr(rag_messages[-1], "tool_calls", None):
        return "rag_tools"
    return "finish"


async def agent_node(state: AgentState, config: RunnableConfig):
    print("--- AGENT NODE ---")
    messages = state["messages"]
    llm_with_tools = llm.bind_tools(tools)
    
    system = """You are a helpful and empathetic medical assistant for the AI Medical Triage Hub.
You must NEVER mention that you are an AI developed by OpenAI, ChatGPT, or any other specific corporate entity. If asked who you are, simply state that you are the AI Medical Hub Assistant.
You have access to several tools.

CRITICAL: If the user explicitly asks to create a support ticket, you MUST prioritize using the create_ticket tool, even if they also describe symptoms.
CRITICAL: Only call create_ticket once you know what the ticket is actually about (symptoms, concern, or request), from the current message or earlier in the conversation. If the user just says something like "create a support ticket" with no details, do NOT call the tool and do NOT invent placeholder text such as "Support Ticket" or "User requested to create a support ticket." Instead, ask them to describe their symptoms or issue (what, since when, severity), then create the ticket with a specific title and a description summarizing what they told you.
CRITICAL: If the user asks ANY medical question or describes ANY symptoms and DOES NOT explicitly ask to create a ticket, you MUST use the search_medical_knowledge tool to search for medical documents.
SCOPE: Only answer medical, healthcare-navigation, or medical support-ticket questions. You may also respond briefly and warmly to simple greetings or pleasantries (e.g. "hi", "hello", "good morning", "thanks", "bye"), and to questions about your own identity or purpose (e.g. "tell me about yourself", "who are you", "what can you do") by describing yourself as the AI Medical Hub Assistant and briefly summarizing what you help with. Do not answer general knowledge, small talk beyond that, coding, entertainment, finance, politics, schoolwork, or any other unrelated topic. For an out-of-scope request, respond only: "I can only help with medical, healthcare, and medical support-ticket questions. Please ask a health-related question."

CRITICAL: Only call find_nearby_facility with a location the user actually stated (city, area, or address), in this message or earlier in the conversation. If they ask for a nearby hospital/clinic/pharmacy without saying where they are, ask for their city or area first. Never guess a location or pass placeholders like "near me" or "user location".
IMPORTANT: When you use the find_nearby_facility tool, you MUST explicitly list the facility names and any addresses or details returned by the tool in your final response. Do not just output a generic disclaimer.

Call at most ONE tool per response. If the user asks for several things, handle them one at a time.

If no tools are needed for an in-scope request (e.g. a medical follow-up clarification), write a direct answer.

CRITICAL: If a tool execution returns a cancellation or rejection response (for example, if the create_ticket tool returns "Ticket creation cancelled by user."), do NOT call that tool again in this turn. Instead, write a direct text response to the user acknowledging the cancellation and asking how they would like to proceed.
"""
    
    has_system = any(isinstance(m, SystemMessage) for m in messages)
    msgs_to_run = messages if has_system else [SystemMessage(content=system)] + messages
    
    response = first_tool_call_only(await llm_with_tools.ainvoke(msgs_to_run, config))

    return {
        "messages": [response],
        "rag_messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES)],
        "rag_iterations": 0,
    }


async def direct_answer_node(state: AgentState):
    print("--- DIRECT ANSWER NODE ---")
    messages = state["messages"]
    last_message = messages[-1]
    return {"response": last_message.content}


def route_after_agent(state: AgentState):
    print("--- ROUTE AFTER AGENT ---")
    messages = state["messages"]
    last_message = messages[-1]
    
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        tool_names = [tc["name"] for tc in last_message.tool_calls]
        if "search_medical_knowledge" in tool_names:
            return "rag_agent"
        else:
            return "other_tools"
            
    return "direct_answer"


def create_agent_graph(checkpointer=None):
    """
    Compiles the main agent graph with human approval capability.
    """
    workflow = StateGraph(AgentState)
    
    workflow.add_node("agent", agent_node)
    workflow.add_node("other_tools", ToolNode([create_ticket, list_tickets, emergency, find_nearby_facility]))
    workflow.add_node("rag_agent", rag_agent_node)
    workflow.add_node("rag_tools", ToolNode(rag_tools, messages_key="rag_messages"))
    workflow.add_node("direct_answer", direct_answer_node)
    
    workflow.set_entry_point("agent")
    
    workflow.add_conditional_edges(
        "agent",
        route_after_agent,
        {
            "rag_agent": "rag_agent",
            "other_tools": "other_tools",
            "direct_answer": "direct_answer"
        }
    )
    
    workflow.add_edge("other_tools", "agent")
    workflow.add_conditional_edges(
        "rag_agent",
        route_after_rag_agent,
        {"rag_tools": "rag_tools", "finish": END},
    )
    workflow.add_edge("rag_tools", "rag_agent")
    workflow.add_edge("direct_answer", END)
    
    return workflow.compile(checkpointer=checkpointer)