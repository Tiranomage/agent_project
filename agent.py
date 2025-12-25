import os
import logging
import re
import requests
import asyncio
from typing import Dict, Any, List, Optional, Tuple
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import StrOutputParser
try:
    from langchain_ollama import ChatOllama
except ImportError:
    from langchain_community.chat_models import ChatOllama
    logging.warning("Using deprecated ChatOllama from langchain_community. Please install langchain-ollama package.")
from langchain_core.runnables import RunnablePassthrough
from tools import currency_converter, get_weather, web_search, search_news
from utils import detect_tool, get_tool_parameters

logger = logging.getLogger(__name__)

def check_ollama_server(url: str = "http://localhost:11434") -> bool:
    """Check if Ollama server is running and accessible"""
    try:
        response = requests.get(f"{url}/api/tags", timeout=5)
        if response.status_code == 200:
            logger.info(f"Ollama server is running at {url}")
            return True
        else:
            logger.warning(f"Ollama server returned status code: {response.status_code}")
            return False
    except requests.exceptions.RequestException as e:
        logger.error(f"Cannot connect to Ollama server at {url}: {str(e)}")
        return False

def get_available_models(url: str = "http://localhost:11434") -> List[str]:
    """Get list of available models from Ollama server"""
    try:
        response = requests.get(f"{url}/api/tags", timeout=5)
        if response.status_code == 200:
            data = response.json()
            models = [model['name'] for model in data.get('models', [])]
            logger.info(f"Available models: {models}")
            return models
        return []
    except Exception as e:
        logger.error(f"Error fetching available models: {str(e)}")
        return []

def select_best_model(available_models: List[str]) -> str:
    """Select the best available model for our needs"""
    # Preference order for models
    preferred_models = [
        "mistral",
        "openhermes",
        "neural-chat",
        "starling-lm",
        "llama3:instruct", 
        "llama3",
        "phi",
        "dolphin-phi"
    ]
    
    for model in preferred_models:
        if model in available_models:
            logger.info(f"Selected preferred model: {model}")
            return model
    
    # Fallback to first available model
    if available_models:
        logger.warning(f"No preferred model found. Using first available: {available_models[0]}")
        return available_models[0]
    
    raise ValueError("No models available in Ollama. Please pull a model first.")

def detect_tool(user_query: str) -> str:
    """
    Manually detect which tool to use based on the user query
    Returns: "search_news", "currency_converter", "weather", "web_search", or "none"
    """
    user_query = user_query.lower().strip()
    logger.debug(f"🔍 Detecting tool for query: '{user_query}'")
    
    # NEWS SEARCH - Highest priority with multiple detection methods
    if is_news_query(user_query):
        logger.info("📰 Detected NEWS search request")
        return "search_news"
    
    # CURRENCY CONVERTER
    if is_currency_query(user_query):
        logger.info("💱 Detected CURRENCY converter request")
        return "currency_converter"
    
    # WEATHER
    if is_weather_query(user_query):
        logger.info("🌦️ Detected WEATHER request")
        return "weather"
    
    # WEB SEARCH - Default for informational queries
    if is_web_search_query(user_query):
        logger.info("🔍 Detected WEB search request")
        return "web_search"
    
    logger.info("💭 No specific tool detected, using general conversation")
    return "none"

