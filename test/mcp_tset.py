import os
import sys
import traceback
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())

from src.soc_agents.search_agent import SearchAgent

def main():
    print("=" * 70)
    print("MCP Search Agent Test Script")
    print("=" * 70)
    
    if not os.getenv("ES_HOST2"):
        print("[WARNING] ES_HOST2 not found in .env file. Connection might fail.")
    
    try:
        print("\n[1] Initializing SearchAgent...")
        agent = SearchAgent()
        
        test_instruction = """
        1. Index: winlogbeat-*
        2. Time: last 24 hours
        3. Logic: Search for events where event.action is 'logon' and user.name is 'admin'
        """
        
        print(f"[2] Sending Instruction:\n{test_instruction}")
        print("-" * 70)
        
        print("[3] Executing Search (Check terminal for uvx download progress)...\n")
        result = agent.search(test_instruction)
        
        print("-" * 70)
        print("[4] Final Result:")
        print(result.get("elasticsearch_context"))
        print("=" * 70)
        
    except Exception as e:
        print("\n[ERROR] An error occurred during the test:")
        traceback.print_exc()

if __name__ == "__main__":
    main()