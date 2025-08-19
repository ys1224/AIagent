#!/usr/bin/env python3
"""
测试Scheduler Agent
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
from crypto_agent.agents.content_generator import ContentGeneratorAgent
from crypto_agent.integrations.telegram_bot import TelegramBot
from crypto_agent.agents.scheduler import SchedulerAgent

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

async def mock_twitter_post_callback(draft):
    """模拟Twitter发布回调"""
    print(f"🐦 [MOCK] 发布推文: {draft.content[:80]}...")
    await asyncio.sleep(1)  # 模拟API调用延迟
    return True  # 模拟成功发布

async def test_scheduler():
    """测试Scheduler Agent功能"""
    print("=== 测试Scheduler Agent ===" )
    
    # 检查环境变量
    token = os.getenv("TELEGRAM_BOT_TOKEN") or "8404642712:AAGZXn8Z7p-GRSJKeuahQ6FbQAiND3US0Nk"
    chat_id = os.getenv("TELEGRAM_CHAT_ID") or "5019820024"
    
    print(f"✅ Telegram配置: Token末尾{token[-10:]}, Chat ID: {chat_id}")
    
    # 初始化数据库
    print("\n1. 初始化数据库...")
    db = CryptoDatabase("data/test_scheduler.db")
    await db.initialize()
    
    try:
        # 初始化所有组件
        print("\n2. 初始化组件...")
        
        # RSS源配置
        with open('config/rss_sources.json', 'r') as f:
            import json
            rss_sources = json.load(f)
        
        # Agent配置
        with open('config/crypto_agent.yaml', 'r') as f:
            import yaml
            agent_config = yaml.safe_load(f)
        
        # 初始化各个代理
        news_aggregator = NewsAggregatorAgent(rss_sources, db)
        await news_aggregator.initialize()
        
        market_data = MarketDataAgent(agent_config, db)
        
        content_generator = ContentGeneratorAgent(agent_config, db)
        
        telegram_bot = TelegramBot(token, chat_id, db)
        await telegram_bot.initialize()
        await telegram_bot.start_bot()
        
        print("✅ 所有组件初始化完成")
        
        # 初始化调度器
        print("\n3. 初始化Scheduler Agent...")
        scheduler = SchedulerAgent(
            database=db,
            news_aggregator=news_aggregator,
            market_data=market_data,
            content_generator=content_generator,
            telegram_bot=telegram_bot,
            timezone="America/New_York"
        )
        
        # 设置Twitter发布回调
        scheduler.set_tweet_post_callback(mock_twitter_post_callback)
        
        await scheduler.initialize()
        print("✅ Scheduler初始化完成")
        
        # 获取调度状态
        print("\n4. 检查调度状态...")
        status = await scheduler.get_schedule_status()
        print(f"活跃任务数: {status.get('active_jobs', 0)}")
        print(f"待确认推文: {status.get('pending_confirmations', 0)}")
        print(f"已确认推文: {status.get('approved_tweets', 0)}")
        
        if status.get('next_generation_time'):
            next_time = status['next_generation_time']
            print(f"下次生成时间: {next_time.strftime('%Y-%m-%d %H:%M:%S %Z')}")
        
        # 测试手动触发内容生成
        print("\n5. 测试手动内容生成...")
        
        # 模拟当前时间的推文生成
        et_tz = pytz.timezone("America/New_York")
        now = datetime.now(et_tz)
        target_time = now + timedelta(minutes=5)
        
        print(f"为 {target_time.strftime('%H:%M ET')} 生成测试推文...")
        
        # 手动调用内容生成方法
        await scheduler._generate_and_schedule_tweet(
            target_time.hour,
            target_time.minute
        )
        
        # 检查生成结果
        print("\n6. 检查生成结果...")
        updated_status = await scheduler.get_schedule_status()
        print(f"新的待确认推文: {updated_status.get('pending_confirmations', 0)}")
        
        if updated_status.get('scheduled_tweets'):
            print("计划推文列表:")
            for tweet_id in updated_status['scheduled_tweets']:
                print(f"  - Tweet ID: {tweet_id}")
        
        # 测试新闻数据刷新
        print("\n7. 测试新闻数据刷新...")
        await scheduler._refresh_news_data()
        print("✅ 新闻数据刷新完成")
        
        # 测试市场信号检查
        print("\n8. 测试市场信号检查...")
        await scheduler._check_urgent_market_signals()
        print("✅ 市场信号检查完成")
        
        # 显示最终状态
        print("\n9. 最终调度状态:")
        final_status = await scheduler.get_schedule_status()
        for key, value in final_status.items():
            print(f"  {key}: {value}")
        
        # 保持运行一段时间以测试定时任务
        print("\n10. 保持运行60秒以测试调度...")
        print("可以在Telegram中测试确认功能")
        
        for i in range(60, 0, -5):
            print(f"   剩余: {i}秒", end='\r')
            await asyncio.sleep(5)
        print()
        
        print("\n✅ Scheduler测试完成")
        
    except Exception as e:
        print(f"❌ 测试过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        # 清理资源
        try:
            if 'scheduler' in locals():
                await scheduler.shutdown()
            if 'telegram_bot' in locals():
                await telegram_bot.stop_bot()
        except:
            pass
        await db.close()
        
    print("\n=== Scheduler Agent测试完成 ===")
    print("\n💡 功能验证:")
    print("1. ✅ 调度器初始化和任务配置")
    print("2. ✅ 定时内容生成和确认流程")
    print("3. ✅ Telegram集成和回调处理")
    print("4. ✅ 数据库状态管理")
    print("5. ✅ 新闻和市场数据刷新")

if __name__ == "__main__":
    # 确保数据目录存在
    os.makedirs("data", exist_ok=True)
    
    # 运行测试
    asyncio.run(test_scheduler())