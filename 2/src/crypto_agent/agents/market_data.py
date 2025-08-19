"""
市场数据Agent
负责CoinGecko API调用、价格阈值检测、异动信号生成
"""

import asyncio
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

from pycoingecko import CoinGeckoAPI
from ..utils.database import CryptoDatabase

logger = logging.getLogger(__name__)

@dataclass
class PriceSignal:
    """价格异动信号"""
    coin_id: str
    coin_name: str
    current_price: float
    change_24h: float
    change_1h: float
    volume_24h: float
    signal_strength: str  # 'strong', 'medium', 'weak'
    signal_type: str  # 'pump', 'dump', 'neutral'
    threshold_triggered: str  # '24h', '1h', 'both'

class MarketDataAgent:
    """市场数据Agent"""
    
    def __init__(self, config: Dict, database: CryptoDatabase):
        self.config = config
        self.database = database
        self.coingecko = CoinGeckoAPI()
        self.last_api_call = 0
        self.api_call_interval = 6  # 秒，用于限流
        
        # 加载配置的阈值
        self.thresholds = config.get('content', {}).get('market_threshold', {
            'btc_eth': {'change_24h': 2.0, 'change_1h': 1.0},
            'top20': {'change_24h': 3.0, 'change_1h': 1.5}
        })
        
        # Top 20币种列表（按市值）
        self.top_coins = [
            'bitcoin', 'ethereum', 'tether', 'solana', 'bnb', 'xrp', 'steth',
            'usdc', 'cardano', 'dogecoin', 'avalanche-2', 'tron', 'polkadot',
            'chainlink', 'polygon', 'internet-computer', 'uniswap', 'litecoin',
            'kaspa', 'ethereum-classic'
        ]
        
    async def _rate_limit(self):
        """API调用限流"""
        now = time.time()
        elapsed = now - self.last_api_call
        
        if elapsed < self.api_call_interval:
            sleep_time = self.api_call_interval - elapsed
            await asyncio.sleep(sleep_time)
            
        self.last_api_call = time.time()
        
    async def get_coin_data(self, coin_id: str, use_cache: bool = True) -> Optional[Dict]:
        """获取单个币种数据"""
        try:
            # 先检查缓存
            if use_cache:
                cached_data = await self.database.get_cached_price(
                    coin_id, 
                    max_age_seconds=self.config.get('apis', {}).get('coingecko', {}).get('cache_ttl', 300)
                )
                if cached_data:
                    logger.debug(f"Using cached data for {coin_id}")
                    return cached_data
            
            # API限流
            await self._rate_limit()
            
            # 调用CoinGecko API
            data = self.coingecko.get_price(
                ids=coin_id,
                vs_currencies='usd',
                include_24hr_change=True,
                include_1h_change=True,
                include_24hr_vol=True,
                include_market_cap=True
            )
            
            if coin_id not in data:
                logger.warning(f"No data returned for {coin_id}")
                return None
                
            coin_data = data[coin_id]
            
            # 缓存数据
            await self.database.cache_price_data(coin_id, coin_data)
            
            logger.debug(f"Fetched fresh data for {coin_id}: ${coin_data.get('usd', 0)}")
            return {
                'current_price': coin_data.get('usd'),
                'price_change_percentage_24h': coin_data.get('usd_24h_change'),
                'price_change_percentage_1h': coin_data.get('usd_1h_change'),
                'total_volume': coin_data.get('usd_24h_vol'),
                'market_cap': coin_data.get('usd_market_cap')
            }
            
        except Exception as e:
            logger.error(f"Error fetching data for {coin_id}: {e}")
            return None
            
    async def get_multiple_coins_data(self, coin_ids: List[str], use_cache: bool = True) -> Dict[str, Dict]:
        """批量获取多个币种数据"""
        try:
            results = {}
            
            # 分批处理，避免API限制
            batch_size = 5
            for i in range(0, len(coin_ids), batch_size):
                batch = coin_ids[i:i + batch_size]
                
                # 并发获取每个币种的数据
                tasks = [self.get_coin_data(coin_id, use_cache) for coin_id in batch]
                batch_results = await asyncio.gather(*tasks, return_exceptions=True)
                
                for coin_id, result in zip(batch, batch_results):
                    if isinstance(result, Exception):
                        logger.error(f"Error for {coin_id}: {result}")
                        continue
                    elif result:
                        results[coin_id] = result
                        
                # 批次间短暂延迟
                if i + batch_size < len(coin_ids):
                    await asyncio.sleep(1)
                    
            logger.info(f"Fetched data for {len(results)}/{len(coin_ids)} coins")
            return results
            
        except Exception as e:
            logger.error(f"Error in batch fetch: {e}")
            return {}
            
    def _analyze_price_change(self, coin_id: str, data: Dict) -> Optional[PriceSignal]:
        """分析价格变动并生成信号"""
        try:
            current_price = data.get('current_price')
            change_24h = data.get('price_change_percentage_24h')
            change_1h = data.get('price_change_percentage_1h')
            volume_24h = data.get('total_volume')
            
            if current_price is None or change_24h is None:
                return None
                
            # 确定阈值
            if coin_id in ['bitcoin', 'ethereum']:
                thresholds = self.thresholds['btc_eth']
            else:
                thresholds = self.thresholds['top20']
                
            # 检查是否达到阈值
            threshold_24h = abs(change_24h) >= thresholds['change_24h']
            threshold_1h = change_1h is not None and abs(change_1h) >= thresholds['change_1h']
            
            if not (threshold_24h or threshold_1h):
                return None
                
            # 确定信号类型和强度
            max_change = max(abs(change_24h), abs(change_1h or 0))
            
            if max_change >= thresholds['change_24h'] * 2:
                signal_strength = 'strong'
            elif max_change >= thresholds['change_24h'] * 1.5:
                signal_strength = 'medium'
            else:
                signal_strength = 'weak'
                
            # 确定方向
            primary_change = change_1h if threshold_1h else change_24h
            if primary_change > 0:
                signal_type = 'pump'
            else:
                signal_type = 'dump'
                
            # 确定触发的阈值类型
            if threshold_24h and threshold_1h:
                threshold_triggered = 'both'
            elif threshold_1h:
                threshold_triggered = '1h'
            else:
                threshold_triggered = '24h'
                
            return PriceSignal(
                coin_id=coin_id,
                coin_name=self._get_coin_display_name(coin_id),
                current_price=current_price,
                change_24h=change_24h,
                change_1h=change_1h or 0,
                volume_24h=volume_24h or 0,
                signal_strength=signal_strength,
                signal_type=signal_type,
                threshold_triggered=threshold_triggered
            )
            
        except Exception as e:
            logger.error(f"Error analyzing {coin_id}: {e}")
            return None
            
    def _get_coin_display_name(self, coin_id: str) -> str:
        """获取币种显示名称"""
        name_mapping = {
            'bitcoin': 'Bitcoin',
            'ethereum': 'Ethereum',
            'solana': 'Solana',
            'bnb': 'BNB',
            'xrp': 'XRP',
            'cardano': 'Cardano',
            'dogecoin': 'Dogecoin',
            'avalanche-2': 'Avalanche',
            'tron': 'TRON',
            'polkadot': 'Polkadot',
            'chainlink': 'Chainlink',
            'polygon': 'Polygon',
            'uniswap': 'Uniswap',
            'litecoin': 'Litecoin',
            'kaspa': 'Kaspa',
            'ethereum-classic': 'Ethereum Classic'
        }
        return name_mapping.get(coin_id, coin_id.replace('-', ' ').title())
        
    async def get_market_signals(self) -> List[PriceSignal]:
        """获取市场异动信号 - 专注深度洞察，过滤BTC/ETH"""
        try:
            # 检查是否启用过滤模式
            market_focus = self.config.get('content', {}).get('market_focus', {})
            exclude_major = market_focus.get('exclude_major_coins', True)
            exclude_coins = market_focus.get('exclude_coins', ['bitcoin', 'ethereum'])
            
            if exclude_major:
                logger.info("🎯 专注模式: 排除BTC/ETH常规价格变动，聚焦深度洞察")
                return await self._get_filtered_signals(exclude_coins, market_focus)
            else:
                # 原始逻辑 - 包含所有币种
                return await self._get_all_signals()
                
        except Exception as e:
            logger.error(f"Error getting market signals: {e}")
            await self.database.update_component_status(
                component='market_data',
                status='error',
                error_msg=str(e)
            )
            return []
    
    async def _get_filtered_signals(self, exclude_coins: List[str], market_focus: Dict) -> List[PriceSignal]:
        """获取过滤后的市场信号 - 专注有价值的异动"""
        # 获取所有Top币种数据
        all_data = await self.get_multiple_coins_data(self.top_coins[:30])
        
        # 过滤配置
        min_market_cap = market_focus.get('altcoin_threshold', {}).get('min_market_cap', 100000000)
        change_24h_threshold = market_focus.get('altcoin_threshold', {}).get('change_24h', 15.0)
        change_1h_threshold = market_focus.get('altcoin_threshold', {}).get('change_1h', 8.0)
        
        signals = []
        for coin_id, data in all_data.items():
            # 跳过被排除的主流币
            if coin_id.lower() in [c.lower() for c in exclude_coins]:
                logger.debug(f"Skipping {coin_id} - excluded major coin")
                continue
                
            # 检查市值要求
            market_cap = data.get('market_cap', 0)
            if market_cap < min_market_cap:
                continue
                
            # 使用更高阈值分析
            signal = self._analyze_altcoin_movement(coin_id, data, change_24h_threshold, change_1h_threshold)
            if signal:
                # 添加分类信息
                signal.category = self._categorize_coin_by_id(coin_id)
                signals.append(signal)
                logger.info(f"📈 发现有趣异动: {signal.coin_name} ({signal.change_24h:+.1f}%) - {signal.category}")
        
        # 按重要性排序
        signals.sort(key=lambda s: (
            {'strong': 3, 'medium': 2, 'weak': 1}[s.signal_strength],
            max(abs(s.change_24h), abs(s.change_1h))
        ), reverse=True)
        
        logger.info(f"🔍 发现 {len(signals)} 个有价值的市场异动 (排除BTC/ETH)")
        return signals[:5]  # 限制最多5个信号
    
    async def _get_all_signals(self) -> List[PriceSignal]:
        """获取所有信号 - 原始逻辑"""
        all_data = await self.get_multiple_coins_data(self.top_coins[:20])
        
        signals = []
        for coin_id, data in all_data.items():
            signal = self._analyze_price_change(coin_id, data)
            if signal:
                signals.append(signal)
                
        signals.sort(key=lambda s: (
            {'strong': 3, 'medium': 2, 'weak': 1}[s.signal_strength],
            max(abs(s.change_24h), abs(s.change_1h))
        ), reverse=True)
        
        return signals
    
    def _analyze_altcoin_movement(self, coin_id: str, data: Dict, threshold_24h: float, threshold_1h: float) -> Optional[PriceSignal]:
        """分析山寨币异动 - 使用更高阈值"""
        try:
            current_price = data.get('current_price')
            change_24h = data.get('price_change_percentage_24h')
            change_1h = data.get('price_change_percentage_1h')
            volume_24h = data.get('total_volume')
            
            if current_price is None or change_24h is None:
                return None
                
            # 检查是否达到高阈值
            strong_24h = abs(change_24h) >= threshold_24h
            strong_1h = change_1h is not None and abs(change_1h) >= threshold_1h
            
            if not (strong_24h or strong_1h):
                return None
                
            # 确定信号强度
            max_change = max(abs(change_24h), abs(change_1h or 0))
            if max_change >= threshold_24h * 1.5:  # 超过22.5%
                signal_strength = 'strong'
            elif max_change >= threshold_24h:      # 超过15%
                signal_strength = 'medium'
            else:
                signal_strength = 'weak'
                
            # 确定方向和触发类型
            primary_change = change_1h if strong_1h else change_24h
            signal_type = 'pump' if primary_change > 0 else 'dump'
            
            if strong_24h and strong_1h:
                threshold_triggered = 'both'
            elif strong_1h:
                threshold_triggered = '1h'
            else:
                threshold_triggered = '24h'
                
            signal = PriceSignal(
                coin_id=coin_id,
                coin_name=self._get_coin_display_name(coin_id),
                current_price=current_price,
                change_24h=change_24h,
                change_1h=change_1h or 0,
                volume_24h=volume_24h or 0,
                signal_strength=signal_strength,
                signal_type=signal_type,
                threshold_triggered=threshold_triggered
            )
            
            return signal
            
        except Exception as e:
            logger.error(f"Error analyzing altcoin movement for {coin_id}: {e}")
            return None
    
    def _categorize_coin_by_id(self, coin_id: str) -> str:
        """根据币种ID进行分类"""
        coin_id_lower = coin_id.lower()
        
        # DeFi 协议代币
        if coin_id_lower in ['uniswap', 'compound-governance-token', 'aave', 'curve-dao-token', 
                            'sushiswap', 'pancakeswap-token', '1inch', 'yearn-finance']:
            return 'defi_protocols'
            
        # Layer1 公链
        elif coin_id_lower in ['solana', 'cardano', 'avalanche-2', 'near', 'cosmos', 'aptos', 'sui']:
            return 'layer1_chains'
            
        # Layer2 解决方案
        elif coin_id_lower in ['polygon', 'arbitrum', 'optimism', 'immutable-x']:
            return 'layer2_solutions'
            
        # AI/数据代币
        elif coin_id_lower in ['fetch-ai', 'singularitynet', 'ocean-protocol', 'numeraire']:
            return 'ai_data_tokens'
            
        # Meme币
        elif coin_id_lower in ['dogecoin', 'shiba-inu', 'pepe', 'bonk']:
            return 'meme_tokens'
            
        else:
            return 'other_altcoins'
            
    async def get_btc_eth_status(self) -> Dict[str, Dict]:
        """获取BTC和ETH的特殊状态"""
        try:
            data = await self.get_multiple_coins_data(['bitcoin', 'ethereum'])
            
            status = {}
            for coin_id in ['bitcoin', 'ethereum']:
                if coin_id in data:
                    coin_data = data[coin_id]
                    signal = self._analyze_price_change(coin_id, coin_data)
                    
                    status[coin_id] = {
                        'price': coin_data['current_price'],
                        'change_24h': coin_data['price_change_percentage_24h'],
                        'change_1h': coin_data.get('price_change_percentage_1h', 0),
                        'has_signal': signal is not None,
                        'signal': signal.__dict__ if signal else None
                    }
                    
            return status
            
        except Exception as e:
            logger.error(f"Error getting BTC/ETH status: {e}")
            return {}
            
    def format_price_change_text(self, signal: PriceSignal) -> str:
        """格式化价格变动文本"""
        try:
            direction = "上涨" if signal.signal_type == 'pump' else "下跌"
            strength_text = {
                'strong': '大幅',
                'medium': '显著', 
                'weak': '轻微'
            }[signal.signal_strength]
            
            # 主要变动数据
            if signal.threshold_triggered == '1h':
                main_change = f"1小时{direction}{abs(signal.change_1h):.1f}%"
                secondary = f"24小时{signal.change_24h:+.1f}%"
            else:
                main_change = f"24小时{direction}{abs(signal.change_24h):.1f}%"
                secondary = f"1小时{signal.change_1h:+.1f}%" if signal.change_1h != 0 else ""
                
            # 价格信息
            price_text = f"现价${signal.current_price:,.2f}"
            
            # 组合文本
            if secondary:
                return f"{signal.coin_name}{strength_text}{main_change}({secondary})，{price_text}"
            else:
                return f"{signal.coin_name}{strength_text}{main_change}，{price_text}"
                
        except Exception as e:
            logger.error(f"Error formatting price text for {signal.coin_id}: {e}")
            return f"{signal.coin_name}价格异动"
            
    async def get_market_summary(self) -> Dict:
        """获取市场摘要"""
        try:
            # 获取BTC/ETH状态
            btc_eth_status = await self.get_btc_eth_status()
            
            # 获取所有信号
            signals = await self.get_market_signals()
            
            # 统计信息
            pump_signals = [s for s in signals if s.signal_type == 'pump']
            dump_signals = [s for s in signals if s.signal_type == 'dump']
            strong_signals = [s for s in signals if s.signal_strength == 'strong']
            
            return {
                'btc_status': btc_eth_status.get('bitcoin', {}),
                'eth_status': btc_eth_status.get('ethereum', {}),
                'total_signals': len(signals),
                'pump_count': len(pump_signals),
                'dump_count': len(dump_signals),
                'strong_signals_count': len(strong_signals),
                'top_signals': signals[:3],  # 前3个最强信号
                'timestamp': datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error getting market summary: {e}")
            return {}
            
    async def cleanup(self):
        """清理资源"""
        # CoinGecko API不需要特殊清理
        pass