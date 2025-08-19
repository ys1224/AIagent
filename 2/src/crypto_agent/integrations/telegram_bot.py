"""
Telegram Bot集成
处理推文确认、用户交互和通知功能
"""

import asyncio
import logging
import os
from datetime import datetime, timedelta
from typing import Dict, Optional, Callable
from dataclasses import dataclass

from telegram import Bot, Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from ..utils.database import CryptoDatabase
from ..agents.content_generator import TweetDraft

logger = logging.getLogger(__name__)

@dataclass
class PendingConfirmation:
    """待确认推文"""
    draft: TweetDraft
    message_id: int
    chat_id: int
    scheduled_time: datetime
    timeout_time: datetime
    record_id: int

class TelegramBot:
    """Telegram Bot确认机制"""
    
    def __init__(self, token: str, chat_id: str, database: CryptoDatabase):
        self.token = token
        self.chat_id = int(chat_id) if chat_id.isdigit() else None
        self.database = database
        self.application = None
        self.bot = None
        self.pending_confirmations: Dict[int, PendingConfirmation] = {}
        self.confirmation_callback: Optional[Callable] = None
        
    async def initialize(self):
        """初始化Telegram Bot"""
        try:
            self.bot = Bot(self.token)
            self.application = Application.builder().token(self.token).build()
            
            # 注册处理器
            self.application.add_handler(CallbackQueryHandler(self._handle_callback))
            self.application.add_handler(CommandHandler("start", self._handle_start))
            self.application.add_handler(CommandHandler("status", self._handle_status))
            self.application.add_handler(CommandHandler("help", self._handle_help))
            
            # 测试连接
            bot_info = await self.bot.get_me()
            logger.info(f"Telegram Bot initialized: @{bot_info.username}")
            
            # 如果没有设置chat_id，获取更新来找到正确的chat_id
            if not self.chat_id:
                logger.warning("No chat_id configured. Send /start to the bot to get your chat_id.")
                
        except Exception as e:
            logger.error(f"Failed to initialize Telegram Bot: {e}")
            raise
            
    async def start_bot(self):
        """启动Bot（非阻塞）"""
        if self.application:
            await self.application.initialize()
            await self.application.start()
            logger.info("Telegram Bot started")
        else:
            logger.error("Bot not initialized")
            
    async def stop_bot(self):
        """停止Bot"""
        if self.application:
            await self.application.stop()
            await self.application.shutdown()
            logger.info("Telegram Bot stopped")
            
    async def send_confirmation_request(self, draft: TweetDraft, scheduled_time: datetime, record_id: int) -> bool:
        """发送推文确认请求"""
        try:
            if not self.chat_id:
                logger.error("No chat_id configured for confirmation request")
                return False
                
            # 格式化消息
            message = self._format_confirmation_message(draft, scheduled_time)
            
            # 创建内联键盘
            keyboard = [
                [
                    InlineKeyboardButton("✅ 通过", callback_data=f"approve_{record_id}"),
                    InlineKeyboardButton("❌ 拒绝", callback_data=f"reject_{record_id}")
                ],
                [
                    InlineKeyboardButton("⏰ 延迟30分钟", callback_data=f"delay_{record_id}"),
                    InlineKeyboardButton("✏️ 修改", callback_data=f"edit_{record_id}")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            # 发送消息
            sent_message = await self.bot.send_message(
                chat_id=self.chat_id,
                text=message,
                reply_markup=reply_markup,
                parse_mode='HTML'
            )
            
            # 记录待确认请求
            timeout_time = datetime.now() + timedelta(hours=1)  # 1小时超时
            confirmation = PendingConfirmation(
                draft=draft,
                message_id=sent_message.message_id,
                chat_id=self.chat_id,
                scheduled_time=scheduled_time,
                timeout_time=timeout_time,
                record_id=record_id
            )
            
            self.pending_confirmations[sent_message.message_id] = confirmation
            
            # 设置超时检查
            asyncio.create_task(self._schedule_timeout_check(sent_message.message_id, timeout_time))
            
            logger.info(f"Sent confirmation request for draft {record_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send confirmation request: {e}")
            return False
            
    def _format_confirmation_message(self, draft: TweetDraft, scheduled_time: datetime) -> str:
        """格式化确认消息"""
        time_str = scheduled_time.strftime("%Y-%m-%d %H:%M ET")
        
        message = f"<b>📝 定时推文确认</b>\n\n"
        message += f"<b>⏰ 计划时间:</b> {time_str}\n\n"
        
        if len(draft.thread_parts) > 1:
            message += f"<b>📄 Thread内容 ({len(draft.thread_parts)} 部分):</b>\n\n"
            for i, part in enumerate(draft.thread_parts):
                message += f"<code>{i+1}. {part}</code>\n\n"
        else:
            message += f"<b>📄 推文内容:</b>\n\n"
            message += f"<code>{draft.content}</code>\n\n"
            
        message += f"<b>📊 数据源:</b> {', '.join(draft.news_sources[:3])}\n"
        message += f"<b>📈 信号:</b> {len(draft.market_signals)} 个\n"
        message += f"<b>⭐ 优先级:</b> {draft.priority}\n"
        message += f"<b>✅ 合规:</b> {draft.compliance_score:.2f}\n\n"
        
        message += "<b>请在60分钟内确认:</b>"
        
        return message
        
    async def _handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """处理回调按钮"""
        try:
            query = update.callback_query
            await query.answer()  # 确认收到回调
            
            message_id = query.message.message_id
            callback_data = query.data
            
            if message_id not in self.pending_confirmations:
                await query.edit_message_text("❌ 确认请求已过期或无效")
                return
                
            confirmation = self.pending_confirmations[message_id]
            action, record_id = callback_data.split('_', 1)
            record_id = int(record_id)
            
            if action == "approve":
                await self._handle_approval(query, confirmation)
            elif action == "reject":
                await self._handle_rejection(query, confirmation)  
            elif action == "delay":
                await self._handle_delay(query, confirmation)
            elif action == "edit":
                await self._handle_edit_request(query, confirmation)
                
            # 移除确认请求
            del self.pending_confirmations[message_id]
            
        except Exception as e:
            logger.error(f"Error handling callback: {e}")
            
    async def _handle_approval(self, query, confirmation: PendingConfirmation):
        """处理通过确认"""
        try:
            # 更新数据库状态
            await self.database.update_tweet_status(
                confirmation.record_id,
                'approved'
            )
            
            # 调用确认回调
            if self.confirmation_callback:
                await self.confirmation_callback('approved', confirmation.record_id, confirmation.draft)
                
            await query.edit_message_text(
                f"✅ <b>推文已确认</b>\n\n"
                f"将在 {confirmation.scheduled_time.strftime('%H:%M ET')} 自动发布\n\n"
                f"<code>{confirmation.draft.content[:100]}{'...' if len(confirmation.draft.content) > 100 else ''}</code>",
                parse_mode='HTML'
            )
            
            logger.info(f"Tweet {confirmation.record_id} approved")
            
        except Exception as e:
            logger.error(f"Error handling approval: {e}")
            
    async def _handle_rejection(self, query, confirmation: PendingConfirmation):
        """处理拒绝确认"""
        try:
            # 更新数据库状态
            await self.database.update_tweet_status(
                confirmation.record_id,
                'rejected'
            )
            
            # 调用确认回调
            if self.confirmation_callback:
                await self.confirmation_callback('rejected', confirmation.record_id, confirmation.draft)
                
            await query.edit_message_text(
                f"❌ <b>推文已取消</b>\n\n"
                f"原定 {confirmation.scheduled_time.strftime('%H:%M ET')} 的推文不会发布\n\n"
                f"<s>{confirmation.draft.content[:100]}{'...' if len(confirmation.draft.content) > 100 else ''}</s>",
                parse_mode='HTML'
            )
            
            logger.info(f"Tweet {confirmation.record_id} rejected")
            
        except Exception as e:
            logger.error(f"Error handling rejection: {e}")
            
    async def _handle_delay(self, query, confirmation: PendingConfirmation):
        """处理延迟确认"""
        try:
            # 延迟30分钟
            new_scheduled_time = confirmation.scheduled_time + timedelta(minutes=30)
            
            # 这里应该更新调度系统，暂时只更新显示
            await query.edit_message_text(
                f"⏰ <b>推文已延迟</b>\n\n"
                f"新的发布时间: {new_scheduled_time.strftime('%H:%M ET')}\n\n"
                f"<code>{confirmation.draft.content[:100]}{'...' if len(confirmation.draft.content) > 100 else ''}</code>\n\n"
                f"延迟功能需要调度系统配合实现",
                parse_mode='HTML'
            )
            
            logger.info(f"Tweet {confirmation.record_id} delayed to {new_scheduled_time}")
            
        except Exception as e:
            logger.error(f"Error handling delay: {e}")
            
    async def _handle_edit_request(self, query, confirmation: PendingConfirmation):
        """处理编辑请求"""
        try:
            await query.edit_message_text(
                f"✏️ <b>编辑功能</b>\n\n"
                f"当前版本不支持直接编辑，请:\n"
                f"1. 拒绝当前推文\n"
                f"2. 联系系统管理员手动调整\n\n"
                f"或等待下一个版本的编辑功能",
                parse_mode='HTML'
            )
            
            logger.info(f"Edit requested for tweet {confirmation.record_id}")
            
        except Exception as e:
            logger.error(f"Error handling edit request: {e}")
            
    async def _schedule_timeout_check(self, message_id: int, timeout_time: datetime):
        """安排超时检查"""
        try:
            # 计算等待时间
            wait_seconds = (timeout_time - datetime.now()).total_seconds()
            if wait_seconds > 0:
                await asyncio.sleep(wait_seconds)
                
            # 检查是否仍在待确认列表中
            if message_id in self.pending_confirmations:
                confirmation = self.pending_confirmations[message_id]
                
                # 标记为超时
                await self.database.update_tweet_status(
                    confirmation.record_id,
                    'timeout'
                )
                
                # 发送超时通知
                await self.bot.edit_message_text(
                    chat_id=confirmation.chat_id,
                    message_id=message_id,
                    text=f"⏰ <b>确认超时</b>\n\n"
                         f"推文确认已超时，将跳过发布\n\n"
                         f"<s>{confirmation.draft.content[:100]}{'...' if len(confirmation.draft.content) > 100 else ''}</s>",
                    parse_mode='HTML'
                )
                
                # 移除确认请求
                del self.pending_confirmations[message_id]
                
                logger.warning(f"Tweet {confirmation.record_id} confirmation timed out")
                
        except Exception as e:
            logger.error(f"Error in timeout check: {e}")
            
    async def _handle_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """处理/start命令"""
        try:
            chat_id = update.effective_chat.id
            user = update.effective_user
            
            message = f"🤖 <b>Crypto Twitter Agent Bot</b>\n\n"
            message += f"Hello {user.first_name}!\n\n"
            message += f"<b>Your Chat ID:</b> <code>{chat_id}</code>\n\n"
            message += f"请将此Chat ID配置到系统中以接收推文确认通知。\n\n"
            message += f"使用 /help 查看更多命令"
            
            await update.message.reply_text(message, parse_mode='HTML')
            
            logger.info(f"Start command from user {user.id} in chat {chat_id}")
            
        except Exception as e:
            logger.error(f"Error handling start command: {e}")
            
    async def _handle_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """处理/status命令"""
        try:
            pending_count = len(self.pending_confirmations)
            
            message = f"📊 <b>系统状态</b>\n\n"
            message += f"待确认推文: {pending_count} 条\n\n"
            
            if self.pending_confirmations:
                message += "<b>待确认列表:</b>\n"
                for i, (msg_id, conf) in enumerate(self.pending_confirmations.items()):
                    time_left = (conf.timeout_time - datetime.now()).total_seconds() / 60
                    message += f"{i+1}. 计划: {conf.scheduled_time.strftime('%H:%M')} (剩余: {time_left:.0f}分钟)\n"
                    
            await update.message.reply_text(message, parse_mode='HTML')
            
        except Exception as e:
            logger.error(f"Error handling status command: {e}")
            
    async def _handle_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """处理/help命令"""
        try:
            message = f"🆘 <b>帮助</b>\n\n"
            message += f"<b>可用命令:</b>\n"
            message += f"/start - 开始使用，获取Chat ID\n"
            message += f"/status - 查看系统状态\n"
            message += f"/help - 显示此帮助\n\n"
            message += f"<b>推文确认:</b>\n"
            message += f"• ✅ 通过 - 确认发布推文\n"
            message += f"• ❌ 拒绝 - 取消推文发布\n"
            message += f"• ⏰ 延迟 - 推迟30分钟发布\n"
            message += f"• ✏️ 修改 - 编辑推文内容\n\n"
            message += f"确认请求会在60分钟后自动超时"
            
            await update.message.reply_text(message, parse_mode='HTML')
            
        except Exception as e:
            logger.error(f"Error handling help command: {e}")
            
    def set_confirmation_callback(self, callback: Callable):
        """设置确认回调函数"""
        self.confirmation_callback = callback
        
    async def send_notification(self, message: str):
        """发送通知消息"""
        try:
            if self.chat_id:
                await self.bot.send_message(
                    chat_id=self.chat_id,
                    text=message,
                    parse_mode='HTML'
                )
                
        except Exception as e:
            logger.error(f"Error sending notification: {e}")
            
    async def send_system_alert(self, alert_type: str, details: str):
        """发送系统警报"""
        try:
            emoji_map = {
                'error': '🚨',
                'warning': '⚠️',
                'info': 'ℹ️',
                'success': '✅'
            }
            
            emoji = emoji_map.get(alert_type, '📢')
            message = f"{emoji} <b>系统警报</b>\n\n{details}"
            
            await self.send_notification(message)
            
        except Exception as e:
            logger.error(f"Error sending system alert: {e}")
            
    def get_pending_confirmations_count(self) -> int:
        """获取待确认数量"""
        return len(self.pending_confirmations)