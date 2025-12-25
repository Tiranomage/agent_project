import re
import logging
from datetime import datetime
from typing import Dict, Any

logger = logging.getLogger(__name__)

def detect_tool(user_query: str) -> str:
    """
    Enhanced tool detection with detailed scoring system
    Returns: "search_news", "currency_converter", "weather", "web_search", or "none"
    """
    user_query = user_query.lower().strip()
    logger.debug(f"🔍 Detailed tool detection for: '{user_query}'")
    
    # Calculate scores for each tool
    scores = {
        "search_news": calculate_news_score(user_query),
        "currency_converter": calculate_currency_score(user_query),
        "weather": calculate_weather_score(user_query),
        "web_search": calculate_web_search_score(user_query)
    }
    
    # Log all scores for debugging
    for tool, score in scores.items():
        logger.debug(f"📊 {tool.upper()} score: {score:.2f}")
    
    # Find the tool with highest score
    best_tool = max(scores, key=scores.get)
    best_score = scores[best_tool]
    
    # Apply minimum threshold to prevent false positives
    min_threshold = 0.5
    if best_score >= min_threshold:
        logger.info(f"✅ Selected tool: {best_tool} (score: {best_score:.2f})")
        return best_tool
    else:
        logger.info(f"💭 No tool selected (best score: {best_score:.2f} < {min_threshold})")
        return "none"

def calculate_news_score(query: str) -> float:
    """Calculate probability that query is about news (0.0 to 1.0)"""
    score = 0.0
    
    # Explicit news patterns - very high weight
    explicit_news_patterns = [
        r'^новост[аиь]\s+(?:о|про|по)',
        r'^последн[ие]\s+новост[аиь]',
        r'^свеж[аие]\s+новост[аиь]',
        r'^что\s+нового',
        r'^что\s+случилось',
        r'новост[аиь]\s+за\s+(?:сегодня|вчера|неделю)',
        r'дайджест\s+(?:новостей|событий)',
        r'^news\s+(?:about|on)',
        r'^latest\s+news',
        r'^breaking\s+news',
        r'^what\s+happened\s+(?:today|yesterday)',
        r'^what\'?s\s+new\s+(?:today|this week)'
    ]
    
    if any(re.search(pattern, query) for pattern in explicit_news_patterns):
        score += 0.8  # Very high score for explicit news patterns
    
    # News keywords with moderate weight
    news_keywords = [
        "новост", "последн", "свеж", "актуальн", "событи", "происшеств",
        "дайджест", "обзор", "итог", "результат", "только что", "сейчас",
        "вчера", "сегодня", "только что", "минуту назад", "час назад",
        "news", "today", "yesterday", "breaking", "latest", "headlines", 
        "update", "happening", "occurred", "event", "trending", "viral",
        "свежак", "горяч", "только что", "новичок", "актуал", "свежий"
    ]
    
    news_keyword_matches = sum(1 for keyword in news_keywords if keyword in query)
    score += min(news_keyword_matches * 0.15, 0.4)  # Up to 0.4 points
    
    # News topics that increase relevance
    news_topics = [
        "мир", "россия", "украина", "сша", "политик", "экономик",
        "технологии", "ai", "искусственный интеллект", "наука", "космос",
        "спорт", "футбол", "хоккей", "баскетбол", "олимпиад",
        "культура", "кино", "музык", "шоу", "знаменитост",
        "здоровье", "медицина", "коронавирус", "пандемия",
        "бизнес", "финансы", "биржа", "криптовалюта", "биткоин",
        "игры", "киберспорт", "it", "программирование", "гаджеты",
        "world", "russia", "ukraine", "usa", "politics", "economy",
        "technology", "science", "space", "sports", "culture", "health",
        "business", "finance", "crypto", "gadgets", "games"
    ]
    
    news_topic_matches = sum(1 for topic in news_topics if topic in query)
    score += min(news_topic_matches * 0.1, 0.3)  # Up to 0.3 points
    
    # Time indicators with news context
    time_indicators = ["сегодня", "вчера", "на этой неделе", "в этом месяце", "только что", "сейчас"]
    has_time_indicator = any(indicator in query for indicator in time_indicators)
    
    if has_time_indicator:
        score += 0.2
    
    # Normalize score to max 1.0
    return min(score, 1.0)

