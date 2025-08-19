"""
内容生成Agent
负责推文内容生成、合规检查、模板渲染
"""

import re
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

from ..utils.database import CryptoDatabase, NewsItem, TweetRecord
from .market_data import PriceSignal

logger = logging.getLogger(__name__)

@dataclass
class ComplianceResult:
    """合规检查结果"""
    is_compliant: bool
    violations: List[str]
    suggestions: List[str]
    corrected_text: str

@dataclass 
class TweetDraft:
    """推文草稿"""
    content: str
    thread_parts: List[str]  # 如果需要拆分成thread
    news_sources: List[str]
    market_signals: List[str]
    hashtags: List[str]
    compliance_score: float
    priority: int

class ContentGeneratorAgent:
    """内容生成Agent"""
    
    def __init__(self, config: Dict, database: CryptoDatabase):
        self.config = config
        self.database = database
        self.compliance_config = self._load_compliance_config()
        self.content_templates = self._load_content_templates()
        
    def _load_compliance_config(self) -> Dict:
        """加载合规配置"""
        try:
            import json
            with open('config/keywords.json', 'r') as f:
                keywords_config = json.load(f)
            return keywords_config.get('compliance', {})
        except Exception as e:
            logger.error(f"Failed to load compliance config: {e}")
            return {
                'forbidden_words': ['buy', 'sell', 'investment advice'],
                'preferred_phrases': ['市场正在关注', '数据显示', '值得观察']
            }
            
    def _load_content_templates(self) -> Dict:
        """加载内容模板"""
        # 加载人设模板
        try:
            import yaml
            with open('config/persona_templates.yaml', 'r', encoding='utf-8') as f:
                self.persona_config = yaml.safe_load(f)
        except Exception as e:
            logger.warning(f"Could not load persona templates: {e}")
            self.persona_config = self._get_default_persona_config()
            
        return self.config.get('content', {}).get('templates', {
            'news_only': '{opening} {summary} {reaction} {closing}',
            'news_with_market': '{opening} {summary} {market_note} {reaction} {closing}', 
            'regulatory': '{opening} {summary} {personal_take} {closing}',
            'defi': '{opening} {summary} {market_note} {personal_take} {closing}'
        })
    
    def _get_default_persona_config(self) -> Dict:
        """获取默认人设配置"""
        return {
            'opening_phrases': {
                'casual': ["今天市场挺有意思的", "刚刚看了下数据", "说点实在话"],
                'excited': ["这个消息有点意思", "今天这个动静不小啊"],
                'analytical': ["从技术面来看", "数据显示"]
            },
            'market_reactions': {
                'positive': ["看起来不错", "势头还可以", "算是个好兆头"],
                'negative': ["有点不太妙", "看着不太乐观", "可能要注意一下"],
                'neutral': ["还在观察中", "情况还不明朗"]
            },
            'closing_advice': {
                'standard': ["自己判断，DYOR", "风险自担哈", "仅供参考"],
                'casual': ["就是随便聊聊", "自己琢磨琢磨", "一起观察观察"]
            },
            'price_expressions': {
                'pump': {
                    'mild': ["涨了点", "小幅上行"],
                    'moderate': ["涨幅不小", "拉了一波"], 
                    'strong': ["暴涨", "冲得挺猛"]
                },
                'dump': {
                    'mild': ["跌了点", "小幅回调"],
                    'moderate': ["跌幅不小", "砸了一波"],
                    'strong': ["暴跌", "砸得挺狠"]
                }
            }
        }
        
    def check_compliance(self, text: str) -> ComplianceResult:
        """检查内容合规性"""
        violations = []
        suggestions = []
        corrected_text = text
        
        # 检查禁用词汇
        forbidden_words = self.compliance_config.get('forbidden_words', [])
        text_lower = text.lower()
        
        for word in forbidden_words:
            if word.lower() in text_lower:
                violations.append(f"包含禁用词汇: '{word}'")
                # 自动替换建议
                if word.lower() in ['buy', 'purchase']:
                    corrected_text = re.sub(word, '关注', corrected_text, flags=re.IGNORECASE)
                    suggestions.append(f"建议将'{word}'替换为'关注'")
                elif word.lower() in ['sell']:
                    corrected_text = re.sub(word, '观察', corrected_text, flags=re.IGNORECASE)
                    suggestions.append(f"建议将'{word}'替换为'观察'")
                elif 'advice' in word.lower():
                    suggestions.append("避免投资建议用词，使用观察性描述")
                    
        # 检查是否包含免责声明
        disclaimer_keywords = ['DYOR', 'not financial advice', '非投资建议', '仅供参考']
        has_disclaimer = any(keyword.lower() in text_lower for keyword in disclaimer_keywords)
        
        if not has_disclaimer and self.config.get('compliance', {}).get('auto_add_disclaimer', True):
            corrected_text += " DYOR #NotFinancialAdvice"
            suggestions.append("自动添加免责声明")
            
        # 检查推文长度
        max_length = self.config.get('content', {}).get('max_tweet_length', 280)
        if len(corrected_text) > max_length:
            violations.append(f"推文过长: {len(corrected_text)} > {max_length}")
            suggestions.append("需要缩短内容或拆分为thread")
            
        # 计算合规分数
        compliance_score = 1.0 - (len(violations) * 0.2)
        compliance_score = max(0.0, compliance_score)
        
        is_compliant = len(violations) == 0
        
        return ComplianceResult(
            is_compliant=is_compliant,
            violations=violations,
            suggestions=suggestions,
            corrected_text=corrected_text
        )
        
    def _select_template(self, news_items: List[NewsItem], market_signals: List[PriceSignal]) -> str:
        """选择合适的内容模板"""
        # 纯市场信号 (山寨币异动专用)
        if market_signals and not news_items:
            return 'market_only'
            
        # 分析新闻类型
        has_regulatory = any('regulatory' in str(news.keywords) for news in news_items)
        has_defi = any('defi' in str(news.keywords) for news in news_items)
        has_market_signals = len(market_signals) > 0
        
        if has_regulatory:
            return 'regulatory'
        elif has_defi and has_market_signals:
            return 'defi'
        elif has_market_signals:
            return 'news_with_market'
        else:
            return 'news_only'
            
    def _generate_news_summary(self, news_items: List[NewsItem], max_length: int = 150) -> str:
        """生成新闻摘要"""
        if not news_items:
            return ""
            
        # 选择最高优先级的新闻
        top_news = sorted(news_items, key=lambda x: x.priority_score, reverse=True)[0]
        
        # 生成摘要
        title = top_news.title
        
        # 简化和本地化标题
        title = self._localize_title(title)
        
        # 确保长度适当
        if len(title) > max_length:
            title = title[:max_length-3] + "..."
            
        return title
        
    def _localize_title(self, title: str) -> str:
        """本地化英文标题"""
        # 简单的关键词替换
        replacements = {
            'Bitcoin': '比特币',
            'Ethereum': '以太坊', 
            'BTC': 'BTC',
            'ETH': 'ETH',
            'SEC': 'SEC',
            'ETF': 'ETF',
            'DeFi': 'DeFi',
            'rises': '上涨',
            'falls': '下跌',
            'surges': '大涨',
            'drops': '下跌',
            'hits': '达到',
            'reaches': '达到',
            'announces': '宣布',
            'launches': '推出',
            'approves': '批准'
        }
        
        localized = title
        for eng, chn in replacements.items():
            localized = re.sub(f'\\b{eng}\\b', chn, localized, flags=re.IGNORECASE)
            
        return localized
        
    def _generate_market_note(self, signals: List[PriceSignal]) -> str:
        """生成市场观察注释 - 人性化价格描述"""
        if not signals:
            return ""
        
        import random
        
        # 选择最强的信号
        strong_signals = [s for s in signals if s.signal_strength == 'strong']
        if strong_signals:
            signal = strong_signals[0]
        else:
            signal = signals[0]
            
        change_24h = abs(signal.change_24h or 0)
        is_positive = (signal.change_24h or 0) > 0
        signal_type = 'pump' if is_positive else 'dump'
        
        # 根据涨跌幅度选择描述强度
        if change_24h < 2:
            intensity = 'mild'
        elif change_24h < 5:
            intensity = 'moderate'  
        else:
            intensity = 'strong'
            
        expressions = self.persona_config.get('price_expressions', {}).get(signal_type, {}).get(intensity, [])
        
        if expressions:
            action = random.choice(expressions)
            coin_name = signal.coin_name or "这个币"
            
            # 如果有分类信息，添加特色评论
            category_comment = ""
            if hasattr(signal, 'category') and signal.category:
                altcoin_phrases = self.persona_config.get('altcoin_focus', {}).get(signal.category, [])
                if altcoin_phrases:
                    category_comment = f"，{random.choice(altcoin_phrases)}"
            
            return f"{coin_name}{action}，24h {signal.change_24h:+.2f}%{category_comment}"
        else:
            # 后备方案
            direction = "涨" if is_positive else "跌"  
            return f"{signal.coin_name}{direction}了{change_24h:.1f}%"
        
    def _generate_opening(self, news_items: List[NewsItem], signals: List[PriceSignal]) -> str:
        """生成开场语 - 人性化表达"""
        import random
        
        # 判断内容类型选择开场风格
        has_big_news = any(news.priority_score > 7 for news in news_items)
        has_strong_signals = any(abs(signal.change_24h or 0) > 5 for signal in signals)
        
        if has_big_news or has_strong_signals:
            phrases = self.persona_config.get('opening_phrases', {}).get('excited', [])
        elif signals:
            phrases = self.persona_config.get('opening_phrases', {}).get('analytical', [])
        else:
            phrases = self.persona_config.get('opening_phrases', {}).get('casual', [])
            
        return random.choice(phrases) if phrases else "今天看了下市场"
    
    def _generate_market_reaction(self, news_items: List[NewsItem], signals: List[PriceSignal]) -> str:
        """生成市场反应评价 - 更人性化"""
        import random
        
        if not signals:
            reactions = self.persona_config.get('market_reactions', {}).get('neutral', [])
            return random.choice(reactions) if reactions else "情况还不明朗"
        
        # 分析整体趋势
        positive_count = sum(1 for s in signals if (s.change_24h or 0) > 2)
        negative_count = sum(1 for s in signals if (s.change_24h or 0) < -2)
        
        if positive_count > negative_count:
            reaction_type = 'positive'
        elif negative_count > positive_count:
            reaction_type = 'negative'  
        else:
            reaction_type = 'neutral'
            
        reactions = self.persona_config.get('market_reactions', {}).get(reaction_type, [])
        return random.choice(reactions) if reactions else "还在观察中"
        
    def _generate_closing(self, news_items: List[NewsItem], signals: List[PriceSignal]) -> str:
        """生成结尾建议 - 随机选择风格"""
        import random
        
        # 70%概率使用标准风格，30%使用随性风格
        style = 'standard' if random.random() < 0.7 else 'casual'
        
        closings = self.persona_config.get('closing_advice', {}).get(style, [])
        return random.choice(closings) if closings else "DYOR"
        
    def _generate_personal_take(self, news_items: List[NewsItem], signals: List[PriceSignal]) -> str:
        """生成个人观点 - IP特色表达"""
        import random
        
        # 基于内容类型给出个人看法
        regulatory_news = [n for n in news_items if any(keyword in str(n.keywords).lower() 
                          for keyword in ['regulatory', 'sec', 'policy'])]
        
        if regulatory_news:
            takes = [
                "监管这块一直是重点，需要密切跟踪",
                "政策面的变化往往比技术面影响更大",
                "这种监管动态短期可能有波动，长期看是好事",
                "又是监管的消息，market总是对这个最敏感"
            ]
            return random.choice(takes)
            
        defi_news = [n for n in news_items if 'defi' in str(n.keywords).lower()]
        if defi_news:
            takes = [
                "DeFi这块创新一直很活跃",
                "去中心化金融的想象空间确实很大", 
                "这个赛道值得长期关注",
                "DeFi的发展速度确实让人意外"
            ]
            return random.choice(takes)
            
        # 默认观点
        general_takes = [
            "市场就是这么魔幻",
            "crypto从不让人失望", 
            "这就是这个市场的魅力",
            "典型的crypto时刻"
        ]
        return random.choice(general_takes)
        
    def _generate_hashtags(self, news_items: List[NewsItem], signals: List[PriceSignal]) -> List[str]:
        """生成相关标签"""
        hashtags = set()
        
        # 基于新闻关键词生成标签
        for news in news_items:
            if 'bitcoin' in str(news.keywords).lower():
                hashtags.add('#Bitcoin')
            if 'ethereum' in str(news.keywords).lower():
                hashtags.add('#Ethereum')
            if 'defi' in str(news.keywords).lower():
                hashtags.add('#DeFi')
            if 'regulatory' in str(news.keywords).lower():
                hashtags.add('#Crypto')
            if 'restaking' in str(news.keywords).lower():
                hashtags.add('#Restaking')
                
        # 基于市场信号生成标签
        for signal in signals:
            if signal.coin_id == 'bitcoin':
                hashtags.add('#Bitcoin')
            elif signal.coin_id == 'ethereum':
                hashtags.add('#Ethereum')
                
        # 确保有通用标签
        if not hashtags:
            hashtags.add('#Crypto')
            
        # 始终添加合规标签
        hashtags.add('#DYOR')
        
        return list(hashtags)[:5]  # 限制标签数量
        
    def _split_into_thread(self, content: str, max_length: int = 280) -> List[str]:
        """将长内容拆分为thread"""
        if len(content) <= max_length:
            return [content]
            
        # 按句子分割
        sentences = re.split(r'[。！？.!?]', content)
        sentences = [s.strip() + '。' for s in sentences if s.strip()]
        
        thread_parts = []
        current_part = ""
        
        for sentence in sentences:
            # 检查添加当前句子后是否超长
            test_content = current_part + sentence if not current_part else current_part + " " + sentence
            
            if len(test_content) <= max_length:
                current_part = test_content
            else:
                # 当前部分已满，开始新部分
                if current_part:
                    thread_parts.append(current_part.strip())
                current_part = sentence
                
        # 添加最后一部分
        if current_part:
            thread_parts.append(current_part.strip())
            
        # 添加thread编号
        if len(thread_parts) > 1:
            for i, part in enumerate(thread_parts):
                thread_parts[i] = f"{i+1}/{len(thread_parts)} {part}"
                
        return thread_parts
        
    async def generate_tweet_draft(self, news_items: List[NewsItem], market_signals: List[PriceSignal] = None) -> TweetDraft:
        """生成推文草稿"""
        try:
            # 允许只有市场信号的内容生成 (专注山寨币异动)
            if not news_items and not market_signals:
                raise ValueError("No content sources provided")
                
            news_items = news_items or []
            market_signals = market_signals or []
            
            # 如果只有市场信号，使用市场专用模板
            if market_signals and not news_items:
                logger.info("Generating market-focused content (altcoin movements only)")
            
            # 选择模板
            template_name = self._select_template(news_items, market_signals)
            template = self.content_templates.get(template_name, self.content_templates['news_only'])
            
            # 生成各个人性化组件
            opening = self._generate_opening(news_items, market_signals)
            summary = self._generate_news_summary(news_items)
            market_note = self._generate_market_note(market_signals) if market_signals else ""
            reaction = self._generate_market_reaction(news_items, market_signals)
            personal_take = self._generate_personal_take(news_items, market_signals)
            closing = self._generate_closing(news_items, market_signals)
            hashtags_list = self._generate_hashtags(news_items, market_signals)
            hashtags = " ".join(hashtags_list)
            
            # 渲染模板 - 提供所有可能用到的变量
            content = template.format(
                opening=opening,
                summary=summary,
                market_note=market_note,
                market_data=market_note,  # 兼容旧模板
                reaction=reaction,
                personal_take=personal_take,
                observation=reaction,  # 兼容旧模板
                closing=closing,
                hashtags=hashtags
            ).strip()
            
            # 清理多余空格
            content = re.sub(r'\s+', ' ', content)
            
            # 合规检查
            compliance = self.check_compliance(content)
            final_content = compliance.corrected_text
            
            # 检查是否需要拆分thread
            max_length = self.config.get('content', {}).get('max_tweet_length', 280)
            thread_parts = self._split_into_thread(final_content, max_length)
            
            # 计算优先级
            priority = self._calculate_content_priority(news_items, market_signals)
            
            # 提取源信息
            news_sources = [news.source for news in news_items]
            signal_sources = [f"{signal.coin_name}:{signal.signal_type}" for signal in market_signals]
            
            draft = TweetDraft(
                content=final_content,
                thread_parts=thread_parts,
                news_sources=news_sources,
                market_signals=signal_sources,
                hashtags=hashtags_list,
                compliance_score=1.0 if compliance.is_compliant else 0.5,
                priority=priority
            )
            
            logger.info(f"Generated tweet draft: {len(thread_parts)} parts, compliance: {compliance.is_compliant}")
            return draft
            
        except Exception as e:
            logger.error(f"Error generating tweet draft: {e}")
            # 返回一个错误处理的草稿
            return TweetDraft(
                content="Crypto市场动态更新中... #Crypto #DYOR",
                thread_parts=["Crypto市场动态更新中... #Crypto #DYOR"],
                news_sources=[],
                market_signals=[],
                hashtags=["#Crypto", "#DYOR"],
                compliance_score=1.0,
                priority=1
            )
            
    def _calculate_content_priority(self, news_items: List[NewsItem], market_signals: List[PriceSignal]) -> int:
        """计算内容优先级"""
        priority = 0
        
        # 新闻优先级贡献
        if news_items:
            max_news_priority = max(news.priority_score for news in news_items)
            priority += max_news_priority // 10  # 缩放到合理范围
            
        # 市场信号优先级贡献
        for signal in market_signals:
            if signal.signal_strength == 'strong':
                priority += 50
            elif signal.signal_strength == 'medium':
                priority += 30
            else:
                priority += 10
                
        return min(priority, 1000)  # 限制最大优先级
        
    async def save_draft(self, draft: TweetDraft, scheduled_time: datetime) -> int:
        """保存草稿到数据库"""
        try:
            tweet_record = TweetRecord(
                content=draft.content,
                tweet_ids=[],  # 尚未发布
                confirmation_status='pending',
                scheduled_time=scheduled_time,
                published_time=None,
                news_sources=draft.news_sources,
                market_data={
                    'signals': draft.market_signals,
                    'priority': draft.priority,
                    'compliance_score': draft.compliance_score
                }
            )
            
            record_id = await self.database.save_tweet_record(tweet_record)
            logger.info(f"Saved draft {record_id} scheduled for {scheduled_time}")
            return record_id
            
        except Exception as e:
            logger.error(f"Error saving draft: {e}")
            return -1
            
    async def generate_daily_content(self, news_count: int = 5, signal_count: int = 3) -> List[TweetDraft]:
        """为每日发推生成内容"""
        try:
            # 从数据库获取最新新闻
            recent_news = await self.database.get_recent_news(hours=24, limit=news_count)
            
            if not recent_news:
                logger.warning("No recent news found for content generation")
                return []
                
            # 这里应该调用MarketDataAgent获取信号，暂时mock
            market_signals = []  # 在集成时会填入真实信号
            
            # 生成推文草稿
            draft = await self.generate_tweet_draft(recent_news, market_signals)
            
            return [draft] if draft else []
            
        except Exception as e:
            logger.error(f"Error generating daily content: {e}")
            return []
            
    def format_draft_for_display(self, draft: TweetDraft) -> str:
        """格式化草稿用于显示"""
        display_text = f"📝 推文草稿\n\n"
        
        if len(draft.thread_parts) > 1:
            display_text += f"Thread ({len(draft.thread_parts)} 部分):\n\n"
            for i, part in enumerate(draft.thread_parts):
                display_text += f"{i+1}. {part}\n\n"
        else:
            display_text += f"内容:\n{draft.content}\n\n"
            
        display_text += f"📊 数据源: {', '.join(draft.news_sources[:3])}\n"
        display_text += f"📈 市场信号: {len(draft.market_signals)} 个\n"
        display_text += f"🏷️  标签: {', '.join(draft.hashtags)}\n"
        display_text += f"⭐ 优先级: {draft.priority}\n"
        display_text += f"✅ 合规评分: {draft.compliance_score:.2f}\n"
        
        return display_text
    
    async def generate_urgent_tweet(self, urgent_signals: List[Dict]) -> Optional[TweetDraft]:
        """生成紧急推文（价格异动等）"""
        try:
            logger.info(f"Generating urgent tweet for {len(urgent_signals)} signals")
            
            # 选择最紧急的信号
            primary_signal = max(urgent_signals, key=lambda x: abs(x.get('change_24h', 0)))
            
            # 构建紧急推文模板
            symbol = primary_signal.get('symbol', 'CRYPTO')
            change_24h = primary_signal.get('change_24h', 0)
            change_1h = primary_signal.get('change_1h', 0)
            
            direction = "📈" if change_24h > 0 else "📉"
            action = "突破" if abs(change_24h) > 5 else "异动"
            
            # 紧急推文内容 - 更自然的表达
            import random
            
            openings = [
                "卧槽，刚才没注意",
                "这个动静有点大啊",
                "刚看到一个异动",
                "注意一下这个",
                "有点意外的是"
            ]
            
            reactions = [
                "这波动静不小",
                "市场反应挺激烈",
                "波动确实有点大",
                "这个幅度有点意思",
                "需要密切关注了"
            ]
            
            content = f"{random.choice(openings)}，{symbol}{action}了！\\n\\n"
            content += f"24小时{change_24h:+.2f}%，1小时{change_1h:+.2f}%\\n\\n" 
            content += f"{random.choice(reactions)}，大家注意风控 #AlertSystem #DYOR"
            
            # 合规检查
            compliance_result = self.check_compliance(content)
            if not compliance_result.is_compliant:
                content = compliance_result.corrected_text
                
            draft = TweetDraft(
                content=content,
                thread_parts=[content],
                news_sources=[],
                market_signals=[f"{symbol}:urgent"],
                hashtags=["#AlertSystem", "#DYOR", f"#{symbol}"],
                compliance_score=1.0 if compliance_result.is_compliant else 0.5,
                priority=95  # 高优先级紧急推文
            )
            
            logger.info(f"Generated urgent tweet for {symbol} ({change_24h:+.2f}%)")
            return draft
            
        except Exception as e:
            logger.error(f"Error generating urgent tweet: {e}")
            return None