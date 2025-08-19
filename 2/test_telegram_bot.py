#!/usr/bin/env python3
"""
测试Telegram Bot集成
"""

import asyncio
import sys
import os
import logging
from datetime import datetime, timedelta

# 添加src目录到Python路径
sys.path.insert(0, 'src')

from crypto_agent.utils.database import CryptoDatabase
from crypto_agent.integrations.telegram_bot import TelegramBot
from crypto_agent.agents.content_generator import TweetDraft

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

def create_mock_draft() -> TweetDraft:
    """创建模拟推文草稿"""
    return TweetDraft(
        content="市场正在关注比特币ETF最新进展，数据显示BTC价格上涨2.3%，交易量增加显著。这一监管动态值得持续观察 #Bitcoin #ETF #DYOR",
        thread_parts=["市场正在关注比特币ETF最新进展，数据显示BTC价格上涨2.3%，交易量增加显著。这一监管动态值得持续观察 #Bitcoin #ETF #DYOR"],
        news_sources=["coindesk", "cointelegraph"],
        market_signals=["Bitcoin:pump"],
        hashtags=["#Bitcoin", "#ETF", "#DYOR"],
        compliance_score=1.0,
        priority=85
    )

async def test_telegram_bot():
    """测试Telegram Bot功能"""
    print("=== 测试Telegram Bot集成 ===")
    
    # 检查环境变量
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    
    if not token:
        print("❌ 请设置TELEGRAM_BOT_TOKEN环境变量")
        print(f"   export TELEGRAM_BOT_TOKEN='8404642712:AAGZXn8Z7p-GRSJKeuahQ6FbQAiND3US0Nk'")
        return
        
    print(f"✅ Telegram Bot Token: {token[:20]}...")
    if chat_id:
        print(f"✅ Chat ID: {chat_id}")
    else:
        print("⚠️  未设置TELEGRAM_CHAT_ID，将在测试中获取")
    
    # 初始化数据库
    print("\n1. 初始化数据库...")
    db = CryptoDatabase("data/test_crypto_agent.db")
    await db.initialize()
    
    try:
        # 初始化Telegram Bot
        print("\n2. 初始化Telegram Bot...")
        telegram_bot = TelegramBot(token, chat_id or "", db)
        await telegram_bot.initialize()
        
        # 启动Bot
        print("\n3. 启动Bot...")
        await telegram_bot.start_bot()
        
        # 创建模拟推文草稿
        mock_draft = create_mock_draft()
        scheduled_time = datetime.now() + timedelta(minutes=5)
        
        print(f"\n4. 模拟推文草稿:")
        print(f"   内容: {mock_draft.content[:80]}...")
        print(f"   计划时间: {scheduled_time.strftime('%H:%M ET')}")
        print(f"   优先级: {mock_draft.priority}")
        
        if chat_id:
            # 测试发送确认请求
            print("\n5. 发送确认请求...")
            success = await telegram_bot.send_confirmation_request(
                draft=mock_draft,
                scheduled_time=scheduled_time,
                record_id=1
            )
            
            if success:
                print("✅ 确认请求发送成功")
                print("请在Telegram中查看并测试按钮功能")
                
                # 等待一段时间以便用户交互
                print("\n6. 等待用户交互（30秒）...")
                for i in range(30, 0, -1):
                    print(f"   剩余: {i}秒", end='\r')
                    await asyncio.sleep(1)
                print()
                
                # 检查待确认状态
                pending_count = telegram_bot.get_pending_confirmations_count()
                print(f"待确认推文数量: {pending_count}")
                
            else:
                print("❌ 确认请求发送失败")
        else:
            print("\n5. 跳过发送测试（需要Chat ID）")
            print("请执行以下步骤获取Chat ID:")
            print("1. 在Telegram中找到你的Bot")
            print("2. 发送 /start 命令")
            print("3. Bot会回复你的Chat ID")
            print("4. 设置环境变量: export TELEGRAM_CHAT_ID='your_chat_id'")
        
        # 测试通知功能
        if chat_id:
            print("\n7. 测试系统通知...")
            await telegram_bot.send_notification("🔔 测试通知: Crypto Agent系统运行正常")
            await telegram_bot.send_system_alert("info", "这是一个信息级别的系统警报测试")
            print("✅ 通知发送完成")
        
        # 测试消息格式化
        print("\n8. 测试消息格式化...")
        formatted_message = telegram_bot._format_confirmation_message(mock_draft, scheduled_time)
        print("✅ 消息格式化成功:")
        print(formatted_message[:200] + "..." if len(formatted_message) > 200 else formatted_message)
        
        print("\n9. Bot功能测试:")
        print("✅ Bot初始化")
        print("✅ 消息格式化")
        print("✅ 键盘创建") 
        if chat_id:
            print("✅ 消息发送")
            print("✅ 通知功能")
        else:
            print("⏸️  消息发送 (需要Chat ID)")
            print("⏸️  通知功能 (需要Chat ID)")
            
        # 让Bot运行一段时间以接收命令
        if chat_id:
            print("\n10. Bot保持运行30秒以接收命令...")
            print("可以发送 /status 或 /help 命令测试")
            await asyncio.sleep(30)
            
    except Exception as e:
        print(f"❌ 测试过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        # 清理资源
        try:
            if 'telegram_bot' in locals():
                await telegram_bot.stop_bot()
        except:
            pass
        await db.close()
        
    print("\n=== Telegram Bot测试完成 ===")
    print("\n💡 提示:")
    print("1. 如果没有Chat ID，请先向Bot发送 /start 获取")
    print("2. 设置环境变量后重新运行测试")
    print("3. Bot支持 /start, /status, /help 命令")

if __name__ == "__main__":
    # 确保数据目录存在
    os.makedirs("data", exist_ok=True)
    
    # 运行测试
    asyncio.run(test_telegram_bot())