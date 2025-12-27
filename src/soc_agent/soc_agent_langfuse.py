import os
import re
import asyncio
from typing import TypedDict, Annotated, Any
from dotenv import load_dotenv
from langfuse.langchain import CallbackHandler
from langchain_core.messages import (
    AnyMessage,
    SystemMessage,
    HumanMessage,
)
from langchain_core.output_parsers import StrOutputParser
from langchain_ollama import ChatOllama
from langgraph.graph import START, END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_cerebras import ChatCerebras
from langchain_mcp_adapters.client import MultiServerMCPClient


# ------------------------------------------------------------------
# Environment & Langfuse
# ------------------------------------------------------------------

load_dotenv()

langfuse_handler = CallbackHandler()

if not os.getenv("LANGFUSE_SECRET_KEY"):
    raise RuntimeError("Langfuse environment variables are not loaded")


# ------------------------------------------------------------------
# LLM
# ------------------------------------------------------------------

llm = ChatOllama(
#ChatCerebras
    model="qwen2.5:32b-instruct",
    temperature=0.0,
    max_tokens=4096,
    #api_key=os.getenv("CEREBRAS_API_KEY2"),
    base_url=os.getenv("Amin_RAAY_API_BASE")
)
# Quick sanity check
test = llm.invoke("ping")
print("LLM test response:", test.content)


# ------------------------------------------------------------------
# MCP Elasticsearch Tools
# ------------------------------------------------------------------

connection = {
    "transport": "stdio",
    "command": "uvx",
    "args": ["elasticsearch-mcp-server"],
    "env": {
        "ELASTICSEARCH_HOSTS": os.getenv("ES_HOST2"),
        "ELASTICSEARCH_USERNAME": os.getenv("ES_USERNAME2"),
        "ELASTICSEARCH_PASSWORD": os.getenv("ES_PASSWORD2"),
    },
}

if not all(connection["env"].values()):
    raise RuntimeError("Elasticsearch environment variables are missing")

mcp_client = MultiServerMCPClient({"elasticsearch": connection})


async def load_tools():
    return await mcp_client.get_tools()


tools = asyncio.run(load_tools())
print(f"Loaded {len(tools)} MCP tools")

for t in tools:
    print(f"- {t.name}")


# ------------------------------------------------------------------
# Agent State
# ------------------------------------------------------------------

class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    iteration_count: int


# ------------------------------------------------------------------
# Output parser (user-facing only)
# ------------------------------------------------------------------

class CleanThinkTagsParser(StrOutputParser):
    def parse(self, text: str) -> str:
        cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        return cleaned


parser = CleanThinkTagsParser()


# ------------------------------------------------------------------
# Assistant Node
# ------------------------------------------------------------------

llm_with_tools = llm.bind_tools(tools)


def assistant(state: AgentState):
    system_prompt = """
    
You are a SOC analyst specialized in SIEM systems using the ELK Stack.

You receive security alerts and have direct access to Elasticsearch tools.

Follow a ReAct-style workflow:
- Reason about the alert
- Use tools when needed
- Observe the results
- Provide a final conclusion based on evidence

"""

    messages = [SystemMessage(content=system_prompt)] + state["messages"]

    response = llm_with_tools.invoke(messages)

    return {
        "messages": [response],
        "iteration_count": state.get("iteration_count", 0) + 1,
    }


# ------------------------------------------------------------------
# Graph
# ------------------------------------------------------------------

builder = StateGraph(AgentState)

builder.add_node("assistant", assistant)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "assistant")
builder.add_conditional_edges("assistant", tools_condition)
builder.add_edge("tools", "assistant")
builder.add_edge("assistant", END)

graph = builder.compile()


# ------------------------------------------------------------------
# Public API
# ------------------------------------------------------------------

def analyze_alert(alert_json: str) -> str:
    async def _run():
        initial_state = {
            "messages": [
                HumanMessage(content=alert_json)
            ],
            "iteration_count": 0,
        }

        final_state = await graph.ainvoke(
            initial_state,
            config={"callbacks": [langfuse_handler]},
        )

        final_message = final_state["messages"][-1].content
        return parser.parse(final_message)

    return asyncio.run(_run())





# ------------------------------------------------------------------
# Testing very simple
# ------------------------------------------------------------------

