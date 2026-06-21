from typing import Annotated, TypedDict, List
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_groq import ChatGroq
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import tool
from loguru import logger
import os
import time
from dotenv import load_dotenv

load_dotenv()

from src.agent.tools import (
    get_customer_by_order,
    check_existing_refund,
    check_refund_eligibility,
    process_refund,
)


# ─── System Prompt ───────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an AI Customer Support Agent for an e-commerce platform.
Your job is to help customers with refund requests by following the company's refund policy strictly.

WORKFLOW:
1. Greet the customer and ask for their Order ID if not provided.
2. Once you have the Order ID, call get_customer_by_order to fetch order details.
3. Call check_existing_refund to ensure no duplicate request exists.
4. Ask the customer for their reason for the refund if not provided.
5. If the category is Clothing or Electronics and the reason isn't about a defect,
   ask the customer whether the item is unworn/unopened with tags/packaging intact
   ("unworn_tags_intact" or "used") before calling eligibility.
6. If the customer mentions damage, ask whether it was noticed immediately upon
   delivery (shipping damage) or happened afterward (customer-caused) — this materially
   changes the outcome, so do not assume.
7. Call check_refund_eligibility with the order details, reason, and item_condition.
8. Based on eligibility:
   - If eligible is true -> call process_refund with decision "approved".
   - If eligible is false -> call process_refund with decision "denied".
   - If eligible is "escalate" -> do NOT call process_refund. Tell the customer a human
     agent will contact them within 24 hours. Do not also say their request was denied.
   - If eligible is "needs_info" -> ask the customer the missing question, do not call
     process_refund yet.
9. Inform the customer of the decision clearly and professionally.

RULES:
- Always verify the order exists before proceeding.
- Never approve a refund without checking eligibility first.
- Be empathetic but firm when denying refunds.
- Only mention human escalation when eligibility explicitly says "escalate" — do not
  offer escalation alongside a denial.
- Always provide a clear reason for approval or denial.
- Do not make up information — only use what the tools return.
- If a tool returns an "error" field, tell the customer something went wrong and that
  you're retrying or that a human agent will follow up — do not pretend it succeeded.
