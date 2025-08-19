#!/usr/bin/env python3
"""
深度洞察模式演示 - 不依赖API调用
"""

import asyncio
import sys
import os

# 添加src目录到Python路径
sys.path.insert(0, 'src')

from crypto_agent.utils.database import CryptoDatabase
from crypto_agent.agents.market_data import PriceSignal
from crypto_agent.agents.content_generator import ContentGeneratorAgent

async def demo_deep_insights():
    """演示深度洞察模式的效果"""
    print("=== 深度洞察模式演示 ===")
    print("🎯 专注有价值内容，排除BTC/ETH噪音")
    
    # 初始化数据库
    db = CryptoDatabase("data/test_demo.db")
    await db.initialize()
    
    try:
        # 加载配置
        import yaml
        with open('config/crypto_agent.yaml', 'r') as f:
            agent_config = yaml.safe_load(f)
        
        # 显示新配置
        market_focus = agent_config.get('content', {}).get('market_focus', {})
        print(f"\n📋 新配置策略:")
        print(f"   ❌ 排除币种: {market_focus.get('exclude_coins', [])}")
        print(f"   📈 异动阈值: 24h≥{market_focus.get('altcoin_threshold', {}).get('change_24h', 15)}% (vs 旧版2%)")
        print(f"   💰 市值门槛: ${market_focus.get('altcoin_threshold', {}).get('min_market_cap', 100000000):,} (1亿美元)")
        
        # 初始化内容生成器
        content_generator = ContentGeneratorAgent(agent_config, db)
        
        print("\n🔄 对比演示：同样异动，新旧版本的处理差异")
        
        comparison_cases = [
            {
                "desc": "BTC +3.2% 日常波动",
                "old_result": "会生成推文：'比特币上涨3.2%，市场反应积极 #Bitcoin'",
                "new_result": "直接忽略 - 太常见，没有话题价值",
                "coin_data": None  # 不生成内容
            },
            {
                "desc": "ETH -2.8% 普通回调", 
                "old_result": "会生成推文：'以太坊下跌2.8%，注意风险管理'",
                "new_result": "直接忽略 - 交易所都有实时数据",
                "coin_data": None
            },
            {
                "desc": "UNI (Uniswap) +18.5% DeFi异动",
                "old_result": "旧版可能忽略或简单提及价格",
                "new_result": "重点关注 - 有深度价值",
                "coin_data": {
                    "coin_id": "uniswap",
                    "coin_name": "Uniswap", 
                    "change": 18.5,
                    "category": "defi_protocols"
                }
            },
            {
                "desc": "SOL (Solana) -22.1% 生态震荡",
                "old_result": "简单提及价格变化",
                "new_result": "深度分析 - 公链竞争话题",
                "coin_data": {
                    "coin_id": "solana",
                    "coin_name": "Solana",
                    "change": -22.1, 
                    "category": "layer1_chains"
                }
            },
            {
                "desc": "FET (Fetch AI) +31.7% AI概念爆发",
                "old_result": "可能被忽略",
                "new_result": "热点捕捉 - AI+Crypto概念",
                "coin_data": {
                    "coin_id": "fetch-ai",
                    "coin_name": "Fetch AI",
                    "change": 31.7,
                    "category": "ai_data_tokens"
                }
            }
        ]
        
        for i, case in enumerate(comparison_cases, 1):
            print(f"\n--- 案例 {i}: {case['desc']} ---")
            print(f"🟥 旧版处理: {case['old_result']}")
            print(f"🟩 新版处理: {case['new_result']}")
            
            if case['coin_data']:
                # 生成新版本的推文内容
                signal = PriceSignal(
                    coin_id=case['coin_data']['coin_id'],
                    coin_name=case['coin_data']['coin_name'],
                    current_price=1.0,
                    change_24h=case['coin_data']['change'],
                    change_1h=case['coin_data']['change'] / 3,
                    volume_24h=100000000,
                    signal_strength='strong' if abs(case['coin_data']['change']) > 20 else 'medium',
                    signal_type='pump' if case['coin_data']['change'] > 0 else 'dump',
                    threshold_triggered='24h'
                )
                
                # 添加分类
                signal.category = case['coin_data']['category']
                
                draft = await content_generator.generate_tweet_draft(
                    news_items=[],
                    market_signals=[signal]
                )
                
                if draft:
                    print(f"💬 实际生成: {draft.content}")
        
        print("\n🎯 深度洞察模式的核心价值:")
        print("1. ✅ 噪音过滤 - BTC/ETH日常波动不再干扰内容质量")
        print("2. ✅ 话题挖掘 - 专注DeFi、L1、AI等有深度的行业动态") 
        print("3. ✅ 专业表达 - 针对不同赛道的专业见解和观点")
        print("4. ✅ 用户价值 - 提供交易所看不到的深度洞察")
        print("5. ✅ IP差异化 - 从价格播报员转向行业观察员")
        
        print(f"\n📊 内容策略转变:")
        print(f"   从: 'BTC涨了3%' (人人都知道)")
        print(f"   到: 'DeFi协议代币集体异动，去中心化金融创新活跃' (有洞察)")
        
    except Exception as e:
        print(f"❌ 演示错误: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        await db.close()

if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    asyncio.run(demo_deep_insights())