#!/usr/bin/env python3
"""
Scheduler Agent快速测试
"""

import asyncio
import sys
import os
import logging
from datetime import datetime, timedelta
import pytz

# 添加src目录到Python路径
sys.path.insert(0, 'src')

from crypto_agent.utils.database import CryptoDatabase
from crypto_agent.agents.news_aggregator import NewsAggregatorAgent
from crypto_agent.agents.market_data import MarketDataAgent
from crypto_agent.agents.content_generator import ContentGeneratorAgent, TweetDraft
from crypto_agent.integrations.telegram_bot import TelegramBot
from crypto_agent.agents.scheduler import SchedulerAgent

# 配置日志
logging.basicConfig(level=logging.INFO)

async def mock_twitter_post(draft):
    """模拟Twitter发布"""
    print(f"🐦 [MOCK] 推文发布: {draft.content[:50]}...")
    return True

async def quick_test():
    """快速测试Scheduler基本功能"""
    print("=== Scheduler快速测试 ===")
    
    token = "8404642712:AAGZXn8Z7p-GRSJKeuahQ6FbQAiND3US0Nk"
    chat_id = "5019820024"
    
    # 初始化数据库
    db = CryptoDatabase("data/test_scheduler_quick.db")
    await db.initialize()
    
    try:
        print("1. 组件初始化...")
        
        # 加载配置
        import json, yaml
        with open('config/rss_sources.json', 'r') as f:
            rss_sources = json.load(f)
        with open('config/crypto_agent.yaml', 'r') as f:
            agent_config = yaml.safe_load(f)
        
        # 初始化组件
        news_aggregator = NewsAggregatorAgent(rss_sources, db)
        await news_aggregator.initialize()
        
        market_data = MarketDataAgent(agent_config, db)
        content_generator = ContentGeneratorAgent(agent_config, db)
        
        telegram_bot = TelegramBot(token, chat_id, db)
        await telegram_bot.initialize()
        
        print("✅ 组件初始化完成")
        
        print("2. 创建Scheduler...")
        scheduler = SchedulerAgent(
            database=db,
            news_aggregator=news_aggregator,
            market_data=market_data,
            content_generator=content_generator,
            telegram_bot=telegram_bot
        )
        
        # 设置模拟Twitter回调
        scheduler.set_tweet_post_callback(mock_twitter_post)
        
        print("3. 初始化调度器...")
        await scheduler.initialize()
        print("✅ 调度器初始化成功")
        
        print("4. 获取调度状态...")
        status = await scheduler.get_schedule_status()
        print(f"  活跃任务: {status.get('active_jobs', 0)}")
        print(f"  待确认: {status.get('pending_confirmations', 0)}")
        
        if status.get('next_generation_time'):
            next_time = status['next_generation_time']
            print(f"  下次生成: {next_time.strftime('%m-%d %H:%M')}")
        
        print("5. 测试手动内容生成...")
        et_tz = pytz.timezone("America/New_York")
        now = datetime.now(et_tz)
        test_time = now + timedelta(minutes=2)
        
        # 创建模拟草稿
        mock_draft = TweetDraft(
            content="🔔 测试推文：加密市场动态更新中，BTC价格稳定在当前水平。密切关注市场趋势变化 #Bitcoin #DYOR",
            thread_parts=["🔔 测试推文：加密市场动态更新中，BTC价格稳定在当前水平。密切关注市场趋势变化 #Bitcoin #DYOR"],
            news_sources=["test"],
            market_signals=["BTC:stable"],
            hashtags=["#Bitcoin", "#DYOR"],
            compliance_score=1.0,
            priority=75
        )
        
        # 发送确认请求
        print(f"6. 发送测试确认 (计划时间: {test_time.strftime('%H:%M')})")
        success = await telegram_bot.send_confirmation_request(
            draft=mock_draft,
            scheduled_time=test_time,
            record_id=999
        )
        
        if success:
            print("✅ 确认请求发送成功！")
            print("请在Telegram中查看并测试确认按钮")
        else:
            print("❌ 确认请求发送失败")
        
        print("7. 保持运行10秒...")
        await asyncio.sleep(10)
        
        print("8. 最终状态:")
        final_status = await scheduler.get_schedule_status()
        for key, value in final_status.items():
            print(f"  {key}: {value}")
        
        print("\n✅ 快速测试完成")
        
    except Exception as e:
        print(f"❌ 测试错误: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        try:
            await scheduler.shutdown()
        except:
            pass
        await db.close()

if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    asyncio.run(quick_test())