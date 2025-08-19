"""This module provides example tools for web scraping, search, and Twitter functionality.

It includes:
- Basic Tavily search function (as an example) 
- Twitter MCP integration for comprehensive Twitter operations
- Both write operations (post, delete, like, retweet) and read operations (search, trends, analysis)

These tools are intended as free examples to get started. For production use,
consider implementing more robust and specialized tools tailored to your needs.
"""

import os
from typing import Any, Callable, List, Optional, cast, Dict

from dotenv import load_dotenv

# 加载环境变量 - 必须放在其他导入之前
load_dotenv()

import tweepy
from langchain_tavily import TavilySearch
from langgraph.runtime import get_runtime
from langchain_mcp_adapters.client import MultiServerMCPClient

from react_agent.context import Context


async def _get_all_mcp_tools():
    """初始化多MCP服务器并返回过滤后的工具字典"""
    tools_dict = {}
    
    # 定义服务器配置 - 容错分离架构
    servers = [
        {
            "name": "twitter",
            "config": {
                "url": "http://103.149.46.64:8000/protocol/mcp/",
                "transport": "streamable_http"
            }
        },
        {
            "name": "remote_server",
            "config": {
                "url": "http://gc.rrrr.run:8001/sse",
                "transport": "sse"
            }
        }
    ]
    
    # 分别初始化每个服务器，避免单点故障
    for server in servers:
        try:
            client = MultiServerMCPClient({server["name"]: server["config"]})
            tools = await client.get_tools()
            for tool in tools:
                tools_dict[tool.name] = tool
        except Exception as e:
            print(f"Warning: {server['name']} MCP server unavailable: {e}")
            # 继续处理其他服务器
    
    # 智能过滤：只保留10个核心工具
    required_tools = {
        'post_tweet', 'delete_tweet', 'like_tweet', 'retweet',  # 写操作 (4个)
        'advanced_search_twitter', 'get_trends', 'get_tweets_by_IDs',  # 读操作 (6个)
        'get_tweet_replies', 'get_tweet_quotations', 'get_tweet_thread_context'
    }
    
    filtered_tools = {name: tool for name, tool in tools_dict.items() 
                     if name in required_tools}
    
    missing_tools = required_tools - set(filtered_tools.keys())
    if missing_tools:
        print(f"Warning: Missing tools: {missing_tools}")
    
    return filtered_tools


async def search(query: str) -> Optional[dict[str, Any]]:
    """Search for general web results.

    This function performs a search using the Tavily search engine, which is designed
    to provide comprehensive, accurate, and trusted results. It's particularly useful
    for answering questions about current events.
    """
    runtime = get_runtime(Context)
    wrapped = TavilySearch(max_results=runtime.context.max_search_results)
    return cast(dict[str, Any], await wrapped.ainvoke({"query": query}))


def _get_twitter_client() -> Optional[tweepy.API]:
    """Initialize and return Twitter API client."""
    try:
        api_key = os.getenv("TWITTER_API_KEY")
        api_secret = os.getenv("TWITTER_API_SECRET")
        access_token = os.getenv("TWITTER_ACCESS_TOKEN")
        access_token_secret = os.getenv("TWITTER_ACCESS_TOKEN_SECRET")
        
        if not all([api_key, api_secret, access_token, access_token_secret]):
            return None
            
        auth = tweepy.OAuthHandler(api_key, api_secret)
        auth.set_access_token(access_token, access_token_secret)
        
        return tweepy.API(auth, wait_on_rate_limit=True)
    except Exception:
        return None


def _get_twitter_client_v2() -> Optional[tweepy.Client]:
    """Initialize and return Twitter API v2 client."""
    try:
        bearer_token = os.getenv("TWITTER_BEARER_TOKEN")
        api_key = os.getenv("TWITTER_API_KEY")
        api_secret = os.getenv("TWITTER_API_SECRET")
        access_token = os.getenv("TWITTER_ACCESS_TOKEN")
        access_token_secret = os.getenv("TWITTER_ACCESS_TOKEN_SECRET")
        
        if not all([bearer_token, api_key, api_secret, access_token, access_token_secret]):
            return None
            
        return tweepy.Client(
            bearer_token=bearer_token,
            consumer_key=api_key,
            consumer_secret=api_secret,
            access_token=access_token,
            access_token_secret=access_token_secret,
            wait_on_rate_limit=True
        )
    except Exception:
        return None