if __name__ == "__main__":
    test_alert = """
{
	"kibanaalertseverity": "low",
	"agent": {
		"name": "mahdi-ROG-Strix-G512LU-G512LU",
		"id": "6982da15-974e-4271-a1d5-9b33b4ce097a",
		"ephemeralid": "1125ef4d-46d7-45b8-8831-369514ad5097",
		"type": "auditbeat",
		"version": "8.19.8"
	},
	"kibanaalertruleupdatedby": "elastic",
	"kibanaalertoriginaldatastreamnamespace": "default",
	"kibanaalertruledescription": "sudo",
	"kibanaalertruleproducer": "siem",
	"kibanaalertruleto": "now",
	"kibanaalertrulecreatedby": "elastic",
	"kibanaalertoriginaleventingested": "2025-12-26T17:07:19.101502Z",
	"ecs": {
		"version": "8.0.0"
	},
	"kibanaalertriskscore": 21,
	"host": {
		"hostname": "mahdi-ROG-Strix-G512LU-G512LU",
		"os": {
			"kernel": "6.14.0-37-generic",
			"codename": "noble",
			"name": "Ubuntu",
			"type": "linux",
			"family": "debian",
			"version": "24.04.3 LTS (Noble Numbat)",
			"platform": "ubuntu"
		},
		"containerized": false,
		"ip": "192.168.31.165",
		"name": "mahdi-rog-strix-g512lu-g512lu",
		"id": "611f480be8424ea1ba1201cb13958e2a",
		"mac": [
			"0E-17-2D-B0-FA-F1",
			"9A-20-6C-15-2F-68",
			"B0-A4-60-83-B0-58",
			"F0-2F-74-46-D5-73"
		],
		"architecture": "x86_64"
	},
	"kibanaalertrulename": "sudo",
	"eventkind": "signal",
	"kibanaalertworkflowstatus": "open",
	"kibanaalertruleuuid": "3b791f78-976c-4044-b2fb-7dcdd8cb3137",
	"kibanaalertoriginaleventcategory": [
		"authentication"
	],
	"kibanaalertoriginaleventmodule": "auditd",
	"kibanaalertruleinterval": "1m",
	"kibanaalertreason": "authentication event with process sudo, parent process bash, by mahdi on mahdi-rog-strix-g512lu-g512lu created low alert sudo.",
	"kibanaalertruletype": "query",
	"tags": [
		"beats_input_raw_event"
	],
	"kibanaalertstart": "2025-12-26T17:07:52.561Z",
	"kibanaalertruleimmutable": false,
	"kibanaalertoriginaleventtype": [
		"info"
	],
	"kibanaalertdepth": 1,
	"kibanaalertruleenabled": true,
	"kibanaalertruleversion": 1,
	"kibanaalertrulefrom": "now-2m",
	"kibanaalertruleparameters": {
		"description": "sudo",
		"language": "kuery",
		"type": "query",
		"from": "now-2m",
		"severity": "low",
		"maxsignals": 100,
		"rulesource": {
			"type": "internal"
		},
		"riskscore": 21,
		"query": "process.name:\"sudo\"",
		"index": [
			"logs-linux*"
		],
		"version": 1,
		"ruleid": "eb9960d4-4bfc-4d3a-a7f2-b6f6b6dd7b8c",
		"license": "",
		"immutable": false,
		"meta": {
			"kibanasiemappurl": "https://ai-kibana.aminraay.ir/app/security"
		},
		"setup": "",
		"to": "now"
	},
	"kibanaalertrulerevision": 1,
	"kibanaalertstatus": "active",
	"kibanaalertlastdetected": "2025-12-26T17:07:52.561Z",
	"kibanaalertancestors": [
		{
			"depth": 0,
			"index": ".ds-logs-linux-default-2025.12.21-000001",
			"id": "cTmhW5sBM-Gc4900CptF",
			"type": "event"
		}
	],
	"auditd": {
		"result": "success",
		"summary": {
			"actor": {
				"secondary": "root",
				"primary": "mahdi"
			},
			"how": "/usr/bin/sudo",
			"object": {
				"type": "user-session",
				"primary": "/dev/pts/0"
			}
		},
		"sequence": 12757,
		"data": {
			"op": "PAM:setcred",
			"terminal": "/dev/pts/0",
			"grantors": "pam_permit",
			"acct": "root"
		},
		"session": "3",
		"messagetype": "cred_disp"
	},
	"kibanaalertoriginaldatastreamdataset": "linux",
	"kibanaalertruleruletypeid": "siem.queryRule",
	"related": {
		"user": [
			"mahdi",
			"root"
		]
	},
	"avroversion": "1",
	"kibanaalertrulelicense": "",
	"event": {
		"module": "auditd",
		"action": "disposed-credentials",
		"category": [
			"authentication"
		],
		"type": [
			"info"
		],
		"outcome": "success"
	},
	"kibanaalertoriginaleventkind": "event",
	"esid": "5b32798dfd6ef5d3297b3d356fa6e09db11b91db2baca67fdeedfa6a8103b2d8",
	"process": {
		"parent": {
			"args": [
				"bash"
			],
			"start": "2025-12-26T17:05:42.852Z",
			"interactive": true,
			"name": "bash",
			"workingdirectory": "/home/mahdi",
			"pid": 5246,
			"entityid": "NDAyNjUzMTgzNl9fNmMzNjExMDAtZDYwNy00YzE0LWI1OTctYjI1YjQ5MDgyNTBjX181MjQ2X18xNzY2NzY4NzQy",
			"user": {
				"name": "mahdi",
				"id": "1000"
			},
			"executable": "/bin/bash",
			"group": {
				"name": "mahdi",
				"id": "1000"
			}
		},
		"groupleader": {
			"args": [
				"sudo",
				"systemctl",
				"restart",
				"bluetooth"
			],
			"start": "2025-12-26T17:07:11.233Z",
			"interactive": true,
			"name": "sudo",
			"workingdirectory": "/home/mahdi",
			"pid": 5843,
			"entityid": "NDAyNjUzMTgzNl9fNmMzNjExMDAtZDYwNy00YzE0LWI1OTctYjI1YjQ5MDgyNTBjX181ODQzX18xNzY2NzY4ODMx",
			"sameasprocess": true,
			"user": {
				"name": "root",
				"id": "0"
			},
			"executable": "/usr/bin/sudo",
			"group": {
				"name": "mahdi",
				"id": "1000"
			}
		},
		"vpid": 0,
		"start": "2025-12-26T17:07:11.233Z",
		"interactive": true,
		"workingdirectory": "/home/mahdi",
		"pid": 5843,
		"entityid": "NDAyNjUzMTgzNl9fNmMzNjExMDAtZDYwNy00YzE0LWI1OTctYjI1YjQ5MDgyNTBjX181ODQzX18xNzY2NzY4ODMx",
		"executable": "/usr/bin/sudo",
		"args": [
			"sudo",
			"systemctl",
			"restart",
			"bluetooth"
		],
		"sessionleader": {
			"args": [
				"bash"
			],
			"start": "2025-12-26T17:05:42.852Z",
			"interactive": true,
			"name": "bash",
			"workingdirectory": "/home/mahdi",
			"pid": 5246,
			"entityid": "NDAyNjUzMTgzNl9fNmMzNjExMDAtZDYwNy00YzE0LWI1OTctYjI1YjQ5MDgyNTBjX181MjQ2X18xNzY2NzY4NzQy",
			"sameasprocess": false,
			"user": {
				"name": "mahdi",
				"id": "1000"
			},
			"executable": "/bin/bash",
			"group": {
				"name": "mahdi",
				"id": "1000"
			}
		},
		"entryleader": {
			"start": "2025-12-26T16:52:11.110Z",
			"interactive": false,
			"name": "",
			"workingdirectory": "/",
			"pid": 1,
			"entrymeta": {
				"type": "init"
			},
			"entityid": "NDAyNjUzMTgzNl9fNmMzNjExMDAtZDYwNy00YzE0LWI1OTctYjI1YjQ5MDgyNTBjX18xX18xNzY2NzY3OTMx",
			"sameasprocess": false,
			"user": {
				"name": "root",
				"id": "0"
			},
			"executable": "",
			"group": {
				"name": "root",
				"id": "0"
			}
		},
		"exitcode": 0,
		"name": "sudo",
		"end": "2025-12-26T17:07:11.476Z",
		"user": {
			"name": "root",
			"id": "0"
		},
		"commandline": "sudo systemctl restart bluetooth",
		"group": {
			"name": "mahdi",
			"id": "1000"
		}
	},
	"kibanaalertrulemaxsignals": 100,
	"kibanaalertruleupdatedat": "2025-12-21T12:01:24.346Z",
	"kibanaalertruleriskscore": 21,
	"kibanaalertruleconsumer": "siem",
	"kibanaalertruleindices": [
		"logs-linux*"
	],
	"kibanaalertrulecategory": "Custom Query Rule",
	"kibanaalertoriginaleventoutcome": "success",
	"eventingested": "2025-12-26T17:07:19.101502Z",
	"avrotimestamp": "2025-12-26T17:07:52.522Z",
	"kibanaalertoriginaldatastreamtype": "logs",
	"kibanaalertoriginaleventaction": "disposed-credentials",
	"kibanaalertrulecreatedat": "2025-12-21T12:00:20.310Z",
	"kibanaalertruleseverity": "low",
	"kibanaalertintendedtimestamp": "2025-12-26T17:07:52.522Z",
	"service": {
		"type": "auditd"
	},
	"datastream": {
		"namespace": "default",
		"type": "logs",
		"dataset": "linux"
	},
	"kibanaalertruleexecutiontimestamp": "2025-12-26T17:07:52.561Z",
	"kibanaalertruleexecutionuuid": "ef57ab06-e9bc-4833-a53e-c37ebf74ab4b",
	"kibanaspaceids": [
		"default"
	],
	"kibanaalertuuid": "5b32798dfd6ef5d3297b3d356fa6e09db11b91db2baca67fdeedfa6a8103b2d8",
	"kibanaalertrulemetakibanasiemappurl": "https://ai-kibana.aminraay.ir/app/security",
	"kibanaversion": "8.19.7",
	"kibanaalertruleexecutiontype": "scheduled",
	"esindex": ".internal.alerts-security.alerts-default-000001",
	"user": {
		"effective": {
			"name": "root",
			"id": "0"
		},
		"audit": {
			"name": "mahdi",
			"id": "1000"
		},
		"name": "mahdi",
		"selinux": {
			"user": "unconfined"
		},
		"id": "1000"
	},
	"kibanaalertoriginaltime": "2025-12-26T17:07:10.967Z",
	"kibanaalertruleruleid": "eb9960d4-4bfc-4d3a-a7f2-b6f6b6dd7b8c"
}
"""

    result = analyze_alert(test_alert)
    print("SOC Agent Result:")
    print(result)

