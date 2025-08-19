#!/usr/bin/env python3
"""
测试深度洞察模式 - 排除BTC/ETH，专注有价值内容
"""

import asyncio
import sys
import os
import logging

# 添加src目录到Python路径
sys.path.insert(0, 'src')

from crypto_agent.utils.database import CryptoDatabase
from crypto_agent.agents.market_data import MarketDataAgent
from crypto_agent.agents.content_generator import ContentGeneratorAgent

# 配置日志
logging.basicConfig(level=logging.INFO)

async def test_deep_insights():
    """测试深度洞察模式"""
    print("=== 测试深度洞察模式 ===")
    print("🎯 专注模式: 排除BTC/ETH常规价格变动，聚焦有价值异动")
    
    # 初始化数据库
    db = CryptoDatabase("data/test_deep_insights.db")
    await db.initialize()
    
    try:
        # 加载配置
        import yaml
        with open('config/crypto_agent.yaml', 'r') as f:
            agent_config = yaml.safe_load(f)
        
        # 显示配置信息
        market_focus = agent_config.get('content', {}).get('market_focus', {})
        exclude_coins = market_focus.get('exclude_coins', [])
        threshold = market_focus.get('altcoin_threshold', {})
        
        print(f"\n📋 配置信息:")
        print(f"   排除主流币: {exclude_coins}")
        print(f"   异动阈值: 24h ≥ {threshold.get('change_24h', 15)}%, 1h ≥ {threshold.get('change_1h', 8)}%")
        print(f"   最小市值: ${threshold.get('min_market_cap', 100000000):,}")
        
        # 初始化Market Data Agent
        print("\n1. 初始化Market Data Agent...")
        market_agent = MarketDataAgent(agent_config, db)
        
        print("2. 获取市场异动信号...")
        signals = await market_agent.get_market_signals()
        
        if signals:
            print(f"\n🔍 发现 {len(signals)} 个有价值的市场异动:")
            
            for i, signal in enumerate(signals, 1):
                category = getattr(signal, 'category', 'unknown')
                print(f"\n   {i}. {signal.coin_name} ({signal.coin_id})")
                print(f"      分类: {category}")
                print(f"      24h变化: {signal.change_24h:+.2f}%")
                print(f"      1h变化: {signal.change_1h:+.2f}%")
                print(f"      信号强度: {signal.signal_strength}")
                print(f"      类型: {signal.signal_type}")
        else:
            print("   🤷 当前没有发现符合条件的异动")
            print("   (这很正常，我们设置了较高的阈值来过滤噪音)")
        
        # 测试内容生成
        print("\n3. 测试深度洞察内容生成...")
        content_generator = ContentGeneratorAgent(agent_config, db)
        
        if signals:
            # 使用真实信号生成内容
            print("\n使用真实市场信号生成内容:")
            draft = await content_generator.generate_tweet_draft(
                news_items=[],
                market_signals=signals[:2]  # 取前2个最重要的信号
            )
            
            if draft:
                print(f"\n📝 生成的推文:")
                print(f"   内容: {draft.content}")
                print(f"   标签: {' '.join(draft.hashtags)}")
                print(f"   优先级: {draft.priority}")
            
        # 创建模拟的深度洞察信号进行演示
        print("\n4. 演示不同类型山寨币异动的表达:")
        
        demo_scenarios = [
            {
                "name": "DeFi协议代币暴涨",
                "coin": "Uniswap",
                "category": "defi_protocols", 
                "change": 23.5
            },
            {
                "name": "Layer1公链异动",
                "coin": "Solana", 
                "category": "layer1_chains",
                "change": -18.2
            },
            {
                "name": "AI概念币飞升", 
                "coin": "Fetch AI",
                "category": "ai_data_tokens",
                "change": 31.7
            },
            {
                "name": "Meme币疯狂",
                "coin": "PEPE",
                "category": "meme_tokens", 
                "change": 45.8
            }
        ]
        
        from crypto_agent.agents.market_data import PriceSignal
        
        for scenario in demo_scenarios:
            print(f"\n--- {scenario['name']} ---")
            
            # 创建模拟信号
            mock_signal = PriceSignal(
                coin_id=scenario['coin'].lower().replace(' ', '-'),
                coin_name=scenario['coin'],
                current_price=1.0,
                change_24h=scenario['change'],
                change_1h=scenario['change'] / 3,
                volume_24h=50000000,
                signal_strength='strong',
                signal_type='pump' if scenario['change'] > 0 else 'dump',
                threshold_triggered='both'
            )
            
            # 添加分类属性
            mock_signal.category = scenario['category']
            
            # 生成内容
            draft = await content_generator.generate_tweet_draft(
                news_items=[],
                market_signals=[mock_signal]
            )
            
            if draft:
                print(f"   📱 推文: {draft.content}")
        
        print("\n✅ 深度洞察模式测试完成")
        
        print("\n💡 改进效果总结:")
        print("1. ✅ 过滤BTC/ETH噪音 - 专注有价值异动")
        print("2. ✅ 提高异动阈值 - 只关注真正大幅变化 (15%+)")  
        print("3. ✅ 分类特色表达 - 针对不同币种类型的专业点评")
        print("4. ✅ 市值门槛 - 过滤小币种操纵风险 (≥1亿美元)")
        print("5. ✅ 深度洞察 - 从价格波动转向行业趋势分析")
        
    except Exception as e:
        print(f"❌ 测试错误: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        await db.close()

if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    asyncio.run(test_deep_insights())