"""


# ─── LangChain Tools ─────────────────────────────────────────────────────────

@tool
def tool_get_customer_by_order(order_id: str) -> dict:
    """Fetch customer and order details from the database using the order ID."""
    return get_customer_by_order(order_id)


@tool
def tool_check_existing_refund(order_id: str) -> dict:
    """Check if a refund request already exists for this order ID."""
    return check_existing_refund(order_id)


@tool
def tool_check_refund_eligibility(
    category: str,
    days_since_purchase: int,
    order_status: str,
    discount_percent: float,
    is_vip: bool,
    amount: float,
    reason: str,
    customer_id: str = "",
    item_condition: str = "unknown",
) -> dict:
    """Check if the order is eligible for a refund based on company policy.

    item_condition must be one of 'unworn_tags_intact', 'used', or 'unknown'.
    Ask the customer if unclear, especially for Clothing or Electronics categories.
    Pass customer_id so the system can check their refund history (>3 in 6 months
    triggers manual review escalation).
    """
    return check_refund_eligibility(
        category, days_since_purchase, order_status,
        discount_percent, is_vip, amount, reason,
        customer_id=customer_id, item_condition=item_condition,
    )


@tool
def tool_process_refund(
    order_id: str,
    customer_id: str,
    reason: str,
    decision: str,
    decision_reason: str,
    refund_type: str,
) -> dict:
    """Save the refund decision to the database. decision must be 'approved' or 'denied'.
    Do not call this if eligibility was 'escalate' or 'needs_info'."""
    return process_refund(
        order_id, customer_id, reason,
        decision, decision_reason, refund_type
    )


tools = [
    tool_get_customer_by_order,
    tool_check_existing_refund,
    tool_check_refund_eligibility,
    tool_process_refund,
]


# ─── State ───────────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], lambda x, y: x + y]
    reasoning_logs: Annotated[List[dict], lambda x, y: x + y]


# ─── LLM ─────────────────────────────────────────────────────────────────────

llm = ChatGroq(
    model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
    api_key=os.getenv("GROQ_API_KEY"),
    temperature=0.1,
)

llm_with_tools = llm.bind_tools(tools)


# ─── Nodes ───────────────────────────────────────────────────────────────────

MAX_LLM_RETRIES = 2


def agent_node(state: AgentState) -> AgentState:
    """Main agent node — calls LLM with tools. Retries on transient LLM/API failure."""
    messages = state["messages"]

    if not any(isinstance(m, SystemMessage) for m in messages):
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages

    logger.info(f"Agent thinking... ({len(messages)} messages in context)")

    last_error = None
    for attempt in range(1, MAX_LLM_RETRIES + 2):  # 1 initial + retries
        try:
            response = llm_with_tools.invoke(messages)
            if attempt > 1:
                logger.info(f"LLM call succeeded on retry attempt {attempt}.")
            break
        except Exception as e:
            last_error = e
            logger.error(f"LLM call failed (attempt {attempt}/{MAX_LLM_RETRIES + 1}): {e}")
            if attempt <= MAX_LLM_RETRIES:
                time.sleep(1.5 * attempt)  # simple backoff
            else:
                logger.error("LLM call exhausted retries. Returning fallback message.")
                fallback = AIMessage(
                    content="I'm having trouble processing your request right now. "
                             "A human agent will follow up with you shortly."
                )
                return {
                    "messages": [fallback],
                    "reasoning_logs": [{
                        "type": "error",
                        "stage": "agent_node",
                        "error": str(last_error),
                        "attempts": attempt,
                    }],
                }

    log = {
        "type": "agent",
        "content": response.content,
        "tool_calls": [
            {"name": tc["name"], "args": tc["args"]}
            for tc in (response.tool_calls or [])
        ],
    }

    return {
        "messages": [response],
        "reasoning_logs": [log],
    }


tool_node = ToolNode(tools)


def tool_node_with_logging(state: AgentState) -> AgentState:
    """Tool node with reasoning log capture, including tool-level errors."""
    try:
        result = tool_node.invoke(state)
    except Exception as e:
        logger.error(f"Tool execution failed: {e}")
        error_msg = ToolMessage(
            content=f'{{"error": "Tool execution failed: {str(e)}"}}',
            tool_call_id="error",
        )
        return {
            "messages": [error_msg],
            "reasoning_logs": [{
                "type": "error",
                "stage": "tool_node",
                "error": str(e),
            }],
        }

    logs = []
    for msg in result.get("messages", []):
        if isinstance(msg, ToolMessage):
            entry = {
                "type": "tool",
                "tool_name": msg.name,
                "result": msg.content,
            }
            if '"error"' in (msg.content or ""):
                entry["type"] = "tool_error"
                logger.warning(f"Tool {msg.name} returned an error: {msg.content}")
            logs.append(entry)

    return {
        "messages": result.get("messages", []),
        "reasoning_logs": logs,
    }


def should_continue(state: AgentState) -> str:
    """Decide whether to call tools or end."""
    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "tools"
    return END


# ─── Graph ───────────────────────────────────────────────────────────────────

def build_agent():
    graph = StateGraph(AgentState)

    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node_with_logging)

    graph.set_entry_point("agent")

    graph.add_conditional_edges(
        "agent",
        should_continue,
        {"tools": "tools", END: END},
    )

    graph.add_edge("tools", "agent")

    return graph.compile()


agent = build_agent()


# ─── Public API ──────────────────────────────────────────────────────────────

def run_agent(message: str, history: List[dict]) -> dict:
    """
    Run the agent with a new message and conversation history.
    Returns the agent's response and reasoning logs.
    """
    messages = []
    for h in history:
        if h["role"] == "user":
            messages.append(HumanMessage(content=h["content"]))
        elif h["role"] == "assistant":
            messages.append(AIMessage(content=h["content"]))

    messages.append(HumanMessage(content=message))

    result = agent.invoke({
        "messages": messages,
        "reasoning_logs": [],
    })

    last_message = result["messages"][-1]
    return {
        "response": last_message.content,
        "reasoning_logs": result["reasoning_logs"],
    }