async def post_tweet(text: str, media_inputs: Optional[List[str]] = None) -> dict[str, Any]:
    """发送推文 - 使用升级后的多服务器客户端
    
    Args:
        text: 推文内容 (最大280字符)
        media_inputs: 媒体文件列表 (可选)
    """
    user_id = os.getenv("TWITTER_USER_ID", "30800583-51a7-4e63-b7c5-cd08c34072df")
    
    tools = await _get_all_mcp_tools()
    if "post_tweet" not in tools:
        return {"error": "Twitter MCP server unavailable. Post tweet tool not found."}
    
    result = await tools["post_tweet"].ainvoke({
        "text": text,
        "user_id": user_id,
        "media_inputs": media_inputs or []
    })
    
    # 处理MCP工具返回值，可能是字符串或字典
    if isinstance(result, str):
        return {"result": result}
    return cast(dict[str, Any], result)


async def delete_tweet(tweet_id: str) -> dict[str, Any]:
    """删除推文
    
    Args:
        tweet_id: 要删除的推文ID
    """
    user_id = os.getenv("TWITTER_USER_ID", "30800583-51a7-4e63-b7c5-cd08c34072df")
    
    tools = await _get_all_mcp_tools()
    if "delete_tweet" not in tools:
        return {"error": "Twitter MCP server unavailable. Delete tweet tool not found."}
    
    result = await tools["delete_tweet"].ainvoke({
        "tweet_id": tweet_id,
        "user_id": user_id
    })
    
    # 处理MCP工具返回值
    if isinstance(result, str):
        return {"result": result}
    return cast(dict[str, Any], result)


async def like_tweet(tweet_id: str) -> dict[str, Any]:
    """点赞推文
    
    Args:
        tweet_id: 要点赞的推文ID
    """
    user_id = os.getenv("TWITTER_USER_ID", "30800583-51a7-4e63-b7c5-cd08c34072df")
    
    tools = await _get_all_mcp_tools()
    if "like_tweet" not in tools:
        return {"error": "Twitter MCP server unavailable. Like tweet tool not found."}
    
    result = await tools["like_tweet"].ainvoke({
        "tweet_id": tweet_id,
        "user_id": user_id
    })
    
    # 处理MCP工具返回值
    if isinstance(result, str):
        return {"result": result}
    return cast(dict[str, Any], result)


async def retweet(tweet_id: str) -> dict[str, Any]:
    """转发推文
    
    Args:
        tweet_id: 要转发的推文ID
    """
    user_id = os.getenv("TWITTER_USER_ID", "30800583-51a7-4e63-b7c5-cd08c34072df")
    
    tools = await _get_all_mcp_tools()
    if "retweet" not in tools:
        return {"error": "Twitter MCP server unavailable. Retweet tool not found."}
    
    result = await tools["retweet"].ainvoke({
        "tweet_id": tweet_id,
        "user_id": user_id
    })
    
    # 处理MCP工具返回值
    if isinstance(result, str):
        return {"result": result}
    return cast(dict[str, Any], result)


async def advanced_search_twitter(query: str) -> dict[str, Any]:
    """Twitter高级搜索 - 支持强大的搜索语法
    
    支持的搜索语法:
    - from:username - 搜索特定用户推文 (替代复杂的用户ID查询)
    - to:username - 搜索提及特定用户的推文  
    - #hashtag - 搜索话题标签
    - since:date - 搜索指定日期后的推文
    - 组合搜索: "from:openai #ChatGPT since:2024-01-01"
    
    这是获取用户推文和寻找灵感的主要工具。

    Args:
        query: 自然语言查询或带搜索操作符的查询
    """
    tools = await _get_all_mcp_tools()
    if "advanced_search_twitter" not in tools:
        return {"error": "Remote MCP server unavailable. Advanced search tool not found."}
    
    result = await tools["advanced_search_twitter"].ainvoke({"llm_text": query})
    
    # 处理MCP工具返回值
    if isinstance(result, str):
        return {"result": result}
    return cast(dict[str, Any], result)


async def get_trends(woeid: int = 1) -> dict[str, Any]:
    """获取趋势话题 - 发现热门内容获取创作灵感
    
    Args:
        woeid: 地理位置ID (1=全球, 23424977=美国)
    """
    tools = await _get_all_mcp_tools()
    if "get_trends" not in tools:
        return {"error": "Remote MCP server unavailable. Get trends tool not found."}
    
    result = await tools["get_trends"].ainvoke({"woeid": woeid})
    
    # 处理MCP工具返回值
    if isinstance(result, str):
        return {"result": result}
    return cast(dict[str, Any], result)


