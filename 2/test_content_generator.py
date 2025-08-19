#!/usr/bin/env python3
"""
测试Content Generator Agent
"""

import asyncio
import sys
import os
import logging
import yaml
from datetime import datetime

# 添加src目录到Python路径
sys.path.insert(0, 'src')

from crypto_agent.utils.database import CryptoDatabase, NewsItem
from crypto_agent.agents.content_generator import ContentGeneratorAgent
from crypto_agent.agents.market_data import PriceSignal

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

def create_mock_news() -> list:
    """创建模拟新闻数据"""
    return [
        NewsItem(
            title="SEC Approves Bitcoin ETF Applications from Major Financial Institutions",
            content="The U.S. Securities and Exchange Commission has approved several Bitcoin ETF applications...",
            source="coindesk",
            url="https://example.com/1",
            published_at=datetime.now(),
            keywords=["high:regulatory:SEC", "high:regulatory:ETF", "low:general:bitcoin"],
            priority_score=250
        ),
        NewsItem(
            title="Ethereum Restaking Protocol EigenLayer Reaches $10B TVL Milestone",
            content="EigenLayer, the leading restaking protocol on Ethereum, has surpassed $10 billion in total value locked...",
            source="theblock",
            url="https://example.com/2",
            published_at=datetime.now(),
            keywords=["high:restaking:eigenlayer", "high:restaking:restaking", "medium:ethereum:ethereum"],
            priority_score=245
        ),
        NewsItem(
            title="DeFi Yields Surge as Institutional Interest Grows in Liquid Staking",
            content="Decentralized finance yields have increased significantly as institutional investors...",
            source="cointelegraph",
            url="https://example.com/3",
            published_at=datetime.now(),
            keywords=["medium:defi:defi", "medium:institutional:institutional", "high:restaking:lrt"],
            priority_score=220
        )
    ]

def create_mock_signals() -> list:
    """创建模拟市场信号"""
    return [
        PriceSignal(
            coin_id="ethereum",
            coin_name="Ethereum",
            current_price=4555.36,
            change_24h=2.14,
            change_1h=0.8,
            volume_24h=15000000000,
            signal_strength="medium",
            signal_type="pump",
            threshold_triggered="24h"
        ),
        PriceSignal(
            coin_id="bitcoin",
            coin_name="Bitcoin",
            current_price=118450.0,
            change_24h=0.63,
            change_1h=-0.2,
            volume_24h=20000000000,
            signal_strength="weak",
            signal_type="neutral",
            threshold_triggered="none"
        )
    ]

