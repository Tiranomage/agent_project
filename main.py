import os
import asyncio
import logging
import sys
from dotenv import load_dotenv

# Configure logging first
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Load environment variables
load_dotenv()

async def check_required_env_vars():
    """Check required environment variables"""
    required_vars = ["TELEGRAM_BOT_TOKEN"]
    missing_vars = [var for var in required_vars if not os.getenv(var)]
    
    if missing_vars:
        logging.error(f"❌ Missing required environment variables: {', '.join(missing_vars)}")
        logging.error("Please create a .env file with the following variables:")
        logging.error("TELEGRAM_BOT_TOKEN=your_bot_token")
        return False
    
    # Check recommended variables
    recommended_vars = {
        "TAVILY_API_KEY": "для поиска информации в интернете",
        "OPENWEATHER_API_KEY": "для проверки погоды",
        "EXCHANGE_RATE_API_KEY": "для конвертации валют"
    }
    
    missing_recommended = [var for var in recommended_vars if not os.getenv(var)]
    
    if missing_recommended:
        logging.warning("⚠️ Some recommended API keys are missing:")
        for var in missing_recommended:
            logging.warning(f"  - {var}: {recommended_vars[var]}")
        logging.warning("\nБот будет работать, но некоторые функции могут быть ограничены.")
        logging.warning("Вы можете получить API ключи:")
        logging.warning("• Tavily: https://tavily.com/")
        logging.warning("• OpenWeatherMap: https://openweathermap.org/")
        logging.warning("• ExchangeRate-API: https://www.exchangerate-api.com/")
    
    return True

async def main():
    """Main entry point for the application"""
    # Check environment variables first
    if not await check_required_env_vars():
        sys.exit(1)
    
    try:
        # Import bot after environment check
        from bot import TelegramBot
        
        # Create and run bot
        bot = TelegramBot()
        await bot.run()
    except ImportError as e:
        logging.error(f"❌ Failed to import bot module: {str(e)}")
        logging.error("Please ensure all required packages are installed:")
        logging.error("pip install -r requirements.txt")
        sys.exit(1)
    except Exception as e:
        logging.exception(f"❌ Critical error in application: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    # Fix for Windows event loop policy
    if sys.platform.startswith('win'):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("✅ Application interrupted by user. Shutting down gracefully...")
    except Exception as e:
        logging.exception(f"❌ Application failed to start: {str(e)}")
        sys.exit(1)