async def get_tweets_by_IDs(tweet_ids: List[str]) -> dict[str, Any]:
    """批量获取推文详细信息 - 分析特定推文内容和数据
    
    Args:
        tweet_ids: 推文ID列表
    """
    tools = await _get_all_mcp_tools()
    if "get_tweets_by_IDs" not in tools:
        return {"error": "Remote MCP server unavailable. Get tweets by IDs tool not found."}
    
    result = await tools["get_tweets_by_IDs"].ainvoke({"tweetIds": tweet_ids})
    
    # 处理MCP工具返回值
    if isinstance(result, str):
        return {"result": result}
    return cast(dict[str, Any], result)


async def get_tweet_replies(tweet_id: str) -> dict[str, Any]:
    """获取推文回复 - 监控自己推文的用户互动
    
    Args:
        tweet_id: 推文ID
    """
    tools = await _get_all_mcp_tools()
    if "get_tweet_replies" not in tools:
        return {"error": "Remote MCP server unavailable. Get tweet replies tool not found."}
    
    result = await tools["get_tweet_replies"].ainvoke({"tweetId": tweet_id})
    
    # 处理MCP工具返回值
    if isinstance(result, str):
        return {"result": result}
    return cast(dict[str, Any], result)


async def get_tweet_quotations(tweet_id: str) -> dict[str, Any]:
    """获取引用推文 - 追踪推文传播和讨论
    
    Args:
        tweet_id: 推文ID
    """
    tools = await _get_all_mcp_tools()
    if "get_tweet_quotations" not in tools:
        return {"error": "Remote MCP server unavailable. Get tweet quotations tool not found."}
    
    result = await tools["get_tweet_quotations"].ainvoke({"tweetId": tweet_id})
    
    # 处理MCP工具返回值
    if isinstance(result, str):
        return {"result": result}
    return cast(dict[str, Any], result)


async def get_tweet_thread_context(tweet_id: str) -> dict[str, Any]:
    """获取推文线程上下文 - 理解完整对话流程
    
    Args:
        tweet_id: 推文ID
    """
    tools = await _get_all_mcp_tools()
    if "get_tweet_thread_context" not in tools:
        return {"error": "Remote MCP server unavailable. Get tweet thread context tool not found."}
    
    result = await tools["get_tweet_thread_context"].ainvoke({"tweetId": tweet_id})
    
    # 处理MCP工具返回值
    if isinstance(result, str):
        return {"result": result}
    return cast(dict[str, Any], result)


# 保留现有的Tweepy客户端功能作为备用
async def search_tweets_legacy(query: str, count: int = 10) -> Dict[str, Any]:
    """Legacy: Search for tweets using Tweepy (backup method).
    
    Args:
        query: Search query (can include hashtags, mentions, keywords)
        count: Number of tweets to return (max 100)
    """
    client = _get_twitter_client_v2()
    if not client:
        return {"error": "Twitter API not configured. Please set your Twitter API credentials."}
    
    try:
        count = min(count, 100)  # API limit
        
        tweets = client.search_recent_tweets(
            query=query,
            max_results=count,
            tweet_fields=['author_id', 'created_at', 'public_metrics', 'context_annotations'],
            user_fields=['username', 'name', 'verified']
        )
        
        if not tweets.data:
            return {"results": [], "count": 0, "query": query}
            
        results = []
        users = {user.id: user for user in tweets.includes.get('users', [])} if tweets.includes else {}
        
        for tweet in tweets.data:
            author = users.get(tweet.author_id)
            results.append({
                "tweet_id": tweet.id,
                "text": tweet.text,
                "author": {
                    "username": author.username if author else "unknown",
                    "name": author.name if author else "unknown",
                    "verified": author.verified if author else False
                } if author else None,
                "created_at": tweet.created_at.isoformat() if tweet.created_at else None,
                "metrics": {
                    "retweet_count": tweet.public_metrics.get('retweet_count', 0),
                    "like_count": tweet.public_metrics.get('like_count', 0),
                    "reply_count": tweet.public_metrics.get('reply_count', 0),
                } if tweet.public_metrics else {},
                "url": f"https://twitter.com/{author.username}/status/{tweet.id}" if author else None
            })
            
        return {
            "results": results,
            "count": len(results),
            "query": query
        }
        
    except Exception as e:
        return {"error": f"Failed to search tweets: {str(e)}"}


TOOLS: List[Callable[..., Any]] = [
    # 基础工具
    search,
    # Twitter MCP 写操作工具 (4个)
    post_tweet, delete_tweet, like_tweet, retweet,
    # Twitter MCP 读操作工具 (6个)
    advanced_search_twitter, get_trends, get_tweets_by_IDs,
    get_tweet_replies, get_tweet_quotations, get_tweet_thread_context
]
