from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph import StateGraph
from langgraph.graph.message import add_messages

# State inherits from TypedDict and is a dictionary with specific types for its keys such as the key 'messages'
class State(TypedDict):
    # Messages is a list and add_messages is the function associated with the messages key
    messages: Annotated[list, add_messages]

# An instance of StateGraph
graph_builder = StateGraph(State)

from langchain_ollama.llms import OllamaLLM

llm = OllamaLLM(model= "llama3.2")

def chatbot(state: State):
    return {"messages": [llm.invoke(state["messages"])]}
    
graph_builder.add_node("chatbot", chatbot)

# Set edges
graph_builder.set_entry_point("chatbot")
graph_builder.set_finish_point("chatbot")

# Compile and visualize the graph
graph = graph_builder.compile()

'''from IPython.display import Image, display
try:
    display(Image(graph.get_graph().draw_mermaid_png()))
except Exception:
    pass'''

# Run the chatbot
while True:
    user_input = input("User: ")
    if user_input.lower() in ["quit", "exit", "q"]:
        print("Goodbye!")
        break
    for event in graph.stream({"messages": [("user", user_input)]}):
        for value in event.values():
            print("Assistant:", value["messages"][-1]) # Use .content at the end if using ChatOllama that has a .content property. Otherwise the invoke command on OllamaLLM returns a string directly.


