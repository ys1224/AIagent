#!/usr/bin/env python3
"""
快速测试Market Data Agent（减少API调用）
"""

import asyncio
import sys
import os
import logging
import yaml

# 添加src目录到Python路径
sys.path.insert(0, 'src')

from crypto_agent.utils.database import CryptoDatabase
from crypto_agent.agents.market_data import MarketDataAgent

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

async def test_market_data_quick():
    """快速测试市场数据Agent"""
    print("=== 快速测试Market Data Agent ===")
    
    # 初始化数据库
    print("\n1. 初始化数据库...")
    db = CryptoDatabase("data/test_crypto_agent.db")
    await db.initialize()
    
    # 加载配置
    print("\n2. 加载配置...")
    with open('config/crypto_agent.yaml', 'r') as f:
        config = yaml.safe_load(f)
    
    # 初始化Market Data Agent
    print("\n3. 初始化Market Data Agent...")
    market_agent = MarketDataAgent(config, db)
    
    try:
        # 只测试BTC和ETH
        print("\n4. 测试BTC价格获取...")
        btc_data = await market_agent.get_coin_data('bitcoin')
        
        if btc_data:
            print(f"✅ BTC数据获取成功:")
            print(f"   价格: ${btc_data['current_price']:,.2f}")
            print(f"   24h变化: {btc_data['price_change_percentage_24h']:+.2f}%")
            if btc_data.get('price_change_percentage_1h'):
                print(f"   1h变化: {btc_data['price_change_percentage_1h']:+.2f}%")
        else:
            print("❌ BTC数据获取失败")
            
        print("\n5. 测试ETH价格获取...")
        eth_data = await market_agent.get_coin_data('ethereum')
        
        if eth_data:
            print(f"✅ ETH数据获取成功:")
            print(f"   价格: ${eth_data['current_price']:,.2f}")
            print(f"   24h变化: {eth_data['price_change_percentage_24h']:+.2f}%")
        
        # 测试信号生成
        if btc_data:
            print("\n6. 测试BTC信号分析...")
            btc_signal = market_agent._analyze_price_change('bitcoin', btc_data)
            
            if btc_signal:
                signal_text = market_agent.format_price_change_text(btc_signal)
                print(f"✅ BTC异动信号: {signal_text}")
            else:
                print("✅ BTC无异动信号（变化幅度未达阈值）")
                
        if eth_data:
            print("\n7. 测试ETH信号分析...")
            eth_signal = market_agent._analyze_price_change('ethereum', eth_data)
            
            if eth_signal:
                signal_text = market_agent.format_price_change_text(eth_signal)
                print(f"✅ ETH异动信号: {signal_text}")
            else:
                print("✅ ETH无异动信号（变化幅度未达阈值）")
        
        # 测试缓存
        print("\n8. 测试缓存机制...")
        print("再次获取BTC数据（应使用缓存）...")
        cached_btc = await market_agent.get_coin_data('bitcoin', use_cache=True)
        
        if cached_btc and btc_data:
            price_match = abs(cached_btc['current_price'] - btc_data['current_price']) < 0.01
            print(f"✅ 缓存测试: {'通过' if price_match else '失败'}")
            
        # 显示配置信息
        print("\n9. 当前配置:")
        print(f"   BTC/ETH阈值 - 24h: ±{market_agent.thresholds['btc_eth']['change_24h']}%, 1h: ±{market_agent.thresholds['btc_eth']['change_1h']}%")
        print(f"   其他币种阈值 - 24h: ±{market_agent.thresholds['top20']['change_24h']}%, 1h: ±{market_agent.thresholds['top20']['change_1h']}%")
        print(f"   API限流间隔: {market_agent.api_call_interval}秒")
        
        print("\n10. 数据库统计:")
        stats = await db.get_stats()
        print(f"   价格缓存记录: {stats.get('price_cache_count', 0)}")
        
    except Exception as e:
        print(f"❌ 测试过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        # 清理资源
        await market_agent.cleanup()
        await db.close()
        
    print("\n=== Market Data Agent快速测试完成 ===")

if __name__ == "__main__":
    # 确保数据目录存在
    os.makedirs("data", exist_ok=True)
    
    # 运行测试
    asyncio.run(test_market_data_quick())