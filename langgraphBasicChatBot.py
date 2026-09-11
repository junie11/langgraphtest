from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages

# Define tools and select model
from langchain.tools import tool
from langchain_ollama import ChatOllama
from langgraph.graph import StateGraph, MessagesState, START
from langgraph.prebuilt import ToolNode, tools_condition
from pydantic import BaseModel, Field


class ArithmeticRoute(BaseModel):
    """Structured decision returned by the semantic routing model."""

    use_calculator: bool = Field(
        description=(
            "True when the user is asking for addition, multiplication, or "
            "division that should use a calculator tool."
        )
    )


# @tool needs a tool description
@tool
def multiply(a: int, b: int) -> int:
    """Multiply `a` and `b`.

    Args:
        a: First int
        b: Second int
    """
    return a * b

@tool
def add (a: int, b: int) -> int:
    """Adds `a` and `b`.

    Args:
        a: First int
        b: Second int
    """
    return a + b

@tool
def divide(a: int, b: int) -> float:
    """Divide `a` and `b`.

    Args:
        a: First int
        b: Second int
    """
    if b == 0:
        raise ValueError("Cannot divide by zero.")
    return a / b



# Augment the LLM with tools
tools = [add, multiply, divide]

'''llm = ChatOllama(model= "llama3.2")'''

model = ChatOllama(
    model="llama3.2",
    temperature=0,
)

# Tells Llama which tools exist and their argument schemas
model_with_tools= model.bind_tools(tools)

# This model has no tools bound. It only makes a structured routing decision,
# which prevents an invented tool call from being shown to the user.
arithmetic_router = model.with_structured_output(ArithmeticRoute)

system_message = {
    "role": "system",
    "content": (
        "You are a helpful conversational assistant. "
        "Respond normally to general conversation. "
        "When arithmetic is requested, use the appropriate calculator tool."
    ),
}
    
'''from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver

def build_agent():
    checkpointer = InMemorySaver()

    return create_agent(
        model=model_with_tools,
        tools = tools,
        system_prompt= "You are a helpful assistant tasked with performing arithmetic on a set of inputs.",
        checkpointer=checkpointer
    )

llm_with_tools = build_agent()
'''

# Define state
from langchain.messages import AnyMessage, ToolMessage
from typing_extensions import Annotated
import operator
import re

'''
class State(TypedDict):
    # Messages is a list and add_messages is the function associated with the messages key
    messages: Annotated[list, add_messages]
'''

# MessageState inherits from TypedDict and is a dictionary with specific types for its keys such as the key 'messages'
class MessageState(TypedDict):
    messages: Annotated[list[AnyMessage], operator.add]
    llm_calls: int

# Define model mode to call the LLM and decide whether or not to call the tool
from langchain.messages import SystemMessage

'''
# LLM without tools
def chatbot(state: State):
    return {"messages": [llm.invoke(state["messages"])]}
'''
def requests_arithmetic(message: str) -> bool:
    """Use fast pattern matching, then semantic routing when inconclusive."""

    arithmetic_words = re.compile(
        r"\b(add|sum|plus|multiply|times|product|"
        r"divide|divided|quotient|calculate|calculation|arithmetic)\b",
        re.IGNORECASE,
    )
    arithmetic_expression = re.compile(r"\d\s*[+*/]\s*\d")

    if arithmetic_words.search(message) or arithmetic_expression.search(message):
        return True

    try:
        decision = arithmetic_router.invoke(
            [
                {
                    "role": "system",
                    "content": (
                        "Classify the user's intent. Set use_calculator to true "
                        "only when answering requires the available addition, "
                        "multiplication, or division calculator tools. Recognize "
                        "indirect and conversational wording, not just keywords."
                    ),
                },
                {"role": "user", "content": message},
            ]
        )
        return decision.use_calculator
    except Exception as error:
        # A routing failure should not crash ordinary conversation.
        print(f"[Router warning] Falling back to normal conversation: {error}")
        return False


