"""
Scheduler Agent - 定时任务调度器
负责管理每日推文发布时间表和执行调度
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Callable
from dataclasses import dataclass
import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR

from ..utils.database import CryptoDatabase
from ..agents.news_aggregator import NewsAggregatorAgent
from ..agents.market_data import MarketDataAgent
from ..agents.content_generator import ContentGeneratorAgent, TweetDraft
from ..integrations.telegram_bot import TelegramBot

logger = logging.getLogger(__name__)

@dataclass
class ScheduledTweet:
    """计划推文"""
    draft: TweetDraft
    scheduled_time: datetime
    record_id: int
    status: str = 'pending'  # pending, approved, rejected, posted, timeout

class SchedulerAgent:
    """定时调度代理"""
    
    def __init__(
        self,
        database: CryptoDatabase,
        news_aggregator: NewsAggregatorAgent,
        market_data: MarketDataAgent,
        content_generator: ContentGeneratorAgent,
        telegram_bot: TelegramBot,
        timezone: str = "America/New_York"
    ):
        self.database = database
        self.news_aggregator = news_aggregator
        self.market_data = market_data
        self.content_generator = content_generator
        self.telegram_bot = telegram_bot
        self.timezone = pytz.timezone(timezone)
        
        # 调度器配置
        self.scheduler = AsyncIOScheduler(timezone=self.timezone)
        self.scheduled_tweets: Dict[int, ScheduledTweet] = {}
        
        # 发布时间配置 (美东时间)
        self.posting_times = [
            {"hour": 16, "minute": 0},  # 4:00 PM ET
            {"hour": 21, "minute": 0}   # 9:00 PM ET
        ]
        
        # 回调函数
        self.tweet_post_callback: Optional[Callable] = None
        
    async def initialize(self):
        """初始化调度器"""
        try:
            # 设置确认回调
            self.telegram_bot.set_confirmation_callback(self._handle_confirmation)
            
            # 启动调度器
            self.scheduler.start()
            
            # 添加事件监听
            self.scheduler.add_listener(
                self._job_executed,
                EVENT_JOB_EXECUTED | EVENT_JOB_ERROR
            )
            
            # 添加定时生成任务
            for schedule in self.posting_times:
                # 提前45分钟生成内容并发送确认
                generate_time = {
                    "hour": schedule["hour"],
                    "minute": max(0, schedule["minute"] - 45)
                }
                
                if generate_time["minute"] < 0:
                    generate_time["hour"] -= 1
                    generate_time["minute"] += 60
                    
                self.scheduler.add_job(
                    self._generate_and_schedule_tweet,
                    CronTrigger(
                        hour=generate_time["hour"],
                        minute=generate_time["minute"],
                        timezone=self.timezone
                    ),
                    args=[schedule["hour"], schedule["minute"]],
                    id=f"generate_tweet_{schedule['hour']}_{schedule['minute']}",
                    replace_existing=True
                )
                
            # 添加每15分钟的新闻抓取任务
            self.scheduler.add_job(
                self._refresh_news_data,
                CronTrigger(minute="*/15", timezone=self.timezone),
                id="refresh_news",
                replace_existing=True
            )
            
            # 添加每小时的价格检查任务
            self.scheduler.add_job(
                self._check_urgent_market_signals,
                CronTrigger(minute=0, timezone=self.timezone),
                id="check_market_signals",
                replace_existing=True
            )
            
            logger.info(f"Scheduler initialized with {len(self.posting_times)} daily posting times")
            
        except Exception as e:
            logger.error(f"Failed to initialize scheduler: {e}")
            raise
    
    async def _generate_and_schedule_tweet(self, target_hour: int, target_minute: int):
        """生成推文并安排确认"""
        try:
            logger.info(f"Generating tweet for {target_hour:02d}:{target_minute:02d}")
            
            # 计算实际发布时间
            now = datetime.now(self.timezone)
            target_time = now.replace(
                hour=target_hour,
                minute=target_minute,
                second=0,
                microsecond=0
            )
            
            # 如果目标时间已过，设置为明天
            if target_time <= now:
                target_time += timedelta(days=1)
                
            # 获取最新新闻和市场数据
            news_data = await self.news_aggregator.get_top_news_for_content(limit=10)
            market_signals = await self.market_data.get_market_signals()
            
            # 生成推文内容
            draft = await self.content_generator.generate_tweet_content(
                news_items=news_data,
                market_signals=market_signals,
                target_time=target_time
            )
            
            if not draft:
                logger.warning(f"No content generated for {target_time}")
                await self.telegram_bot.send_system_alert(
                    "warning", 
                    f"未能为 {target_time.strftime('%H:%M ET')} 生成推文内容"
                )
                return
                
            # 存储到数据库
            from ..utils.database import TweetRecord
            import json
            
            tweet_record = TweetRecord(
                content=draft.content,
                tweet_ids=[],
                confirmation_status='pending',
                scheduled_time=target_time,
                published_time=None,
                news_sources=json.dumps(draft.news_sources),
                market_data=json.dumps(draft.market_signals)
            )
            
            record_id = await self.database.save_tweet_record(tweet_record)
            
            # 创建计划推文
            scheduled_tweet = ScheduledTweet(
                draft=draft,
                scheduled_time=target_time,
                record_id=record_id,
                status='pending'
            )
            
            self.scheduled_tweets[record_id] = scheduled_tweet
            
            # 发送Telegram确认请求
            confirmation_sent = await self.telegram_bot.send_confirmation_request(
                draft=draft,
                scheduled_time=target_time,
                record_id=record_id
            )
            
            if confirmation_sent:
                logger.info(f"Confirmation request sent for tweet {record_id}")
                
                # 安排发布任务（如果得到确认）
                self.scheduler.add_job(
                    self._execute_scheduled_tweet,
                    trigger='date',
                    run_date=target_time,
                    args=[record_id],
                    id=f"post_tweet_{record_id}",
                    replace_existing=True
                )
                
            else:
                logger.error(f"Failed to send confirmation for tweet {record_id}")
                
        except Exception as e:
            logger.error(f"Error generating scheduled tweet: {e}")
            await self.telegram_bot.send_system_alert(
                "error",
                f"生成定时推文时发生错误: {str(e)}"
            )
    
    async def _execute_scheduled_tweet(self, record_id: int):
        """执行计划的推文发布"""
        try:
            if record_id not in self.scheduled_tweets:
                logger.warning(f"Scheduled tweet {record_id} not found")
                return
                
            scheduled_tweet = self.scheduled_tweets[record_id]
            
            # 检查状态是否为已确认
            current_status = await self.database.get_tweet_status(record_id)
            if current_status != 'approved':
                logger.info(f"Tweet {record_id} not approved (status: {current_status}), skipping")
                return
                
            # 执行发布
            if self.tweet_post_callback:
                success = await self.tweet_post_callback(scheduled_tweet.draft)
                
                if success:
                    # 更新状态为已发布
                    await self.database.update_tweet_status(record_id, 'posted')
                    scheduled_tweet.status = 'posted'
                    
                    # 发送成功通知
                    await self.telegram_bot.send_notification(
                        f"✅ 推文已成功发布\\n\\n"
                        f"时间: {scheduled_tweet.scheduled_time.strftime('%H:%M ET')}\\n"
                        f"内容: {scheduled_tweet.draft.content[:100]}{'...' if len(scheduled_tweet.draft.content) > 100 else ''}"
                    )
                    
                    logger.info(f"Tweet {record_id} posted successfully")
                    
                else:
                    # 发布失败
                    await self.database.update_tweet_status(record_id, 'failed')
                    await self.telegram_bot.send_system_alert(
                        "error",
                        f"推文发布失败\\n\\nID: {record_id}\\n内容: {scheduled_tweet.draft.content[:100]}..."
                    )
                    logger.error(f"Failed to post tweet {record_id}")
            else:
                logger.warning("No tweet post callback configured")
                
        except Exception as e:
            logger.error(f"Error executing scheduled tweet {record_id}: {e}")
            await self.telegram_bot.send_system_alert(
                "error",
                f"执行定时推文时发生错误: {str(e)}"
            )
    
    async def _handle_confirmation(self, action: str, record_id: int, draft: TweetDraft):
        """处理Telegram确认回调"""
        try:
            if record_id in self.scheduled_tweets:
                scheduled_tweet = self.scheduled_tweets[record_id]
                scheduled_tweet.status = action
                
                if action == 'approved':
                    logger.info(f"Tweet {record_id} approved for posting")
                elif action == 'rejected':
                    logger.info(f"Tweet {record_id} rejected, removing from schedule")
                    # 取消发布任务
                    try:
                        self.scheduler.remove_job(f"post_tweet_{record_id}")
                    except:
                        pass
                        
        except Exception as e:
            logger.error(f"Error handling confirmation: {e}")
    
    async def _refresh_news_data(self):
        """刷新新闻数据"""
        try:
            logger.debug("Refreshing news data...")
            news_list = await self.news_aggregator.fetch_all_news()
            news_count = len(news_list)
            logger.debug(f"Refreshed {news_count} news items")
            
        except Exception as e:
            logger.error(f"Error refreshing news data: {e}")
    
    async def _check_urgent_market_signals(self):
        """检查紧急市场信号"""
        try:
            logger.debug("Checking for urgent market signals...")
            
            signals = await self.market_data.get_market_signals()
            urgent_signals = [s for s in signals if s.get('urgent', False)]
            
            if urgent_signals:
                logger.info(f"Found {len(urgent_signals)} urgent market signals")
                
                # 生成紧急推文
                draft = await self.content_generator.generate_urgent_tweet(urgent_signals)
                
                if draft:
                    # 计算紧急发布时间（10分钟后）
                    urgent_time = datetime.now(self.timezone) + timedelta(minutes=10)
                    
                    record_id = await self.database.add_tweet_record(
                        content=draft.content,
                        thread_parts=draft.thread_parts,
                        scheduled_time=urgent_time,
                        news_sources=draft.news_sources,
                        market_signals=draft.market_signals,
                        status='pending',
                        priority=draft.priority,
                        compliance_score=draft.compliance_score
                    )
                    
                    # 发送紧急确认
                    await self.telegram_bot.send_confirmation_request(
                        draft=draft,
                        scheduled_time=urgent_time,
                        record_id=record_id
                    )
                    
        except Exception as e:
            logger.error(f"Error checking urgent signals: {e}")
    
    def _job_executed(self, event):
        """作业执行事件监听"""
        if event.exception:
            logger.error(f"Job {event.job_id} failed: {event.exception}")
        else:
            logger.debug(f"Job {event.job_id} executed successfully")
    
    def set_tweet_post_callback(self, callback: Callable):
        """设置推文发布回调函数"""
        self.tweet_post_callback = callback
        
    async def get_schedule_status(self) -> Dict:
        """获取调度状态"""
        try:
            jobs = self.scheduler.get_jobs()
            pending_tweets = len([t for t in self.scheduled_tweets.values() if t.status == 'pending'])
            approved_tweets = len([t for t in self.scheduled_tweets.values() if t.status == 'approved'])
            
            return {
                'active_jobs': len(jobs),
                'pending_confirmations': pending_tweets,
                'approved_tweets': approved_tweets,
                'next_generation_time': self._get_next_generation_time(),
                'scheduled_tweets': list(self.scheduled_tweets.keys())
            }
            
        except Exception as e:
            logger.error(f"Error getting schedule status: {e}")
            return {}
    
    def _get_next_generation_time(self) -> Optional[datetime]:
        """获取下次内容生成时间"""
        try:
            jobs = [job for job in self.scheduler.get_jobs() if job.id.startswith('generate_tweet_')]
            if jobs:
                next_run = min(job.next_run_time for job in jobs if job.next_run_time)
                return next_run
            return None
            
        except Exception as e:
            logger.error(f"Error getting next generation time: {e}")
            return None
    
    async def shutdown(self):
        """关闭调度器"""
        try:
            if self.scheduler.running:
                self.scheduler.shutdown()
                logger.info("Scheduler shut down")
                
        except Exception as e:
            logger.error(f"Error shutting down scheduler: {e}")