def calculate_currency_score(query: str) -> float:
    """Calculate probability that query is about currency conversion (0.0 to 1.0)"""
    score = 0.0
    
    # Currency conversion patterns
    currency_patterns = [
        r'\d+\s*(?:доллар|евро|рубль|usd|eur|rub|юань|йена|фунт|chf|cad|aud|gbp|jpy|cny)\b',
        r'\d+\s+(?:в|to)\s+\w+',
        r'\b(?:конвертировать|обменять|курс|валют)\b',
        r'\b(?:сколько|how much)\b.*\b(?:доллар|евро|рубль|usd|eur|rub)\b',
        r'\b(?:usd|eur|rub|jpy|gbp|chf|cad|aud|cny)\b.*\b(?:to|в)\b',
        r'\b(?:стоит|равно|будет)\b.*\b(?:доллар|евро|рубль)\b',
        r'\b(?:купить|продать)\b.*\b(?:валют|доллар|евро|рубль)\b',
        r'\b(?:конверт|обмен)\b.*\b(?:курс|сумм)\b'
    ]
    
    pattern_matches = sum(1 for pattern in currency_patterns if re.search(pattern, query))
    score += min(pattern_matches * 0.3, 0.6)  # Up to 0.6 points
    
    # Currency keywords
    currency_keywords = [
        "доллар", "евро", "рубль", "usd", "eur", "rub", "юань", "йена", "фунт", 
        "chf", "cad", "aud", "gbp", "jpy", "cny", "валют", "курс", "обмен", 
        "конверт", "долл", "евр", "руб", "бакс", "баксов", "бакса",
        "dollar", "euro", "ruble", "currency", "exchange", "convert", "rate"
    ]
    
    currency_keyword_matches = sum(1 for keyword in currency_keywords if keyword in query)
    score += min(currency_keyword_matches * 0.1, 0.4)  # Up to 0.4 points
    
    # If there's a number followed by currency, it's likely a conversion
    if re.search(r'\d+\s*(?:доллар|евро|rub|usd|eur)', query):
        score += 0.3
    
    return min(score, 1.0)

def calculate_weather_score(query: str) -> float:
    """Calculate probability that query is about weather (0.0 to 1.0)"""
    score = 0.0
    
    # Weather keywords
    weather_keywords = [
        "погода", "температура", "влажность", "ветер", "градус", 
        "облачно", "дождь", "солнечно", "метео", "погод",
        "weather", "temperature", "humidity", "wind", "degree",
        "cloudy", "rain", "sunny", "forecast", "прогноз", "давление",
        "градусы", "градусов", "градуса", "тепло", "холодно", "жарко",
        "мороз", "снег", "град", "ветерок", "буря", "шторм"
    ]
    
    weather_keyword_matches = sum(1 for keyword in weather_keywords if keyword in query)
    score += min(weather_keyword_matches * 0.2, 0.5)  # Up to 0.5 points
    
    # City indicators (essential for weather)
    city_indicators = [
        " в ", " во ", " на ", " город", " столиц", " москв", " питер", " екб", " спб",
        "moscow", "london", "paris", "new york", "tokyo", "екатеринбург", "москва", 
        "петербург", "санкт-петербург", "новосибирск", "екб", "мск", "спб"
    ]
    
    has_city_indicator = any(indicator in query for indicator in city_indicators) or re.search(r'[а-яa-z]{3,}', query)
    if has_city_indicator:
        score += 0.4
    
    # Explicit weather patterns
    weather_patterns = [
        r'погода\s+(?:в|во|на|на\s+в)',
        r'температура\s+(?:в|во|на)',
        r'какая\s+погода\s+(?:в|во|на)',
        r'weather\s+(?:in|at|on)',
        r'what\'?s\s+the\s+weather\s+(?:in|at|on)',
        r'how\'?s\s+the\s+weather\s+(?:in|at|on)'
    ]
    
    if any(re.search(pattern, query) for pattern in weather_patterns):
        score += 0.6
    
    return min(score, 1.0)