def is_news_query(query: str) -> bool:
    """Detect if query is about news"""
    # News keywords with high priority
    news_keywords = [
        "новост", "сегодня", "вчера", "сейчас", "только что", 
        "последн", "свеж", "актуальн", "событи", "происшеств",
        "новост", "дайджест", "обзор", "итог", "результат",
        "news", "today", "yesterday", "breaking", "latest", 
        "headlines", "update", "happening", "occurred", "event",
        "trending", "viral", "just happened", "digest", "summary",
        "что случилось", "что нового", "что произошло", "свежак",
        "горяч", "только что", "минуту назад", "час назад"
    ]
    
    # News topics that should trigger news search
    news_topics = [
        "мир", "россия", "украина", "сша", "политик", "экономик",
        "технологии", "ai", "искусственный интеллект", "наука", "космос",
        "спорт", "футбол", "хоккей", "баскетбол", "олимпиад",
        "культура", "кино", "музык", "шоу", "знаменитост",
        "здоровье", "медицина", "коронавирус", "пандемия",
        "бизнес", "финансы", "биржа", "криптовалюта", "биткоин",
        "игры", "киберспорт", "it", "программирование", "гаджеты"
    ]
    
    # Check for news keywords
    has_news_keyword = any(keyword in query for keyword in news_keywords)
    
    # Check for news topics
    has_news_topic = any(topic in query for topic in news_topics)
    
    # Check for time indicators with news context
    time_indicators = ["сегодня", "вчера", "на этой неделе", "в этом месяце", "только что"]
    has_time_indicator = any(indicator in query for indicator in time_indicators)
    
    # Check for explicit news requests
    explicit_news_requests = [
        r'новост[аиь] (?:о|про|по) ',
        r'последн[ие] (?:новост[аиь]|событи[яи])',
        r'свеж[аие] (?:новост[аиь]|инфо)',
        r'что случил[оось] (?:сегодня|вчера)',
        r'что нового (?:сегодня|в мире)',
        r'актуальн[аыие] (?:новост[аиь]|событи[яи])',
        r'news about',
        r'latest news on',
        r'breaking news',
        r'what happened today',
        r'what\'s new today'
    ]
    
    has_explicit_news_request = any(re.search(pattern, query) for pattern in explicit_news_requests)
    
    # Special patterns for news detection
    news_patterns = [
        r'^новост[аиь]',
        r'^последн[ие] новости',
        r'^свеж[аие] новости',
        r'^что случилось',
        r'^что нового',
        r'новост[аиь] за (?:сегодня|вчера|неделю)',
        r'дайджест (?:новостей|событий)'
    ]
    
    has_news_pattern = any(re.search(pattern, query) for pattern in news_patterns)
    
    # Combined logic for news detection
    is_news = (
        has_explicit_news_request or
        has_news_pattern or
        (has_news_keyword and (has_news_topic or has_time_indicator or len(query.split()) <= 5)) or
        (has_news_topic and has_time_indicator)
    )
    
    if is_news:
        logger.debug(f"📰 News detection details - keyword: {has_news_keyword}, topic: {has_news_topic}, time: {has_time_indicator}, explicit: {has_explicit_news_request}")
    
    return is_news

def is_currency_query(query: str) -> bool:
    """Detect if query is about currency conversion"""
    currency_patterns = [
        r'\d+\s*(?:доллар|евро|рубль|usd|eur|rub|юань|йена|фунт|chf|cad|aud|gbp|jpy|cny)\b',
        r'\b(?:конвертировать|обменять|курс|валют|доллар|евро|рубль|юань|йена|фунт)\b',
        r'\d+\s+(?:в|to)\s+\w+',
        r'\b(?:сколько|how much)\b.*\b(?:доллар|евро|рубль|usd|eur|rub)\b',
        r'\b(?:usd|eur|rub|jpy|gbp|chf|cad|aud|cny)\b.*\b(?:to|в)\b',
        r'\b(?:стоит|равно|будет)\b.*\b(?:доллар|евро|рубль)\b',
        r'\b(?:купить|продать)\b.*\b(?:валют|доллар|евро|рубль)\b',
        r'\b(?:конверт|обмен)\b.*\b(?:курс|сумм)\b'
    ]
    
    return any(re.search(pattern, query) for pattern in currency_patterns)

def is_weather_query(query: str) -> bool:
    """Detect if query is about weather"""
    weather_keywords = [
        "погода", "температура", "влажность", "ветер", "градус", 
        "облачно", "дождь", "солнечно", "метео", "погод",
        "weather", "temperature", "humidity", "wind", "degree",
        "cloudy", "rain", "sunny", "forecast", "прогноз", "давление"
    ]
    
    city_indicators = [
        " в ", " во ", " на ", " город", " столиц", 
        "moscow", "london", "paris", "new york", "tokyo", "екатеринбург", "москва", "петербург"
    ]
    
    has_weather_keyword = any(keyword in query for keyword in weather_keywords)
    has_city_indicator = any(indicator in query for indicator in city_indicators) or re.search(r'[а-яa-z]{3,}', query)
    
    return has_weather_keyword and has_city_indicator