async def test_content_generator():
    """测试内容生成Agent"""
    print("=== 测试Content Generator Agent ===")
    
    # 初始化数据库
    print("\n1. 初始化数据库...")
    db = CryptoDatabase("data/test_crypto_agent.db")
    await db.initialize()
    
    # 加载配置
    print("\n2. 加载配置...")
    with open('config/crypto_agent.yaml', 'r') as f:
        config = yaml.safe_load(f)
    
    # 初始化Content Generator
    print("\n3. 初始化Content Generator...")
    content_agent = ContentGeneratorAgent(config, db)
    
    try:
        # 创建测试数据
        mock_news = create_mock_news()
        mock_signals = create_mock_signals()
        
        print(f"\n4. 测试数据准备:")
        print(f"   模拟新闻: {len(mock_news)} 条")
        print(f"   模拟信号: {len(mock_signals)} 个")
        
        # 测试合规检查
        print("\n5. 测试合规检查...")
        
        # 违规文本测试
        bad_text = "强烈建议买入比特币，这是绝佳的投资机会！guaranteed returns!"
        compliance_result = content_agent.check_compliance(bad_text)
        
        print(f"违规检测:")
        print(f"   原文: {bad_text}")
        print(f"   合规: {'✅' if compliance_result.is_compliant else '❌'}")
        print(f"   违规项: {compliance_result.violations}")
        print(f"   修正后: {compliance_result.corrected_text}")
        print(f"   建议: {compliance_result.suggestions}")
        
        # 合规文本测试
        good_text = "市场正在关注比特币ETF最新动态，数据显示价格上涨2.1% #Bitcoin #DYOR"
        compliance_good = content_agent.check_compliance(good_text)
        print(f"\n合规文本:")
        print(f"   原文: {good_text}")
        print(f"   合规: {'✅' if compliance_good.is_compliant else '❌'}")
        
        # 测试内容生成 - 只有新闻
        print("\n6. 测试内容生成（仅新闻）...")
        news_only_draft = await content_agent.generate_tweet_draft(mock_news[:1])
        
        print(f"✅ 新闻推文生成成功:")
        print(content_agent.format_draft_for_display(news_only_draft))
        
        # 测试内容生成 - 新闻+市场信号
        print("\n7. 测试内容生成（新闻+市场信号）...")
        full_draft = await content_agent.generate_tweet_draft(mock_news[:2], mock_signals[:1])
        
        print(f"✅ 完整推文生成成功:")
        print(content_agent.format_draft_for_display(full_draft))
        
        # 测试不同类型的新闻
        print("\n8. 测试监管类新闻...")
        regulatory_draft = await content_agent.generate_tweet_draft([mock_news[0]])  # SEC ETF新闻
        print(f"监管新闻模板: {regulatory_draft.content[:100]}...")
        
        print("\n9. 测试DeFi类新闻...")
        defi_draft = await content_agent.generate_tweet_draft([mock_news[2]], mock_signals[:1])  # DeFi新闻
        print(f"DeFi新闻模板: {defi_draft.content[:100]}...")
        
        # 测试Thread拆分
        print("\n10. 测试长内容Thread拆分...")
        long_content = "这是一个非常长的推文内容，包含了大量的信息和细节，需要拆分成多个部分来发布。" * 5
        thread_parts = content_agent._split_into_thread(long_content, max_length=280)
        
        print(f"✅ Thread拆分测试:")
        print(f"   原长度: {len(long_content)} 字符")
        print(f"   拆分为: {len(thread_parts)} 部分")
        for i, part in enumerate(thread_parts):
            print(f"   {i+1}. {part[:50]}... (长度: {len(part)})")
            
        # 测试草稿保存
        print("\n11. 测试草稿保存...")
        scheduled_time = datetime.now()
        draft_id = await content_agent.save_draft(full_draft, scheduled_time)
        
        if draft_id > 0:
            print(f"✅ 草稿保存成功，ID: {draft_id}")
            
            # 从数据库验证
            pending_tweets = await db.get_pending_tweets()
            print(f"   待确认推文数量: {len(pending_tweets)}")
        else:
            print("❌ 草稿保存失败")
            
        # 测试每日内容生成
        print("\n12. 测试每日内容生成...")
        
        # 先将模拟新闻添加到数据库
        for news in mock_news:
            await db.add_news_item(news)
            
        daily_drafts = await content_agent.generate_daily_content(news_count=3)
        
        print(f"✅ 每日内容生成:")
        print(f"   生成草稿数量: {len(daily_drafts)}")
        
        if daily_drafts:
            print("   第一条草稿预览:")
            print(f"   {daily_drafts[0].content[:100]}...")
            
        # 测试标签生成
        print("\n13. 测试标签生成...")
        hashtags = content_agent._generate_hashtags(mock_news, mock_signals)
        print(f"✅ 生成标签: {hashtags}")
        
        # 测试优先级计算
        print("\n14. 测试优先级计算...")
        priority = content_agent._calculate_content_priority(mock_news[:2], mock_signals[:1])
        print(f"✅ 内容优先级: {priority}")
        
    except Exception as e:
        print(f"❌ 测试过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        # 清理资源
        await db.close()
        
    print("\n=== Content Generator Agent测试完成 ===")

if __name__ == "__main__":
    # 确保数据目录存在
    os.makedirs("data", exist_ok=True)
    
    # 运行测试
    asyncio.run(test_content_generator())