def calculate_web_search_score(query: str) -> float:
    """Calculate probability that query requires web search (0.0 to 1.0)"""
    score = 0.0
    
    # Question indicators
    question_indicators = [
        "кто", "что", "как", "почему", "зачем", "где", "когда", "сколько", "который",
        "who", "what", "how", "why", "where", "when", "how much", "which"
    ]
    
    has_question = any(indicator in query for indicator in question_indicators) or query.endswith("?")
    if has_question:
        score += 0.3
    
    # Informational keywords
    informational_keywords = [
        "кто такой", "что такое", "как сделать", "почему", "зачем", "где", "когда",
        "история", "биография", "рецепт", "инструкция", "определение", 
        "значение", "происхождение", "способ", "метод", "алгоритм",
        "who is", "what is", "how to", "why", "where", "when", "how to", 
        "history", "biography", "recipe", "instructions", "definition",
        "meaning", "origin", "way", "method", "algorithm", "tutorial"
    ]
    
    info_keyword_matches = sum(1 for keyword in informational_keywords if keyword in query)
    score += min(info_keyword_matches * 0.15, 0.4)  # Up to 0.4 points
    
    # Complex queries (likely need web search)
    word_count = len(query.split())
    if word_count > 4:
        score += min(word_count * 0.05, 0.3)  # Up to 0.3 points for complex queries
    
    # General information patterns
    general_patterns = [
        r'кто\s+такой',
        r'что\s+такое',
        r'как\s+приготовить',
        r'как\s+сделать',
        r'что\s+означает',
        r'кто\s+создал',
        r'где\s+находится',
        r'когда\s+произошло',
        r'who\s+is',
        r'what\s+is',
        r'how\s+to',
        r'what\s+does.*mean',
        r'who\s+created',
        r'where\s+is',
        r'when\s+did'
    ]
    
    general_pattern_matches = sum(1 for pattern in general_patterns if re.search(pattern, query))
    score += min(general_pattern_matches * 0.2, 0.4)  # Up to 0.4 points
    
    return min(score, 1.0)

def get_tool_parameters(tool_name: str, user_query: str) -> Dict[str, Any]:
    """Extract parameters for different tools from user query"""
    if tool_name == "currency_converter":
        # For currency converter, pass the whole query as it has complex parsing logic
        return {"query": user_query}
    
    elif tool_name == "weather":
        # Extract city name from query with multiple fallbacks
        city = extract_city_from_query(user_query)
        return {"city": city}
    
    elif tool_name == "web_search":
        # For web search, pass the whole query
        return {"query": user_query}
    
    elif tool_name == "search_news":
        # For news search, extract the topic
        topic = extract_news_topic(user_query)
        return {"topic": topic}
    
    return {}