def is_web_search_query(query: str) -> bool:
    """Detect if query requires web search"""
    # Questions and informational queries
    question_indicators = [
        "кто такой", "что такое", "как сделать", "почему", "зачем", "где", "когда",
        "кто", "что", "как", "почему", "зачем", "где", "когда", "сколько", "который",
        "who is", "what is", "how to", "why", "where", "when", "how much", "which"
    ]
    
    informational_keywords = [
        "история", "биография", "рецепт", "инструкция", "определение", 
        "значение", "происхождение", "способ", "метод", "алгоритм",
        "history", "biography", "recipe", "instructions", "definition",
        "meaning", "origin", "way", "method", "algorithm"
    ]
    
    # Check if query is a question or asks for information
    is_question = query.endswith("?") or any(indicator in query for indicator in question_indicators)
    has_informational_keyword = any(keyword in query for keyword in informational_keywords)
    
    # Complex queries likely need web search
    is_complex = len(query.split()) > 4
    
    return is_question or has_informational_keyword or is_complex

class AgentManager:
    def __init__(self, checkpointer):
        self.checkpointer = checkpointer
        self.llm = self._initialize_llm()
        self.tools = self._initialize_tools()
        self.output_parser = StrOutputParser()
    
    def _initialize_llm(self):
        """Initialize the language model with proper error handling"""
        ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434")
        
        # Check if Ollama server is running
        if not check_ollama_server(ollama_url):
            error_msg = (
                f"❌ Ollama server is not accessible at {ollama_url}.\n"
                "Please ensure Ollama is installed and running:\n"
                "1. Download and install Ollama from https://ollama.com/\n"
                "2. Start the Ollama application\n"
                "3. Run in terminal: ollama pull mistral\n"
                "4. Verify server is running: curl http://localhost:11434/api/tags"
            )
            logger.error(error_msg)
            raise ConnectionError("Ollama server not accessible")
        
        # Get available models and select the best one
        available_models = get_available_models(ollama_url)
        if not available_models:
            raise ValueError("No models available in Ollama. Please pull a model first.")
        
        model_name = select_best_model(available_models)
        
        try:
            logger.info(f"Initializing Ollama LLM with URL: {ollama_url}, Model: {model_name}")
            
            # Using Ollama's local model
            llm = ChatOllama(
                base_url=ollama_url,
                model=model_name,
                temperature=0.1,
                num_ctx=4096,
                verbose=True,
                timeout=60.0
            )
            
            # Test connection to Ollama server
            logger.info("Testing connection to Ollama server...")
            test_message = HumanMessage(content="Hello, are you working?")
            response = llm.invoke([test_message])
            logger.info(f"Ollama server connection successful. Test response: {response.content[:100]}...")
            
            return llm
        except Exception as e:
            error_msg = f"Failed to initialize LLM. Error: {str(e)}"
            logger.error(error_msg)
            raise
    
    def _initialize_tools(self):
        """Initialize agent tools"""
        try:
            tools = {
                "currency_converter": currency_converter,
                "weather": get_weather,
                "web_search": web_search,
                "search_news": search_news
            }
            
            logger.info(f"Intialized {len(tools)} tools with descriptions:")
            logger.info(f"- currency_converter: Конвертер валют для конвертации между разными валютами")
            logger.info(f"- weather: Получение текущей погоды для любого города")
            logger.info(f"- web_search: Поиск актуальной информации в интернете")
            logger.info(f"- search_news: Поиск последних новостей по заданной теме")
            
            return tools
        except Exception as e:
            logger.error(f"Failed to initialize tools: {str(e)}")
            raise
    
    async def get_response(self, user_message: str, thread_id: str):
        """Get response from the agent for a user message with manual tool selection"""
        try:
            # Retrieve previous state from checkpointer
            saved_state = await self.checkpointer.aget(thread_id) or {"messages": []}
            
            # Add new message to history
            messages = saved_state["messages"]
            messages.append(HumanMessage(content=user_message))
            
            # Detect which tool to use
            tool_name = detect_tool(user_message)
            logger.info(f"🔍 Detected tool for query '{user_message}': {tool_name}")
            
            # Handle tool execution
            tool_response = None
            if tool_name in self.tools:
                tool = self.tools[tool_name]
                
                # Get tool-specific parameters
                tool_params = get_tool_parameters(tool_name, user_message)
                
                # Execute the tool
                logger.info(f"🔧 Executing tool '{tool_name}' with parameters: {tool_params}")
                tool_response = await asyncio.to_thread(tool.invoke, tool_params)
            else:
                logger.info("💭 No specific tool needed, using LLM directly")
            
            # Create context for LLM
            context = ""
            if tool_response:
                context = f"Результат выполнения инструмента ({tool_name}):\n{tool_response}\n\n"
            
            # Create prompt template
            prompt = ChatPromptTemplate.from_messages([
                ("system", "Ты полезный AI-ассистент с доступом к инструментам. Тебе предоставлены результаты работы инструментов. Отвечай на русском языке, будь вежлив и информативен."),
                MessagesPlaceholder(variable_name="history"),
                ("human", "{input}"),
                ("system", "Контекст от инструментов:\n{context}")
            ])
            
            # Create chain
            chain = (
                RunnablePassthrough.assign(
                    history=lambda x: x["history"],
                    input=lambda x: x["input"],
                    context=lambda x: x["context"]
                )
                | prompt
                | self.llm
                | self.output_parser
            )
            
            # Prepare inputs
            chain_input = {
                "history": messages[:-1],  # All messages except the last one
                "input": user_message,
                "context": context
            }
            
            # Get response from LLM
            logger.info("🧠 Generating final response with LLM...")
            response = await chain.ainvoke(chain_input)
            
            # Create AI message
            ai_message = AIMessage(content=response)
            messages.append(ai_message)
            
            # Save updated state
            await self.checkpointer.aset(thread_id, {"messages": messages})
            
            return response
                
        except Exception as e:
            logger.error(f"Error getting agent response: {str(e)}", exc_info=True)
            return f"❌ Ошибка при генерации ответа: {str(e)}. Пожалуйста, попробуйте переформулировать запрос."
    
    async def clear_conversation(self, thread_id: str):
        """Clear conversation history for a thread"""
        try:
            success = await self.checkpointer.aclear_thread(thread_id)
            if success:
                logger.info(f"Successfully cleared conversation for thread {thread_id}")
            else:
                logger.warning(f"Failed to clear conversation for thread {thread_id}")
            return success
        except Exception as e:
            logger.error(f"Error clearing conversation for thread {thread_id}: {str(e)}")
            return False

