#!/usr/bin/env python3
"""
测试News Aggregator Agent
"""

import asyncio
import sys
import os
import logging

# 添加src目录到Python路径
sys.path.insert(0, 'src')

from crypto_agent.utils.database import CryptoDatabase
from crypto_agent.agents.news_aggregator import NewsAggregatorAgent

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

async def test_news_aggregator():
    """测试新闻聚合功能"""
    print("=== 测试News Aggregator Agent ===")
    
    # 初始化数据库
    print("\n1. 初始化数据库...")
    db = CryptoDatabase("data/test_crypto_agent.db")
    await db.initialize()
    
    # 配置
    config = {
        'news_retention_hours': 48
    }
    
    # 初始化News Aggregator
    print("\n2. 初始化News Aggregator...")
    news_agent = NewsAggregatorAgent(config, db)
    await news_agent.initialize()
    
    try:
        # 测试RSS抓取
        print("\n3. 测试RSS源抓取...")
        print(f"配置了 {len(news_agent.rss_sources)} 个RSS源")
        
        # 只测试前3个源以节省时间
        test_sources = news_agent.rss_sources[:3]
        for source in test_sources:
            print(f"  - {source.name}: {source.url}")
        
        # 抓取新闻
        print("\n4. 开始抓取新闻...")
        cached_news = await news_agent.process_and_cache_news()
        
        print(f"✅ 成功抓取并缓存了 {len(cached_news)} 条新闻")
        
        # 显示前5条新闻
        if cached_news:
            print("\n5. 最新新闻预览：")
            for i, news in enumerate(cached_news[:5]):
                print(f"  {i+1}. [{news.source}] {news.title[:80]}...")
                print(f"     优先级: {news.priority_score}, 关键词: {len(news.keywords)}")
                if news.keywords:
                    print(f"     标签: {', '.join(news.keywords[:3])}")
                print()
                
        # 获取用于内容生成的顶级新闻
        print("\n6. 获取顶级新闻...")
        top_news = await news_agent.get_top_news_for_content(limit=3)
        print(f"✅ 获取到 {len(top_news)} 条顶级新闻用于内容生成")
        
        for news in top_news:
            print(f"  📰 {news.title[:60]}... (评分: {news.priority_score})")
        
        # 获取统计信息
        print("\n7. 系统统计信息:")
        stats = await news_agent.get_aggregator_stats()
        for key, value in stats.items():
            print(f"  {key}: {value}")
            
    except Exception as e:
        print(f"❌ 测试过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        # 清理资源
        await news_agent.cleanup()
        await db.close()
        
    print("\n=== News Aggregator测试完成 ===")

if __name__ == "__main__":
    # 确保数据目录存在
    os.makedirs("data", exist_ok=True)
    
    # 运行测试
    asyncio.run(test_news_aggregator())