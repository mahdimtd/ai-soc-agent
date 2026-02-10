from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, MessagesState, START, END
from langchain_core.messages import HumanMessage, SystemMessage
# Configure the model to connect to your custom endpoint
import time
llm = ChatOpenAI(
    model="fdtn-ai/Foundation-Sec-1.1-8B-Instruct",
    openai_api_base="http://185.213.165.58:8000/v1",
    openai_api_key="dummy-key",  # vLLM doesn't require a real key
    temperature=0.7
)
# Define a simple node that calls the LLM
def chatbot(state: MessagesState):
    response = llm.invoke(state["messages"])
    return {"messages": [response]}
    # Build the graph
graph_builder = StateGraph(MessagesState)

# Add the chatbot node
graph_builder.add_node("chatbot", chatbot)

# Define the flow: START -> chatbot -> END
graph_builder.add_edge(START, "chatbot")
graph_builder.add_edge("chatbot", END)

# Compile the graph
graph = graph_builder.compile()
# Test with a simple question
test_message = HumanMessage(content="tell me about the last supper Mural story")

start = time.time()
# Run the graph
result = graph.invoke({"messages": [test_message]})

# Print the response
print("User:", test_message.content)
print("Assistant:", result["messages"][-1].content)
end = time.time()

print(end-start)