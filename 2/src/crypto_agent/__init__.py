"""
Crypto Twitter Agent - 定时发推系统

支持crypto领域的自动化推文生成和发布，包含：
- RSS新闻聚合
- 价格数据监控
- 内容生成和合规检查
- Telegram确认机制
- 定时任务调度
"""

__version__ = "0.1.0"
__author__ = "Crypto Agent Team"

from .agents import NewsAggregatorAgent
# 其他组件将在实现后导入
# from .integrations import TelegramBot, TwitterMCPClient, CoinGeckoClient

__all__ = [
    "NewsAggregatorAgent",
    # "MarketDataAgent", 
    # "ContentGeneratorAgent",
    # "SchedulerAgent",
    # "TelegramBot",
    # "TwitterMCPClient",
    # "CoinGeckoClient"
]