def extract_city_from_query(query: str) -> str:
    """Extract city name from query with multiple patterns"""
    query_lower = query.lower()
    
    # Pattern 1: "погода в Москве", "температура в Питере"
    city_match = re.search(r'погода\s+(?:в|во|на|в\s+в)\s*([а-яa-zё\-\s]+)', query_lower)
    if not city_match:
        city_match = re.search(r'температура\s+(?:в|во|на|в\s+в)\s*([а-яa-zё\-\s]+)', query_lower)
    if not city_match:
        city_match = re.search(r'какая\s+погода\s+(?:в|во|на|в\s+в)\s*([а-яa-zё\-\s]+)', query_lower)
    
    if city_match:
        city = city_match.group(1).strip().capitalize()
        # Remove common words that are not part of city name
        city = re.sub(r'\s+город', '', city).strip()
        city = re.sub(r'\s+область', '', city).strip()
        return city
    
    # Pattern 2: "Москва погода", "Питер температура"
    city_match = re.search(r'([а-яa-zё\-\s]+)\s+(?:погода|температура|влажность)', query_lower)
    if city_match:
        city = city_match.group(1).strip().capitalize()
        city = re.sub(r'\s+город', '', city).strip()
        return city
    
    # Pattern 3: Common city abbreviations
    city_mapping = {
        "екб": "Yekaterinburg",
        "мск": "Moscow", 
        "спб": "Saint Petersburg",
        "нск": "Novosibirsk",
        "кжб": "Kazan",
        "рст": "Rostov-on-Don",
        "смр": "Samara",
        "уфа": "Ufa",
        "члб": "Chelyabinsk"
    }
    
    for abbr, full_name in city_mapping.items():
        if abbr in query_lower:
            return full_name
    
    # Default city if no match found
    return "Moscow"

def extract_news_topic(query: str) -> str:
    """Extract news topic from query with multiple fallbacks"""
    query_lower = query.lower()
    
    # Remove news-related words to get the core topic
    news_patterns = [
        r'^новост[аиь]\s+(?:о|про|по)?\s*',
        r'^последн[ие]\s+новост[аиь]\s+(?:о|про|по)?\s*',
        r'^свеж[аие]\s+новост[аиь]\s+(?:о|про|по)?\s*',
        r'^что\s+нового\s+(?:в|о|про)?\s*',
        r'^что\s+случилось\s+(?:в|о|про)?\s*',
        r'новост[аиь]\s+за\s+(?:сегодня|вчера|неделю)\s+(?:о|про|по)?\s*',
        r'news\s+(?:about|on|for)\s+',
        r'latest\s+news\s+(?:about|on|for)\s+',
        r'breaking\s+news\s+(?:about|on|for)\s+',
        r'what\'?s\s+new\s+(?:about|on|for)\s+',
        r'what\s+happened\s+(?:about|on|for)\s+'
    ]
    
    topic = query_lower
    for pattern in news_patterns:
        topic = re.sub(pattern, '', topic)
    
    topic = topic.strip()
    
    # If topic is still too general or empty, use common topics
    if not topic or topic in ["", "в", "о", "про", "на"]:
        # Look for context clues in original query
        if "технологи" in query_lower or "ai" in query_lower or "искусственный интеллект" in query_lower:
            topic = "технологии"
        elif "политик" in query_lower:
            topic = "политика"
        elif "экономик" in query_lower:
            topic = "экономика"
        elif "спорт" in query_lower:
            topic = "спорт"
        else:
            topic = "технологии"  # Default topic
    
    return topic

def format_search_results(results: list, query: str) -> str:
    """
    Format search results in a user-friendly way
    """
    if not results:
        return "❌ Не удалось найти релевантную информацию."
    
    # Get the direct answer if available
    answer = ""
    if isinstance(results, dict) and "answer" in results:
        answer = results["answer"]
    elif isinstance(results, list) and len(results) > 0 and isinstance(results[0], dict) and "answer" in results[0]:
        answer = results[0]["answer"]
    
    # Format individual results
    formatted_results = ["🔍 Результаты поиска:"]
    
    for i, result in enumerate(results[:5], 1):
        title = result.get('title', 'Без названия')
        url = result.get('url', '')
        content = result.get('content', 'Нет описания')
        
        # Clean and truncate content
        content = clean_search_content(content)
        
        formatted_results.append(f"\n{i}. {title}")
        if content:
            formatted_results.append(f"   • {content}")
        if url:
            formatted_results.append(f"   🌐 {url}")
    
    # Combine answer and results
    final_result = ""
    if answer:
        final_result += f"💡 Прямой ответ:\n{answer}\n\n"
    
    final_result += "\n".join(formatted_results)
    final_result += f"\n\n🔎 Запрос: '{query}'"
    final_result += "\n⏱️ Данные актуальны на текущий момент"
    
    return final_result

