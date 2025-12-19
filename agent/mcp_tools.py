from mcp.server.fastmcp import FastMCP
from elasticsearch import Elasticsearch
import json
import sys

mcp = FastMCP("ELK-SOC-Tool")

# Direct credentials
ES_HOST = "http://localhost:9200"
ES_USERNAME = "elastic"
ES_PASSWORD = "12345678"

es_client = Elasticsearch(
    [ES_HOST],
    http_auth=(ES_USERNAME, ES_PASSWORD),
    request_timeout=30
)

# Test connection on startup
print("Starting ELK MCP Server...", file=sys.stderr)
try:
    if es_client.ping():
        info = es_client.info()
        print(f"✅ Connected to Elasticsearch: {info['cluster_name']}", file=sys.stderr)
    else:
        print("⚠️ Cannot ping Elasticsearch!", file=sys.stderr)
except Exception as e:
    print(f"❌ Connection error: {e}", file=sys.stderr)

@mcp.tool()
def search_logs(query_string: str, index: str = "logs-*", size: int = 5) -> str:
    """
    Search logs in ELK using Lucene query syntax.
    
    Args:
        query_string: Lucene query string (e.g., "status:404", "message:error")
        index: Index pattern to search (default: "logs-*")
        size: Number of results to return (default: 5)
    
    Returns:
        JSON string containing the search results
    """
    try:
        if not es_client.ping():
            return "Error: Could not connect to Elasticsearch. Check status."
        
        response = es_client.search(
            index=index,
            body={
                "query": {
                    "query_string": {
                        "query": query_string
                    }
                },
                "size": size,
                "sort": [{"@timestamp": {"order": "desc"}}]
            }
        )
        
        hits = response.get('hits', {}).get('hits', [])
        total = response.get('hits', {}).get('total', {})
        
        if isinstance(total, dict):
            total_hits = total.get('value', 0)
        else:
            total_hits = total
        
        if not hits:
            return json.dumps({
                "message": "No logs found",
                "query": query_string,
                "index": index,
                "total_hits": total_hits
            }, indent=2)
        
        cleaned_logs = []
        for hit in hits:
            cleaned_logs.append({
                "index": hit.get("_index"),
                "id": hit.get("_id"),
                "source": hit.get("_source")
            })
        
        result = {
            "total_hits": total_hits,
            "returned": len(cleaned_logs),
            "query": query_string,
            "index": index,
            "logs": cleaned_logs
        }
        
        return json.dumps(result, indent=2, default=str)
        
    except Exception as e:
        return json.dumps({
            "error": str(e),
            "query": query_string,
            "index": index
        }, indent=2)

@mcp.tool()
def test_connection() -> str:
    """
    Test the connection to Elasticsearch and return cluster information.
    
    Returns:
        JSON string with cluster info or error message
    """
    try:
        if not es_client.ping():
            return json.dumps({"error": "Cannot ping Elasticsearch cluster"}, indent=2)
        
        info = es_client.info()
        result = {
            "status": "connected",
            "cluster_name": info.get("cluster_name"),
            "version": info.get("version", {}).get("number"),
            "host": ES_HOST,
            "cluster_uuid": info.get("cluster_uuid")
        }
        return json.dumps(result, indent=2)
        
    except Exception as e:
        return json.dumps({"error": str(e)}, indent=2)

@mcp.tool()
def list_indices(pattern: str = "*") -> str:
    """
    List all indices matching the given pattern.
    
    Args:
        pattern: Index pattern to match (default: "*" for all indices)
    
    Returns:
        JSON string with list of indices
    """
    try:
        indices = es_client.cat.indices(index=pattern, format="json", h="index,docs.count,store.size,health,status")
        
        if not indices:
            return json.dumps({
                "message": f"No indices found matching pattern: {pattern}",
                "pattern": pattern
            }, indent=2)
        
        result = {
            "pattern": pattern,
            "count": len(indices),
            "indices": [
                {
                    "index": idx.get("index"),
                    "docs_count": idx.get("docs.count"),
                    "size": idx.get("store.size"),
                    "health": idx.get("health"),
                    "status": idx.get("status")
                }
                for idx in indices
            ]
        }
        
        return json.dumps(result, indent=2)
        
    except Exception as e:
        return json.dumps({"error": str(e), "pattern": pattern}, indent=2)

@mcp.tool()
def get_index_stats(index: str = "_all") -> str:
    """
    Get statistics for specified index or all indices.
    
    Args:
        index: Index name or pattern (default: "_all")
    
    Returns:
        JSON string with index statistics
    """
    try:
        stats = es_client.indices.stats(index=index)
        
        result = {
            "index": index,
            "total_docs": stats.get("_all", {}).get("total", {}).get("docs", {}).get("count", 0),
            "total_size": stats.get("_all", {}).get("total", {}).get("store", {}).get("size_in_bytes", 0),
            "indices_count": len(stats.get("indices", {}))
        }
        
        return json.dumps(result, indent=2)
        
    except Exception as e:
        return json.dumps({"error": str(e), "index": index}, indent=2)

@mcp.tool()
def count_logs(query_string: str = "*", index: str = "logs-*") -> str:
    """
    Count logs matching query without retrieving them.
    
    Args:
        query_string: Lucene query string (default: "*")
        index: Index pattern to search (default: "logs-*")
    
    Returns:
        JSON string with count result
    """
    try:
        response = es_client.count(
            index=index,
            body={
                "query": {
                    "query_string": {
                        "query": query_string
                    }
                }
            }
        )
        
        result = {
            "count": response.get("count", 0),
            "query": query_string,
            "index": index
        }
        
        return json.dumps(result, indent=2)
        
    except Exception as e:
        return json.dumps({
            "error": str(e),
            "query": query_string,
            "index": index
        }, indent=2)

if __name__ == "__main__":
    print("Server is ready and waiting for requests...", file=sys.stderr)
    mcp.run()