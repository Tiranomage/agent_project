import os
import logging
import json
import asyncio
import requests
from typing import Optional
from telegram import Update, BotCommand
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes
)
from pythonjsonlogger import jsonlogger
from database import SQLiteSaver
from agent import AgentManager, check_ollama_server
from utils import detect_tool

# Configure logging
logger = logging.getLogger()
logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))

# Create console handler with JSON formatting
console_handler = logging.StreamHandler()
formatter = jsonlogger.JsonFormatter(
    '%(asctime)s %(name)s %(levelname)s %(message)s %(threadName)s %(process)d'
)
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

class TelegramBot:
    def __init__(self):
        self.token = os.getenv("TELEGRAM_BOT_TOKEN")
        if not self.token:
            raise ValueError("TELEGRAM_BOT_TOKEN environment variable not set")
        
        self.application = Application.builder().token(self.token).build()
        self.agent_manager = None
        self.checkpointer = SQLiteSaver()
        self.is_initialized = False
        self.initialization_error = None
    
    def register_handlers(self):
        """Register command and message handlers"""
        self.application.add_handler(CommandHandler("start", self.start_command))
        self.application.add_handler(CommandHandler("help", self.help_command))
        self.application.add_handler(CommandHandler("status", self.status_command))
        self.application.add_handler(CommandHandler("new", self.new_conversation))
        self.application.add_handler(CommandHandler("clear", self.clear_conversation))
        self.application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
    
    async def check_server_status(self):
        """Check status of all required servers"""
        status = {}
        
        # Check Ollama server
        ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434")
        status["ollama"] = {
            "url": ollama_url,
            "status": check_ollama_server(ollama_url)
        }
        
        # Check Tavily API if key is set
        tavily_key = os.getenv("TAVILY_API_KEY")
        status["tavily"] = {
            "configured": bool(tavily_key),
            "status": "not_checked" if not tavily_key else "configured"
        }
        
        # Check OpenWeather API if key is set
        weather_key = os.getenv("OPENWEATHER_API_KEY")
        status["weather"] = {
            "configured": bool(weather_key),
            "status": "not_checked" if not weather_key else "configured"
        }
        
        # Check Exchange Rate API if key is set
        exchange_key = os.getenv("EXCHANGE_RATE_API_KEY")
        status["exchange"] = {
            "configured": bool(exchange_key),
            "status": "not_checked" if not exchange_key else "configured"
        }
        
        return status
    
    async def initialize_components(self):
        """Initialize all components before starting the bot"""
        try:
            logger.info("Initializing agent components...")
            
            # Check server status first
            status = await self.check_server_status()
            
            if not status["ollama"]["status"]:
                error_msg = (
                    "❌ Ollama server is not accessible!\n"
                    f"URL: {status['ollama']['url']}\n"
                    "Please start Ollama server before running the bot."
                )
                logger.error(error_msg)
                self.initialization_error = error_msg
                return False
            
            # Initialize agent manager
            self.agent_manager = AgentManager(self.checkpointer)
            
            # Set bot description and commands
            bot = self.application.bot
            await bot.set_my_description("AI агент с доступом к инструментам для поиска информации, конвертации валют и проверки погоды")
            await bot.set_my_short_description("AI агент с полезными инструментами")
            
            # Set bot commands
            await bot.set_my_commands([
                BotCommand("start", "Начать работу с ботом"),
                BotCommand("help", "Показать помощь"),
                BotCommand("new", "Начать новый диалог"),
                BotCommand("clear", "Очистить историю"),
                BotCommand("status", "Проверить статус серверов"),
            ])
            
            self.is_initialized = True
            logger.info("All components initialized successfully")
            return True
        except Exception as e:
            error_msg = f"❌ Failed to initialize components: {str(e)}"
            logger.error(error_msg, exc_info=True)
            self.initialization_error = error_msg
            return False
    
    async def send_initialization_error(self, update: Update):
        """Send initialization error message to user"""
        error_msg = (
            "❌ Бот не может обработать ваш запрос из-за ошибки инициализации.\n\n"
            f"Детали ошибки:\n{self.initialization_error}\n\n"
            "Пожалуйста, свяжитесь с администратором или попробуйте позже."
        )
        await update.message.reply_text(error_msg)
    
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /start command"""
        if not self.is_initialized:
            await self.send_initialization_error(update)
            return
    
        welcome_message = (
            "🤖 Привет! Я - AI агент с доступом к полезным инструментам.\n\n"
            "Я могу помочь вам с:\n"
            "• 💱 Конвертацией валют (доллары, евро, рубли и другие)\n"
            "• 🌤 Проверкой погоды в любом городе\n"
            "• 🔍 Поиском информации в интернете\n"
            "• 📰 Поиском последних новостей по любой теме\n\n"
            "Просто задайте ваш вопрос, и я выберу подходящий инструмент для ответа!\n\n"
            "Примеры запросов:\n"
            "• '100 долларов в рубли'\n"
            "• 'Какая погода в Москве?'\n"
            "• 'Последние новости о AI'\n"
            "• 'Как работает квантовый компьютер?'"
        )
        await update.message.reply_text(welcome_message)
        logger.info(f"Start command received from user {update.effective_user.id}")
    
    async def status_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Check status of all servers"""
        try:
            status = await self.check_server_status()
            
            status_message = "📊 Статус серверов:\n\n"
            
            # Ollama status
            ollama_status = "✅ Доступен" if status["ollama"]["status"] else "❌ Недоступен"
            status_message += f"• Ollama: {ollama_status}\n  URL: {status['ollama']['url']}\n\n"
            
            # Tavily status
            tavily_status = "✅ Настроен" if status["tavily"]["configured"] else "❌ Не настроен"
            status_message += f"• Tavily Search: {tavily_status}\n"
            
            # Weather status
            weather_status = "✅ Настроен" if status["weather"]["configured"] else "❌ Не настроен"
            status_message += f"• OpenWeather: {weather_status}\n"
            
            # Exchange rate status
            exchange_status = "✅ Настроен" if status["exchange"]["configured"] else "❌ Не настроен"
            status_message += f"• ExchangeRate-API: {exchange_status}\n\n"
            
            # Overall status
            if status["ollama"]["status"] and status["tavily"]["configured"] and status["weather"]["configured"]:
                status_message += "🟢 Все основные сервисы работают корректно!"
            else:
                status_message += "🟡 Некоторые сервисы не настроены. Бот может работать не во всех режимах."
            
            await update.message.reply_text(status_message)
            logger.info(f"Status command received from user {update.effective_user.id}")
        except Exception as e:
            logger.error(f"Error in status command: {str(e)}")
            await update.message.reply_text(f"❌ Ошибка при проверке статуса: {str(e)}")
    
    async def new_conversation(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Start a new conversation"""
        if not self.is_initialized:
            await self.send_initialization_error(update)
            return
        
        user_id = update.effective_user.id
        thread_id = f"user_{user_id}_conv_{int(context.application.bot_data.get('conversation_count', 0)) + 1}"
        
        context.user_data["thread_id"] = thread_id
        context.application.bot_data["conversation_count"] = context.application.bot_data.get('conversation_count', 0) + 1
        
        await update.message.reply_text("🆕 Начинаем новый диалог!")
        logger.info(f"New conversation started for user {user_id}, thread_id: {thread_id}")
    
    async def clear_conversation(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Clear current conversation history"""
        if not self.is_initialized:
            await self.send_initialization_error(update)
            return
        
        user_id = update.effective_user.id
        thread_id = context.user_data.get("thread_id", f"user_{user_id}")
        
        try:
            # Clear the state for this thread
            result = await self.agent_manager.clear_conversation(thread_id)
            
            if result:
                await update.message.reply_text("🧹 История диалога очищена!")
                logger.info(f"Conversation history cleared for user {user_id}, thread_id: {thread_id}")
            else:
                await update.message.reply_text("❌ Не удалось полностью очистить историю диалога.")
        except Exception as e:
            logger.error(f"Error clearing conversation: {str(e)}")
            await update.message.reply_text("❌ Произошла ошибка при очистке истории диалога.")
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle incoming text messages"""
        # Check if bot is initialized
        if not self.is_initialized:
            await self.send_initialization_error(update)
            logger.warning(f"Received message before bot initialization from user {update.effective_user.id}")
            return
    
        user_id = update.effective_user.id
        username = update.effective_user.username or update.effective_user.first_name
        message_text = update.message.text
    
        logger.info(f"📧 Received message from user {user_id} ({username}): {message_text}")
    
        try:
            # Get or create thread_id for this conversation
            thread_id = context.user_data.get("thread_id", f"user_{user_id}")
            context.user_data["thread_id"] = thread_id
        
            # Show typing indicator
            await update.message.chat.send_action("typing")
        
            # Log tool detection
            tool_name = detect_tool(message_text)
            logger.info(f"🔧 AUTO-DETECTED TOOL for '{message_text}': {tool_name}")
        
            # Get response from agent
            response = await self.agent_manager.get_response(message_text, thread_id)
        
            # Send response to user
            await update.message.reply_text(response)
            logger.info(f"✅ Sent response to user {user_id}: {response[:100]}...")
        
        except Exception as e:
            error_message = f"❌ Произошла ошибка при обработке вашего запроса: {str(e)}"
            logger.error(f"❌ Error handling message from user {user_id}: {str(e)}", exc_info=True)
            await update.message.reply_text(error_message)
    
    async def stop_application(self):
        """Gracefully stop the application"""
        try:
            logger.info("Stopping bot application...")
            if hasattr(self.application, 'updater') and self.application.updater.running:
                await self.application.updater.stop()
            await self.application.stop()
            await self.application.shutdown()
            self.checkpointer.close()
            logger.info("Bot application stopped successfully")
        except Exception as e:
            logger.error(f"Error stopping application: {str(e)}", exc_info=True)
    
    async def run(self):
        """Start the bot"""
        self.register_handlers()
        
        logger.info("Starting bot initialization...")
        
        # Initialize components before starting polling
        init_success = await self.initialize_components()
        if not init_success:
            logger.error("Failed to initialize bot components. Bot will run in limited mode.")
        
        try:
            await self.application.initialize()
            await self.application.start()
            await self.application.updater.start_polling()
            
            logger.info("Bot is running. Press Ctrl+C to stop.")
            stop_signal = asyncio.Event()
            
            def signal_handler():
                stop_signal.set()
            
            # Setup signal handlers for graceful shutdown
            try:
                import signal
                loop = asyncio.get_running_loop()
                loop.add_signal_handler(signal.SIGINT, signal_handler)
                loop.add_signal_handler(signal.SIGTERM, signal_handler)
            except NotImplementedError:
                # Windows doesn't support add_signal_handler
                pass
            
            while not stop_signal.is_set():
                await asyncio.sleep(1)
                
        except asyncio.CancelledError:
            logger.info("Bot shutdown requested")
        except Exception as e:
            logger.error(f"Critical error in bot run: {str(e)}", exc_info=True)
        finally:
            await self.stop_application()
        
    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /help command"""
        if not self.is_initialized:
            await self.send_initialization_error(update)
            return
    
        help_message = (
            "ℹ️ Доступные команды:\n"
            "/start - Начать работу с ботом\n"
            "/help - Показать это сообщение\n"
            "/new - Начать новый диалог\n"
            "/clear - Очистить историю текущего диалога\n"
            "/status - Проверить статус серверов\n\n"
            "🔹 Мои возможности:\n"
            "💱 Конвертер валют:\n"
            "   • '100 USD to RUB'\n"
            "   • '50 евро в рубли'\n"
            "   • '1000 рублей сколько в долларах?'\n\n"
            "🌤 Проверка погоды:\n"
            "   • 'Погода в Екатеринбурге'\n"
            "   • 'Какая температура в Лондоне?'\n\n"
            "🔍 Поиск информации:\n"
            "   • 'Кто такой Илон Маск?'\n"
            "   • 'Как приготовить борщ?'\n"
            "   • 'Что такое блокчейн?'\n\n"
            "📰 Поиск новостей:\n"
            "   • 'Последние новости о AI'\n"
            "   • 'Новости технологий сегодня'\n"
            "   • 'Что случилось в мире за сегодня?'"
        )
        await update.message.reply_text(help_message)
        logger.info(f"Help command received from user {update.effective_user.id}")