def format_news_results(results: list, topic: str) -> str:
    """
    Format news results with dates, sources and proper structure
    """
    if not results:
        return "❌ Не удалось найти свежие новости."
    
    formatted_news = [f"📰 Последние новости по теме: {topic}"]
    formatted_news.append(f"⏱️ Актуально на: {datetime.now().strftime('%d.%m.%Y %H:%M')}\n")
    
    for i, result in enumerate(results[:7], 1):
        title = result.get('title', 'Без заголовка')
        url = result.get('url', '')
        content = result.get('content', 'Нет описания')
        
        # Extract date from content or title
        date_str = extract_date_from_content(content)
        
        # Clean and truncate content
        content = clean_news_content(content)
        
        formatted_news.append(f"{i}. {title}")
        if date_str:
            formatted_news.append(f"   📅 {date_str}")
        if content:
            formatted_news.append(f"   • {content}")
        if url:
            formatted_news.append(f"   🔗 {url}")
        formatted_news.append("")  # Empty line between news items
    
    formatted_news.append("ℹ️ Источники: авторитетные новостные порталы и СМИ")
    
    return "\n".join(formatted_news)

def extract_date_from_content(content: str) -> str:
    """Extract date from news content"""
    # Try to find date patterns
    date_patterns = [
        r'\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}',
        r'\d{4}[-/\.]\d{1,2}[-/\.]\d{1,2}',
        r'(?:сегодня|вчера|позавчера)\s+в\s+\d{1,2}:\d{2}',
        r'\b(?:январ[ья]|феврал[ья]|март[а]?|апрел[ья]|мая|июн[ья]|июл[ья]|август[а]?|сентябр[ья]|октябр[ья]|ноябр[ья]|декабр[ья])\s+\d{1,2}(?:,\s*\d{4})?\b'
    ]
    
    for pattern in date_patterns:
        match = re.search(pattern, content, re.IGNORECASE)
        if match:
            return match.group(0)
    
    return ""

def clean_search_content(content: str) -> str:
    """Clean and format search content"""
    # Remove excessive whitespace
    content = re.sub(r'\s+', ' ', content).strip()
    
    # Remove social media links and hashtags
    content = re.sub(r'https?://\S+|www\.\S+', '', content)
    content = re.sub(r'#[\w\d_]+', '', content)
    
    # Remove email addresses
    content = re.sub(r'\S+@\S+', '', content)
    
    # Truncate to reasonable length
    if len(content) > 150:
        content = content[:147] + "..."
    
    return content

def clean_news_content(content: str) -> str:
    """Clean and format news content"""
    # Remove excessive whitespace
    content = re.sub(r'\s+', ' ', content).strip()
    
    # Remove social media links and hashtags
    content = re.sub(r'https?://\S+|www\.\S+', '', content)
    content = re.sub(r'#[\w\d_]+', '', content)
    
    # Remove email addresses
    content = re.sub(r'\S+@\S+', '', content)
    
    # Remove common news site artifacts
    content = re.sub(r'\s*читать\s+далее\s*', '', content, flags=re.IGNORECASE)
    content = re.sub(r'\s*подробнее\s*', '', content, flags=re.IGNORECASE)
    
    # Truncate to reasonable length
    if len(content) > 150:
        content = content[:147] + "..."
    
    return content

# Export all functions
__all__ = [
    'detect_tool',
    'calculate_news_score',
    'calculate_currency_score', 
    'calculate_weather_score',
    'calculate_web_search_score',
    'get_tool_parameters',
    'extract_city_from_query',
    'extract_news_topic',
    'format_search_results',
    'format_news_results',
    'extract_date_from_content',
    'clean_search_content',
    'clean_news_content'
]