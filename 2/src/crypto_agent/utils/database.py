"""
数据库管理工具
处理新闻缓存、推文历史和价格数据的存储
"""

import aiosqlite
import asyncio
import json
import hashlib
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class NewsItem:
    """新闻项数据结构"""
    title: str
    content: str
    source: str
    published_at: datetime
    url: str
    priority_score: int = 0
    keywords: List[str] = None

@dataclass
class TweetRecord:
    """推文记录数据结构"""
    content: str
    tweet_ids: List[str]
    confirmation_status: str  # pending/approved/rejected/timeout
    scheduled_time: datetime
    published_time: Optional[datetime] = None
    news_sources: List[str] = None
    market_data: Dict = None

class CryptoDatabase:
    """Crypto Agent数据库管理器"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._connection = None
        
    async def initialize(self):
        """初始化数据库表结构"""
        self._connection = await aiosqlite.connect(self.db_path)
        await self._create_tables()
        logger.info(f"Database initialized at {self.db_path}")
        
    async def _create_tables(self):
        """创建数据库表"""
        
        # 新闻缓存表
        await self._connection.execute("""
            CREATE TABLE IF NOT EXISTS news_cache (
                id INTEGER PRIMARY KEY,
                title_hash TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                content TEXT,
                source TEXT NOT NULL,
                url TEXT,
                published_at TIMESTAMP,
                priority_score INTEGER DEFAULT 0,
                keywords TEXT,  -- JSON格式存储
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 推文历史表
        await self._connection.execute("""
            CREATE TABLE IF NOT EXISTS tweet_history (
                id INTEGER PRIMARY KEY,
                content TEXT NOT NULL,
                tweet_ids TEXT,  -- JSON格式存储thread IDs
                confirmation_status TEXT DEFAULT 'pending',
                scheduled_time TIMESTAMP,
                published_time TIMESTAMP,
                news_sources TEXT,  -- JSON格式存储
                market_data TEXT,   -- JSON格式存储
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 价格数据缓存表
        await self._connection.execute("""
            CREATE TABLE IF NOT EXISTS price_cache (
                coin_id TEXT PRIMARY KEY,
                price_usd DECIMAL(20,8),
                change_24h DECIMAL(8,4),
                change_1h DECIMAL(8,4),
                volume_24h DECIMAL(20,2),
                market_cap DECIMAL(20,2),
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 系统状态表
        await self._connection.execute("""
            CREATE TABLE IF NOT EXISTS system_status (
                id INTEGER PRIMARY KEY,
                component TEXT NOT NULL,
                status TEXT NOT NULL,  -- running/stopped/error
                last_run TIMESTAMP,
                error_count INTEGER DEFAULT 0,
                last_error TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        await self._connection.commit()
        
    async def close(self):
        """关闭数据库连接"""
        if self._connection:
            await self._connection.close()
            
    # 新闻缓存管理
    async def add_news_item(self, news: NewsItem) -> bool:
        """添加新闻项，返回是否为新新闻（去重）"""
        title_hash = self._generate_hash(news.title, news.source)
        
        try:
            await self._connection.execute("""
                INSERT INTO news_cache 
                (title_hash, title, content, source, url, published_at, priority_score, keywords)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                title_hash,
                news.title,
                news.content,
                news.source,
                news.url,
                news.published_at,
                news.priority_score,
                json.dumps(news.keywords or [])
            ))
            await self._connection.commit()
            logger.debug(f"Added new news: {news.title[:50]}...")
            return True
            
        except aiosqlite.IntegrityError:
            # 重复新闻，跳过
            logger.debug(f"Duplicate news skipped: {news.title[:50]}...")
            return False
            
    async def get_recent_news(self, hours: int = 24, limit: int = 50) -> List[NewsItem]:
        """获取最近的新闻"""
        cutoff_time = datetime.now() - timedelta(hours=hours)
        
        cursor = await self._connection.execute("""
            SELECT title, content, source, url, published_at, priority_score, keywords
            FROM news_cache 
            WHERE created_at > ?
            ORDER BY priority_score DESC, created_at DESC
            LIMIT ?
        """, (cutoff_time, limit))
        
        rows = await cursor.fetchall()
        news_items = []
        
        for row in rows:
            news_items.append(NewsItem(
                title=row[0],
                content=row[1],
                source=row[2], 
                url=row[3],
                published_at=datetime.fromisoformat(row[4]) if row[4] else None,
                priority_score=row[5],
                keywords=json.loads(row[6]) if row[6] else []
            ))
            
        return news_items
        
    async def cleanup_old_news(self, retention_hours: int = 48):
        """清理过期新闻"""
        cutoff_time = datetime.now() - timedelta(hours=retention_hours)
        
        cursor = await self._connection.execute("""
            DELETE FROM news_cache WHERE created_at < ?
        """, (cutoff_time,))
        
        deleted_count = cursor.rowcount
        await self._connection.commit()
        
        if deleted_count > 0:
            logger.info(f"Cleaned up {deleted_count} old news items")
            
    # 推文历史管理
    async def save_tweet_record(self, tweet: TweetRecord) -> int:
        """保存推文记录，返回记录ID"""
        cursor = await self._connection.execute("""
            INSERT INTO tweet_history
            (content, tweet_ids, confirmation_status, scheduled_time, published_time, news_sources, market_data)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            tweet.content,
            json.dumps(tweet.tweet_ids),
            tweet.confirmation_status,
            tweet.scheduled_time,
            tweet.published_time,
            json.dumps(tweet.news_sources or []),
            json.dumps(tweet.market_data or {})
        ))
        
        await self._connection.commit()
        record_id = cursor.lastrowid
        logger.info(f"Saved tweet record {record_id}")
        return record_id
        
    async def update_tweet_status(self, record_id: int, status: str, tweet_ids: List[str] = None):
        """更新推文状态"""
        if tweet_ids:
            await self._connection.execute("""
                UPDATE tweet_history 
                SET confirmation_status = ?, tweet_ids = ?, published_time = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (status, json.dumps(tweet_ids), record_id))
        else:
            await self._connection.execute("""
                UPDATE tweet_history 
                SET confirmation_status = ?
                WHERE id = ?
            """, (status, record_id))
            
        await self._connection.commit()
        logger.info(f"Updated tweet {record_id} status to {status}")
    
    async def get_tweet_status(self, record_id: int) -> Optional[str]:
        """获取推文状态"""
        try:
            cursor = await self._connection.execute(
                "SELECT confirmation_status FROM tweet_history WHERE id = ?",
                (record_id,)
            )
            row = await cursor.fetchone()
            return row[0] if row else None
            
        except Exception as e:
            logger.error(f"Error getting tweet status: {e}")
            return None
        
    async def get_pending_tweets(self) -> List[Dict]:
        """获取待确认的推文"""
        cursor = await self._connection.execute("""
            SELECT id, content, scheduled_time, news_sources, market_data
            FROM tweet_history 
            WHERE confirmation_status = 'pending'
            ORDER BY scheduled_time ASC
        """)
        
        rows = await cursor.fetchall()
        pending_tweets = []
        
        for row in rows:
            pending_tweets.append({
                'id': row[0],
                'content': row[1],
                'scheduled_time': row[2],
                'news_sources': json.loads(row[3]) if row[3] else [],
                'market_data': json.loads(row[4]) if row[4] else {}
            })
            
        return pending_tweets
        
    # 价格数据缓存
    async def cache_price_data(self, coin_id: str, price_data: Dict):
        """缓存价格数据"""
        await self._connection.execute("""
            INSERT OR REPLACE INTO price_cache
            (coin_id, price_usd, change_24h, change_1h, volume_24h, market_cap, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (
            coin_id,
            price_data.get('current_price'),
            price_data.get('price_change_percentage_24h'),
            price_data.get('price_change_percentage_1h'),
            price_data.get('total_volume'),
            price_data.get('market_cap')
        ))
        
        await self._connection.commit()
        
    async def get_cached_price(self, coin_id: str, max_age_seconds: int = 300) -> Optional[Dict]:
        """获取缓存的价格数据"""
        cutoff_time = datetime.now() - timedelta(seconds=max_age_seconds)
        
        cursor = await self._connection.execute("""
            SELECT price_usd, change_24h, change_1h, volume_24h, market_cap, updated_at
            FROM price_cache 
            WHERE coin_id = ? AND updated_at > ?
        """, (coin_id, cutoff_time))
        
        row = await cursor.fetchone()
        if row:
            return {
                'current_price': float(row[0]) if row[0] else None,
                'price_change_percentage_24h': float(row[1]) if row[1] else None,
                'price_change_percentage_1h': float(row[2]) if row[2] else None,
                'total_volume': float(row[3]) if row[3] else None,
                'market_cap': float(row[4]) if row[4] else None,
                'updated_at': row[5]
            }
        return None
        
    # 系统状态管理
    async def update_component_status(self, component: str, status: str, error_msg: str = None):
        """更新组件状态"""
        await self._connection.execute("""
            INSERT OR REPLACE INTO system_status
            (component, status, last_run, error_count, last_error, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP, 
                    CASE WHEN ? = 'error' THEN COALESCE((SELECT error_count FROM system_status WHERE component = ?) + 1, 1) ELSE 0 END,
                    ?, CURRENT_TIMESTAMP)
        """, (component, status, status, component, error_msg))
        
        await self._connection.commit()
        
    async def get_system_status(self) -> Dict[str, Dict]:
        """获取系统各组件状态"""
        cursor = await self._connection.execute("""
            SELECT component, status, last_run, error_count, last_error
            FROM system_status
        """)
        
        rows = await cursor.fetchall()
        status_dict = {}
        
        for row in rows:
            status_dict[row[0]] = {
                'status': row[1],
                'last_run': row[2],
                'error_count': row[3],
                'last_error': row[4]
            }
            
        return status_dict
        
    # 工具方法
    def _generate_hash(self, title: str, source: str) -> str:
        """生成新闻指纹hash"""
        content = f"{title.lower().strip()}{source}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]
        
    async def get_stats(self) -> Dict:
        """获取数据库统计信息"""
        stats = {}
        
        # 新闻缓存统计
        cursor = await self._connection.execute("SELECT COUNT(*) FROM news_cache")
        stats['news_count'] = (await cursor.fetchone())[0]
        
        # 推文历史统计
        cursor = await self._connection.execute("SELECT COUNT(*) FROM tweet_history")
        stats['tweet_count'] = (await cursor.fetchone())[0]
        
        # 价格缓存统计
        cursor = await self._connection.execute("SELECT COUNT(*) FROM price_cache")
        stats['price_cache_count'] = (await cursor.fetchone())[0]
        
        return stats