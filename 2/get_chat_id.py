#!/usr/bin/env python3
"""
获取Telegram Chat ID的工具
"""

import asyncio
import os
import logging
from telegram import Bot

# 配置日志
logging.basicConfig(level=logging.INFO)

async def get_chat_id():
    """获取最近的消息来找到Chat ID"""
    
    token = "8404642712:AAGZXn8Z7p-GRSJKeuahQ6FbQAiND3US0Nk"
    
    try:
        bot = Bot(token)
        
        print("🤖 正在检查Bot状态...")
        bot_info = await bot.get_me()
        print(f"✅ Bot信息: @{bot_info.username} ({bot_info.first_name})")
        
        print("\n📨 获取最新更新...")
        updates = await bot.get_updates()
        
        if updates:
            print(f"找到 {len(updates)} 个更新:")
            
            for update in updates[-5:]:  # 显示最近5个更新
                if update.message:
                    chat_id = update.message.chat.id
                    user = update.message.from_user
                    text = update.message.text
                    date = update.message.date
                    
                    print(f"\n📋 消息详情:")
                    print(f"   Chat ID: {chat_id}")
                    print(f"   用户: {user.first_name} (@{user.username if user.username else 'N/A'})")
                    print(f"   消息: {text}")
                    print(f"   时间: {date}")
                    print(f"   ✅ 你的Chat ID是: {chat_id}")
                    
            # 显示设置命令
            latest_chat_id = updates[-1].message.chat.id if updates[-1].message else None
            if latest_chat_id:
                print(f"\n🔧 请执行以下命令设置环境变量:")
                print(f"export TELEGRAM_CHAT_ID='{latest_chat_id}'")
                
                # 也可以更新.env文件
                print(f"\n💡 或者更新.env文件:")
                print(f"TELEGRAM_CHAT_ID={latest_chat_id}")
                
        else:
            print("❌ 没有找到任何消息")
            print("\n💬 请先执行以下步骤:")
            print("1. 在Telegram中搜索 @Tuotuo94_bot")
            print("2. 点击Start或发送 /start")
            print("3. 发送任意消息")
            print("4. 然后重新运行此脚本")
            
    except Exception as e:
        print(f"❌ 错误: {e}")
        
if __name__ == "__main__":
    asyncio.run(get_chat_id())