def get_tool_parameters(tool_name: str, user_query: str) -> Dict[str, Any]:
    """Extract parameters for different tools from user query"""
    if tool_name == "currency_converter":
        # For currency converter, pass the whole query as it has complex parsing logic
        return {"query": user_query}
    
    elif tool_name == "weather":
        # Extract city name from query
        city_match = re.search(r'погода\s+(?:в|во)?\s*([а-яa-zё\-\s]+)', user_query.lower())
        if not city_match:
            city_match = re.search(r'([а-яa-zё\-\s]+)\s+погода', user_query.lower())
        if city_match:
            city = city_match.group(1).strip().capitalize()
            return {"city": city}
        return {"city": "Moscow"}  # Default city
    
    elif tool_name == "web_search":
        # For web search, pass the whole query
        return {"query": user_query}
    
    elif tool_name == "search_news":
        # For news search, extract the topic
        # Remove news-related words to get the core topic
        news_patterns = [
            r'^новост[аиь]\s+(?:о|про|по)?\s*',
            r'^последн[ие]\s+новост[аиь]\s+(?:о|про|по)?\s*',
            r'^свеж[аие]\s+новост[аиь]\s+(?:о|про|по)?\s*',
            r'^что\s+нового\s+(?:в|о|про)?\s*',
            r'^новост[аиь]\s+за\s+(?:сегодня|вчера)\s+(?:о|про|по)?\s*',
            r'news\s+(?:about|on|for)\s+',
            r'latest\s+news\s+(?:about|on|for)\s+',
            r'breaking\s+news\s+(?:about|on|for)\s+'
        ]
        
        topic = user_query.lower()
        for pattern in news_patterns:
            topic = re.sub(pattern, '', topic)
        
        topic = topic.strip()
        if not topic:
            topic = "технологии"  # Default topic
        
        return {"topic": topic}
    
    return {}