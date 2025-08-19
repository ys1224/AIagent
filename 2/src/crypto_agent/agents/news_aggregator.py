"""
新闻聚合Agent
负责RSS源抓取、关键词过滤、新闻去重和优先级评分
"""

import asyncio
import aiohttp
import feedparser
import json
import re
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from ..utils.database import CryptoDatabase, NewsItem

logger = logging.getLogger(__name__)

@dataclass
class RSSSource:
    """RSS源配置"""
    name: str
    url: str
    tier: str
    weight: float = 1.0
    
class NewsAggregatorAgent:
    """新闻聚合Agent"""
    
    def __init__(self, config: Dict, database: CryptoDatabase):
        self.config = config
        self.database = database
        self.rss_sources = self._load_rss_sources()
        self.keyword_config = self._load_keyword_config()
        self.session = None
        
    def _load_rss_sources(self) -> List[RSSSource]:
        """加载RSS源配置"""
        sources = []
        
        try:
            with open('config/rss_sources.json', 'r') as f:
                rss_config = json.load(f)
                
            # 设置每层权重
            tier_weights = {
                'tier1_exchanges': 1.0,
                'tier1_media': 0.9, 
                'tier2_research': 0.8,
                'tier3_regulatory': 0.7
            }
            
            for tier, tier_sources in rss_config.items():
                weight = tier_weights.get(tier, 0.5)
                for name, url in tier_sources.items():
                    sources.append(RSSSource(
                        name=name,
                        url=url,
                        tier=tier,
                        weight=weight
                    ))
                    
            logger.info(f"Loaded {len(sources)} RSS sources")
            return sources
            
        except Exception as e:
            logger.error(f"Failed to load RSS sources: {e}")
            return []
            
    def _load_keyword_config(self) -> Dict:
        """加载关键词配置"""
        try:
            with open('config/keywords.json', 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load keyword config: {e}")
            return {}
            
    async def initialize(self):
        """初始化异步会话"""
        connector = aiohttp.TCPConnector(limit=20, limit_per_host=5)
        timeout = aiohttp.ClientTimeout(total=30, connect=10)
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={
                'User-Agent': 'CryptoAgent/1.0 (RSS Aggregator)'
            }
        )
        logger.info("News Aggregator initialized")
        
    async def cleanup(self):
        """清理资源"""
        if self.session:
            await self.session.close()
            
    async def fetch_all_news(self) -> List[NewsItem]:
        """从所有RSS源获取新闻"""
        if not self.session:
            await self.initialize()
            
        tasks = []
        for source in self.rss_sources:
            task = self._fetch_source_news(source)
            tasks.append(task)
            
        # 并发获取所有源
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        all_news = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                source_name = self.rss_sources[i].name
                logger.error(f"Failed to fetch from {source_name}: {result}")
                continue
            elif isinstance(result, list):
                all_news.extend(result)
                
        # 按优先级排序
        all_news.sort(key=lambda x: x.priority_score, reverse=True)
        
        logger.info(f"Fetched {len(all_news)} news items from {len(self.rss_sources)} sources")
        return all_news
        
    async def _fetch_source_news(self, source: RSSSource) -> List[NewsItem]:
        """从单个RSS源获取新闻"""
        try:
            async with self.session.get(source.url) as response:
                if response.status != 200:
                    logger.warning(f"HTTP {response.status} for {source.name}")
                    return []
                    
                content = await response.text()
                
            # 解析RSS
            feed = feedparser.parse(content)
            
            if not feed.entries:
                logger.warning(f"No entries found in {source.name}")
                return []
                
            news_items = []
            for entry in feed.entries:
                try:
                    news_item = self._parse_feed_entry(entry, source)
                    if news_item and self._should_include_news(news_item):
                        news_items.append(news_item)
                except Exception as e:
                    logger.error(f"Error parsing entry from {source.name}: {e}")
                    continue
                    
            logger.debug(f"Processed {len(news_items)} items from {source.name}")
            return news_items
            
        except asyncio.TimeoutError:
            logger.error(f"Timeout fetching {source.name}")
        except Exception as e:
            logger.error(f"Error fetching {source.name}: {e}")
            
        return []
        
    def _parse_feed_entry(self, entry, source: RSSSource) -> Optional[NewsItem]:
        """解析单个feed条目"""
        try:
            # 提取基本信息
            title = entry.get('title', '').strip()
            content = entry.get('summary', entry.get('description', '')).strip()
            url = entry.get('link', '')
            
            if not title:
                return None
                
            # 解析发布时间
            published_at = None
            if hasattr(entry, 'published_parsed') and entry.published_parsed:
                published_at = datetime(*entry.published_parsed[:6])
            elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                published_at = datetime(*entry.updated_parsed[:6])
            else:
                published_at = datetime.now()
                
            # 提取关键词和计算优先级
            keywords = self._extract_keywords(title, content)
            priority_score = self._calculate_priority_score(title, content, keywords, source)
            
            return NewsItem(
                title=title,
                content=self._clean_content(content),
                source=source.name,
                url=url,
                published_at=published_at,
                keywords=keywords,
                priority_score=priority_score
            )
            
        except Exception as e:
            logger.error(f"Error parsing entry: {e}")
            return None
            
    def _extract_keywords(self, title: str, content: str) -> List[str]:
        """提取关键词"""
        text = f"{title} {content}".lower()
        keywords = []
        
        # 检查优先级关键词
        priority_keywords = self.keyword_config.get('priority_keywords', {})
        
        for priority_level, keyword_groups in priority_keywords.items():
            for group_name, keyword_list in keyword_groups.items():
                for keyword in keyword_list:
                    if keyword.lower() in text:
                        keywords.append(f"{priority_level}:{group_name}:{keyword}")
                        
        # 检查通用过滤关键词
        filter_keywords = self.keyword_config.get('filter_keywords', {})
        for keyword in filter_keywords.get('include', []):
            if keyword.lower() in text:
                keywords.append(f"filter:{keyword}")
                
        return keywords
        
    def _calculate_priority_score(self, title: str, content: str, keywords: List[str], source: RSSSource) -> int:
        """计算优先级评分"""
        score = 0
        
        # 基础权重（基于源的tier）
        base_score = int(source.weight * 100)
        score += base_score
        
        # 关键词权重
        keyword_scores = {
            'high:restaking': 50,
            'high:regulatory': 45,
            'high:defi_governance': 40,
            'medium:defi': 30,
            'medium:ethereum': 25,
            'medium:institutional': 35,
            'low:general': 10,
            'low:meme': 15
        }
        
        for keyword in keywords:
            # 解析关键词格式：priority:group:keyword
            if ':' in keyword:
                parts = keyword.split(':')
                if len(parts) >= 3:
                    priority_group = f"{parts[0]}:{parts[1]}"
                    score += keyword_scores.get(priority_group, 5)
                    
        # 时效性加分
        # 如果是过去6小时内的新闻，加分
        # （这里简化处理，实际实现可以更复杂）
        score += 20
        
        # 特殊事件关键词加分
        event_keywords = self.keyword_config.get('filter_keywords', {}).get('event_keywords', [])
        text = f"{title} {content}".lower()
        
        for event_keyword in event_keywords:
            if event_keyword.lower() in text:
                score += 30  # 事件新闻优先级很高
                break
                
        return min(score, 1000)  # 限制最大分数
        
    def _should_include_news(self, news: NewsItem) -> bool:
        """判断是否应该包含此新闻"""
        # 检查排除关键词
        exclude_keywords = self.keyword_config.get('filter_keywords', {}).get('exclude', [])
        text = f"{news.title} {news.content}".lower()
        
        for exclude_keyword in exclude_keywords:
            if exclude_keyword.lower() in text:
                logger.debug(f"Excluded news due to keyword '{exclude_keyword}': {news.title[:50]}")
                return False
                
        # 检查是否有相关关键词
        if not news.keywords:
            logger.debug(f"No relevant keywords found: {news.title[:50]}")
            return False
            
        # 时间过滤：只要过去24小时的新闻
        if news.published_at and news.published_at < datetime.now() - timedelta(hours=24):
            logger.debug(f"News too old: {news.title[:50]}")
            return False
            
        return True
        
    def _clean_content(self, content: str) -> str:
        """清理内容"""
        if not content:
            return ""
            
        # 移除HTML标签
        import re
        content = re.sub(r'<[^>]+>', '', content)
        
        # 移除多余空白
        content = re.sub(r'\s+', ' ', content).strip()
        
        # 限制长度
        if len(content) > 500:
            content = content[:497] + "..."
            
        return content
        
    async def process_and_cache_news(self) -> List[NewsItem]:
        """处理并缓存新闻"""
        try:
            # 获取所有新闻
            all_news = await self.fetch_all_news()
            
            # 去重并存储到数据库
            new_news_count = 0
            cached_news = []
            
            for news in all_news:
                is_new = await self.database.add_news_item(news)
                if is_new:
                    new_news_count += 1
                    cached_news.append(news)
                    
            # 清理过期新闻
            await self.database.cleanup_old_news(
                retention_hours=self.config.get('news_retention_hours', 48)
            )
            
            # 更新系统状态
            await self.database.update_component_status(
                component='news_aggregator',
                status='running' if new_news_count > 0 else 'idle'
            )
            
            logger.info(f"Processed {len(all_news)} news items, {new_news_count} new items cached")
            return cached_news
            
        except Exception as e:
            logger.error(f"Error in process_and_cache_news: {e}")
            await self.database.update_component_status(
                component='news_aggregator',
                status='error',
                error_msg=str(e)
            )
            return []
            
    async def get_top_news_for_content(self, limit: int = 5) -> List[NewsItem]:
        """获取用于内容生成的顶级新闻"""
        try:
            # 从数据库获取最近的高优先级新闻
            recent_news = await self.database.get_recent_news(hours=24, limit=limit*2)
            
            # 进一步过滤和排序
            top_news = []
            seen_topics = set()
            
            for news in recent_news:
                # 避免相似主题重复
                topic_key = self._generate_topic_key(news.title)
                if topic_key not in seen_topics:
                    top_news.append(news)
                    seen_topics.add(topic_key)
                    
                if len(top_news) >= limit:
                    break
                    
            logger.info(f"Selected {len(top_news)} top news items for content generation")
            return top_news
            
        except Exception as e:
            logger.error(f"Error getting top news: {e}")
            return []
            
    def _generate_topic_key(self, title: str) -> str:
        """生成主题关键字，用于去重相似话题"""
        # 提取主要关键词生成主题key
        title_lower = title.lower()
        
        # 关键词映射
        topic_mapping = {
            'bitcoin': 'btc',
            'ethereum': 'eth', 
            'sec': 'regulation',
            'etf': 'regulation',
            'restaking': 'restaking',
            'eigenlayer': 'restaking',
            'defi': 'defi'
        }
        
        for keyword, topic in topic_mapping.items():
            if keyword in title_lower:
                return topic
                
        # 如果没有匹配的关键词，使用标题前3个单词
        words = title_lower.split()[:3]
        return '_'.join(words)
        
    async def get_aggregator_stats(self) -> Dict:
        """获取聚合器统计信息"""
        try:
            db_stats = await self.database.get_stats()
            system_status = await self.database.get_system_status()
            
            return {
                'total_sources': len(self.rss_sources),
                'active_sources': len([s for s in self.rss_sources if s.tier.startswith('tier1')]),
                'cached_news_count': db_stats.get('news_count', 0),
                'last_fetch_status': system_status.get('news_aggregator', {})
            }
            
        except Exception as e:
            logger.error(f"Error getting stats: {e}")
            return {}