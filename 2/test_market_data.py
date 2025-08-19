#!/usr/bin/env python3
"""
测试Market Data Agent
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

async def test_market_data_agent():
    """测试市场数据Agent"""
    print("=== 测试Market Data Agent ===")
    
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
        # 测试单个币种数据获取
        print("\n4. 测试BTC价格获取...")
        btc_data = await market_agent.get_coin_data('bitcoin')
        
        if btc_data:
            print(f"✅ BTC数据获取成功:")
            print(f"   价格: ${btc_data['current_price']:,.2f}")
            print(f"   24h变化: {btc_data['price_change_percentage_24h']:+.2f}%")
            if btc_data.get('price_change_percentage_1h'):
                print(f"   1h变化: {btc_data['price_change_percentage_1h']:+.2f}%")
            print(f"   24h交易量: ${btc_data['total_volume']:,.0f}")
        else:
            print("❌ BTC数据获取失败")
            
        # 测试ETH数据
        print("\n5. 测试ETH价格获取...")
        eth_data = await market_agent.get_coin_data('ethereum')
        
        if eth_data:
            print(f"✅ ETH数据获取成功:")
            print(f"   价格: ${eth_data['current_price']:,.2f}")
            print(f"   24h变化: {eth_data['price_change_percentage_24h']:+.2f}%")
        
        # 测试批量获取
        print("\n6. 测试批量币种数据获取...")
        test_coins = ['bitcoin', 'ethereum', 'solana', 'bnb', 'xrp']
        batch_data = await market_agent.get_multiple_coins_data(test_coins)
        
        print(f"✅ 批量获取成功，获取到 {len(batch_data)} 个币种数据:")
        for coin_id, data in batch_data.items():
            display_name = market_agent._get_coin_display_name(coin_id)
            price = data['current_price']
            change_24h = data['price_change_percentage_24h']
            print(f"   {display_name}: ${price:,.2f} ({change_24h:+.2f}%)")
            
        # 测试BTC/ETH特殊状态
        print("\n7. 测试BTC/ETH状态...")
        btc_eth_status = await market_agent.get_btc_eth_status()
        
        for coin_id, status in btc_eth_status.items():
            coin_name = market_agent._get_coin_display_name(coin_id)
            print(f"✅ {coin_name}状态:")
            print(f"   价格: ${status['price']:,.2f}")
            print(f"   24h: {status['change_24h']:+.2f}%")
            print(f"   1h: {status['change_1h'] or 0:+.2f}%")
            print(f"   异动信号: {'是' if status['has_signal'] else '否'}")
            
        # 测试市场异动信号检测
        print("\n8. 测试市场异动信号...")
        signals = await market_agent.get_market_signals()
        
        print(f"✅ 检测到 {len(signals)} 个异动信号:")
        
        if signals:
            for i, signal in enumerate(signals[:5]):  # 显示前5个
                signal_text = market_agent.format_price_change_text(signal)
                print(f"   {i+1}. [{signal.signal_strength.upper()}] {signal_text}")
                print(f"      触发阈值: {signal.threshold_triggered}")
        else:
            print("   当前市场相对平静，无显著异动")
            
        # 测试市场摘要
        print("\n9. 获取市场摘要...")
        summary = await market_agent.get_market_summary()
        
        if summary:
            print(f"✅ 市场摘要:")
            print(f"   异动信号总数: {summary.get('total_signals', 0)}")
            print(f"   上涨信号: {summary.get('pump_count', 0)}")
            print(f"   下跌信号: {summary.get('dump_count', 0)}")
            print(f"   强信号数: {summary.get('strong_signals_count', 0)}")
            
            btc_status = summary.get('btc_status', {})
            if btc_status:
                print(f"   BTC: ${btc_status.get('price', 0):,.2f} ({btc_status.get('change_24h', 0):+.2f}%)")
                
            eth_status = summary.get('eth_status', {})
            if eth_status:
                print(f"   ETH: ${eth_status.get('price', 0):,.2f} ({eth_status.get('change_24h', 0):+.2f}%)")
                
        # 测试缓存机制
        print("\n10. 测试缓存机制...")
        print("第一次调用（应该调用API）...")
        start_time = asyncio.get_event_loop().time()
        fresh_data = await market_agent.get_coin_data('bitcoin', use_cache=False)
        first_call_time = asyncio.get_event_loop().time() - start_time
        
        print("第二次调用（应该使用缓存）...")
        start_time = asyncio.get_event_loop().time()
        cached_data = await market_agent.get_coin_data('bitcoin', use_cache=True)
        second_call_time = asyncio.get_event_loop().time() - start_time
        
        print(f"✅ 缓存测试:")
        print(f"   API调用耗时: {first_call_time:.2f}秒")
        print(f"   缓存调用耗时: {second_call_time:.2f}秒")
        print(f"   数据一致性: {'通过' if fresh_data['current_price'] == cached_data['current_price'] else '失败'}")
        
    except Exception as e:
        print(f"❌ 测试过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        # 清理资源
        await market_agent.cleanup()
        await db.close()
        
    print("\n=== Market Data Agent测试完成 ===")

if __name__ == "__main__":
    # 确保数据目录存在
    os.makedirs("data", exist_ok=True)
    
    # 运行测试
    asyncio.run(test_market_data_agent())