def call_model(state: MessagesState):
    """Use tools for arithmetic and the plain model for normal conversation."""

    conversation = state["messages"]
    last_message = conversation[-1]

    # Keep the tool-enabled model for the turn immediately following a tool
    # result so it can turn the numeric result into a natural-language answer.
    use_tools = isinstance(last_message, ToolMessage)

    if not use_tools:
        latest_user_text = next(
            (
                message.content
                for message in reversed(conversation)
                if getattr(message, "type", None) == "human"
                and isinstance(message.content, str)
            ),
            "",
        )
        use_tools = requests_arithmetic(latest_user_text)

    selected_model = model_with_tools if use_tools else model
    response = selected_model.invoke([system_message, *conversation])

    return {"messages": [response]}

# Uses the tools variable defined above containing the calculator tools
tool_node = ToolNode(tools)

'''
def llm_call(state: dict):
    return {
        "messages": [
            model_with_tools.invoke(
            [
                SystemMessage(
                content= "You are a helpful assistant tasked with performing arithmetic on a set of inputs."
                )
            ]
            + state["messages"]
            )
        ],
        "llm_calls": state["llm_calls", 0] + 1
    }
'''

'''
# Define tool node to call tools and return the results

from langchain.messages import ToolMessage

def tool_node(state: MessagesState):

    result = []
    for tool_call in state["messages"][-1].tool_calls:
        tool = tools_by_name[tool_call["name"]]
        observation = tool.invoke(tool_call["args"])
        result.append(ToolMessage(content=observation, tool_call_id=tool_call["id"]))
    return {"messages": result}

# Define end logic to route to the tool node if called or continue the conversation if not

from typing import Literal
from langgraph.graph import StateGraph, START, END

def should_continue(state: MessagesState) -> Literal[START, END]:
    messages = state["messages"]
    last_message = messages[-1]

    # If the LLM makes a tool call, then perform an action
    if last_message.tool_calls:
        return "tools"

    return END
'''

# Build and compile the agent

# An instance of StateGraph
agent_builder = StateGraph(MessagesState)
   
agent_builder.add_node("model", call_model)
agent_builder.add_node("tools", tool_node)

# Set edges to connect nodes
agent_builder.add_edge(START, "model")

# tools_condition examines the last AI message:
# - tool call present -> route to "tools"
# - no tool call      -> finish normally
agent_builder.add_conditional_edges(
    "model",
    tools_condition,
)
agent_builder.add_edge("tools", "model")

# Compile and visualize the agent
agent = agent_builder.compile()

# Show the agent
from IPython.display import Image, display
try:
    display(Image(graph.get_graph(xray=True).draw_mermaid_png()))
except Exception:
    pass

'''
# Run the chatbot
while True:
    user_input = input("User: ")
    if user_input.lower() in ["quit", "exit", "q"]:
        print("Goodbye!")
        break
    for event in graph.stream({"messages": [("user", user_input)]}):
        for value in event.values():
            print("Assistant:", value["messages"][-1]) # Use .content at the end if using ChatOllama that has a .content property. Otherwise the invoke command on OllamaLLM returns a string directly.
'''

# Conversation loop
messages = []

while True: 
    user_input = input("You: ").strip()

    if user_input.lower() in {"quit", "exit", "q"}:
        print("Assistant: Goodbye!")
        break
    
    messages.append({
        "role": "user", 
        "content": user_input,
    })

    previous_message_count = len(messages)

    result = agent.invoke({
        "messages": messages,
    })

    # Display actual tool activity so it is distinguishable from the model
    # merely saying that it used a tool.
    new_messages = result["messages"][previous_message_count:]
    for message in new_messages:
        for tool_call in getattr(message, "tool_calls", []):
            print(f"[Tool call] {tool_call['name']}({tool_call['args']})")

        if isinstance(message, ToolMessage):
            print(f"[Tool result] {message.content}")

    # Preserve AI messages, tool calls, and tool results
    messages = result["messages"]

    print(f"Assistant: {messages[-1].content}")
