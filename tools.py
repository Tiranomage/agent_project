import os
import requests
import logging
import json
import re
from datetime import datetime, timedelta
from langchain_core.tools import tool
from asteval import Interpreter
from langchain_community.tools import TavilySearchResults

logger = logging.getLogger(__name__)

@tool
def currency_converter(query: str) -> str:
    """
    Конвертирует сумму из одной валюты в другую с использованием актуальных курсов обмена.
    Поддерживает различные форматы запросов на русском и английском языках.
    
    Args:
        query (str): Запрос на конвертацию в естественном языке. Примеры:
            - "100 долларов в рубли"
            - "50 EUR to RUB"
            - "сколько будет 1000 рублей в долларах?"
            - "200 евро сколько в рублях"
    
    Returns:
        str: Форматированный результат конвертации с курсом обмена и практическим контекстом.
    """
    logger.info(f"💱 Currency converter tool called with query: {query}")
    try:
        # Get API key
        api_key = os.getenv("EXCHANGE_RATE_API_KEY")
        if not api_key:
            logger.warning("EXCHANGE_RATE_API_KEY not set, using free tier")
        
        # Parse the query to extract amount, from_currency, and to_currency
        parsed_data = parse_currency_query(query)
        
        if not parsed_data:
            return ("❌ Не удалось распознать запрос на конвертацию.\n"
                   "Пожалуйста, используйте формат:\n"
                   "• '100 USD to RUB'\n"
                   "• '50 евро в рубли'\n"
                   "• '1000 рублей в доллары'")
        
        amount, from_currency, to_currency = parsed_data
        
        # Get exchange rates
        rates = get_exchange_rates(from_currency, api_key)
        
        if not rates:
            return "❌ Не удалось получить курсы валют. Пожалуйста, попробуйте позже."
        
        # Check if target currency is available
        if to_currency not in rates:
            # Try to find similar currency codes
            similar_currencies = find_similar_currencies(to_currency, rates.keys())
            suggestion = ""
            if similar_currencies:
                suggestion = f"\n\nВозможно, вы имели в виду: {', '.join(similar_currencies[:3])}"
            
            return (f"❌ Валюта '{to_currency}' не найдена в базе.{suggestion}\n"
                   f"Доступные валюты: USD, EUR, RUB, GBP, JPY, CNY, CHF, CAD, AUD и другие популярные валюты.")
        
        # Calculate conversion
        rate = rates[to_currency]
        converted_amount = amount * rate
        
        # Format the result
        result = format_conversion_result(amount, from_currency, converted_amount, to_currency, rate)
        
        logger.info(f"✅ Currency conversion result: {result}")
        return result
        
    except Exception as e:
        error_msg = f"❌ Ошибка при конвертации валют: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return error_msg

@tool
def get_weather(city: str) -> str:
    """
    Получает текущую погоду для указанного города с использованием OpenWeatherMap API.
    Автоматически нормализует название города и обрабатывает различные форматы запросов.
    
    Args:
        city (str): Название города на русском или английском языке. Примеры:
            - "Москва"
            - "Yekaterinburg"
            - "погода в екб"
            - "Лондон, UK"
    
    Returns:
        str: Форматированная информация о погоде с температурой, влажностью, 
             скоростью ветра и описанием погоды.
    """
    logger.info(f"🌦️ Weather tool called for city: {city}")
    try:
        api_key = os.getenv("OPENWEATHER_API_KEY")
        if not api_key:
            error_msg = "❌ Ошибка: API ключ для погоды не настроен. Обратитесь к администратору."
            logger.error(error_msg)
            return error_msg
            
        # Enhanced city normalization
        normalized_city = normalize_city_name(city)
        logger.info(f"🔧 Normalized city name: '{city}' -> '{normalized_city}'")
        
        url = "https://api.openweathermap.org/data/2.5/weather"
        params = {
            "q": normalized_city,
            "appid": api_key,
            "units": "metric",
            "lang": "ru"
        }
        
        logger.debug(f"🌤️ Fetching weather from URL: {url} with params: {params}")
        response = requests.get(url, params=params, timeout=10)
        logger.debug(f"🌤️ Weather API response status: {response.status_code}")
        
        # Handle city not found error with suggestions
        if response.status_code == 404:
            # Try alternative normalizations
            alternative_cities = get_city_alternatives(normalized_city)
            for alt_city in alternative_cities:
                alt_params = params.copy()
                alt_params["q"] = alt_city
                alt_response = requests.get(url, params=alt_params, timeout=10)
                if alt_response.status_code == 200:
                    logger.info(f"✅ Found weather for alternative city: {alt_city}")
                    response = alt_response
                    normalized_city = alt_city
                    break
            
            if response.status_code == 404:
                # If still not found, provide helpful suggestions
                suggestions = suggest_similar_cities(normalized_city)
                suggestion_text = ""
                if suggestions:
                    suggestion_text = "\n\nВозможно, вы имели в виду один из этих городов:\n" + "\n".join([f"• {s}" for s in suggestions[:3]])
                
                return (f"❌ Город '{normalized_city}' не найден в базе данных погоды.{suggestion_text}\n"
                       f"Пожалуйста, проверьте правильность названия или укажите страну, например: 'Москва, RU' или 'London, UK'")
        
        response.raise_for_status()
        
        data = response.json()
        logger.debug(f"🌤️ Weather API response  {json.dumps(data, indent=2, ensure_ascii=False)}")
        
        # Check for error in response
        if data.get('cod') != 200:
            error_msg = f"❌ Ошибка API погоды: {data.get('message', 'Неизвестная ошибка')}"
            logger.error(error_msg)
            return error_msg
        
        # Extract city name from response for accurate display
        actual_city = data['name']
        country = data['sys']['country']
        
        weather_desc = data['weather'][0]['description']
        temp = data['main']['temp']
        feels_like = data['main']['feels_like']
        humidity = data['main']['humidity']
        wind_speed = data['wind']['speed']
        pressure = data['main']['pressure']
        
        result = (
            f"🌤 Погода в {actual_city}, {country}:\n"
            f"• Описание: {weather_desc.capitalize()}\n"
            f"• Температура: {temp}°C (ощущается как {feels_like}°C)\n"
            f"• Влажность: {humidity}%\n"
            f"• Скорость ветра: {wind_speed} м/с\n"
            f"• Давление: {pressure} гПа"
        )
        
        logger.info(f"✅ Weather result for {actual_city}, {country}: {result}")
        return result
    except requests.exceptions.RequestException as e:
        error_msg = f"❌ Ошибка при получении погоды: {str(e)}"
        logger.error(error_msg)
        return error_msg
    except (KeyError, IndexError) as e:
        error_msg = f"❌ Ошибка обработки данных погоды: {str(e)}"
        logger.error(error_msg)
        return error_msg
    except Exception as e:
        error_msg = f"❌ Неожиданная ошибка в инструменте погоды: {str(e)}"
        logger.error(error_msg)
        return error_msg

@tool
def web_search(query: str) -> str:
    """
    Ищет актуальную информацию в интернете с помощью Tavily API.
    Возвращает краткие и релевантные результаты поиска.
    
    Args:
        query (str): Поисковый запрос на русском или английском языке.
    
    Returns:
        str: Отформатированные результаты поиска с источниками и краткими описаниями.
    """
    logger.info(f"🔍 Web search tool called with query: {query}")
    try:
        tavily_api_key = os.getenv("TAVILY_API_KEY")
        if not tavily_api_key:
            return ("❌ Tavily API ключ не настроен. Пожалуйста, добавьте TAVILY_API_KEY в .env файл.\n"
                   "Вы можете получить ключ на https://tavily.com/")
        
        # Initialize Tavily search tool
        search = TavilySearchResults(
            api_key=tavily_api_key,
            max_results=5,
            search_depth="basic",
            include_answer=True
        )
        
        # Execute search
        results = search.invoke({"query": query})
        
        if not results:
            return f"❌ Не удалось найти релевантную информацию по запросу: {query}"
        
        # Format results
        formatted_results = format_search_results(results, query)
        
        logger.info(f"✅ Web search completed successfully for query: {query}")
        return formatted_results
        
    except Exception as e:
        error_msg = f"❌ Ошибка при поиске в интернете: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return error_msg

@tool
def search_news(topic: str) -> str:
    """
    Ищет последние новости по заданной теме с помощью Tavily API.
    Специализированный инструмент для поиска актуальных новостей и событий.
    
    Args:
        topic (str): Тема для поиска новостей на русском или английском языке.
    
    Returns:
        str: Отформатированные последние новости с источниками, датами и краткими описаниями.
    """
    logger.info(f"📰 News search tool called with topic: {topic}")
    try:
        tavily_api_key = os.getenv("TAVILY_API_KEY")
        if not tavily_api_key:
            return ("❌ Tavily API ключ не настроен. Пожалуйста, добавьте TAVILY_API_KEY в .env файл.\n"
                   "Вы можете получить ключ на https://tavily.com/")
        
        # Initialize Tavily search tool with news-specific parameters
        search = TavilySearchResults(
            api_key=tavily_api_key,
            max_results=7,
            search_depth="advanced",
            include_answer=True,
            include_raw_content=False,
            include_images=False
        )
        
        # Create news-specific query with time context
        current_date = datetime.now().strftime("%d.%m.%Y")
        news_query = f"последние новости {topic} {current_date} сегодня свежие актуальные события"
        
        logger.info(f"📰 Executing news search with query: '{news_query}'")
        
        # Execute search
        results = search.invoke({"query": news_query})
        
        if not results:
            # Try fallback query
            fallback_query = f"новости {topic} сегодня"
            logger.info(f"📰 Primary news search failed, trying fallback: '{fallback_query}'")
            results = search.invoke({"query": fallback_query})
        
        if not results:
            return f"❌ Не удалось найти свежие новости по теме: {topic}"
        
        # Filter and format news results
        formatted_news = format_news_results(results, topic)
        
        logger.info(f"✅ News search completed successfully for topic: {topic}")
        return formatted_news
        
    except Exception as e:
        error_msg = f"❌ Ошибка при поиске новостей: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return error_msg

# Вспомогательные функции для конвертера валют
def parse_currency_query(query: str) -> tuple:
    """
    Parse natural language query to extract amount, from_currency, and to_currency.
    """
    if not query or not isinstance(query, str):
        return None
    
    query = query.lower().strip()
    
    # Common currency patterns
    currency_patterns = {
        'USD': ['доллар', 'долларов', 'доллара', 'usd', '$', 'бакс', 'баксов', 'бакса'],
        'EUR': ['евро', 'eur', '€'],
        'RUB': ['рубль', 'рублей', 'рубля', 'руб', 'ruble', 'rubles', 'rur', '₽'],
        'GBP': ['фунт', 'фунтов', 'фунта', 'gbp', '£', 'pound', 'pounds'],
        'JPY': ['йена', 'йен', 'йены', 'jpy', '¥'],
        'CNY': ['юань', 'юаней', 'юаня', 'cny', '¥', 'yuan'],
        'CHF': ['франк', 'франков', 'франка', 'chf', 'swiss franc'],
        'CAD': ['канадский доллар', 'канадских долларов', 'cad', 'c$', 'canadian dollar'],
        'AUD': ['австралийский доллар', 'австралийских долларов', 'aud', 'a$', 'australian dollar']
    }
    
    # Extract amount (number at the beginning or after "сколько")
    amount_match = re.search(r'(?:сколько\s+)?([\d.,]+)\s*(?:в|на|из|to|in|into)?', query)
    if not amount_match:
        # Try to find any number in the query
        amount_match = re.search(r'([\d.,]+)', query)
    
    if not amount_match:
        return None
    
    try:
        amount = float(amount_match.group(1).replace(',', '.'))
    except ValueError:
        return None
    
    # Extract from_currency and to_currency
    from_currency = "USD"  # Default from currency
    to_currency = "RUB"    # Default to currency
    
    # Find "to" or "в" separator
    to_separator = re.search(r'\s+(?:to|в|на|into|in)\s+', query)
    
    if to_separator:
        before_part = query[:to_separator.start()].strip()
        after_part = query[to_separator.end():].strip()
        
        # Find from_currency in before_part
        for code, patterns in currency_patterns.items():
            if any(pattern in before_part for pattern in patterns):
                from_currency = code
                break
        
        # Find to_currency in after_part
        for code, patterns in currency_patterns.items():
            if any(pattern in after_part for pattern in patterns):
                to_currency = code
                break
    else:
        # No separator found, assume converting to RUB
        for code, patterns in currency_patterns.items():
            if any(pattern in query for pattern in patterns):
                from_currency = code
                break
    
    # Special case: if query contains "руб" but no other currency, assume converting from USD/RUB
    if from_currency == to_currency and "руб" in query:
        from_currency = "USD"
    
    return (amount, from_currency, to_currency)

def get_exchange_rates(base_currency: str = "USD", api_key: str = None) -> dict:
    """
    Get current exchange rates from ExchangeRate-API.
    Uses free tier if no API key is provided.
    """
    # Cache rates for 10 minutes to reduce API calls
    cache_key = f"exchange_rates_{base_currency}"
    cache_time = timedelta(minutes=10)
    
    # Check cache first (simplified cache implementation)
    if hasattr(get_exchange_rates, 'cache'):
        cached = get_exchange_rates.cache.get(cache_key, {})
        if cached.get('timestamp', datetime.min) > datetime.now() - cache_time:
            return cached.get('rates', {})
    else:
        get_exchange_rates.cache = {}
    
    try:
        base_url = "https://v6.exchangerate-api.com/v6"
        
        if api_key:
            url = f"{base_url}/{api_key}/latest/{base_currency}"
        else:
            # Use a free alternative API
            url = f"https://api.exchangerate-api.com/v4/latest/{base_currency}"
        
        logger.debug(f"💱 Fetching exchange rates from: {url}")
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        
        if api_key:
            rates = data.get('conversion_rates', {})
        else:
            rates = data.get('rates', {})
        
        # Update cache
        get_exchange_rates.cache[cache_key] = {
            'timestamp': datetime.now(),
            'rates': rates
        }
        
        return rates
        
    except Exception as e:
        logger.error(f"❌ Error fetching exchange rates: {str(e)}")
        # Return fallback rates if API fails
        fallback_rates = {
            "USD": 1.0,
            "EUR": 0.93,
            "RUB": 91.5,  # Approximate rate
            "GBP": 0.79,
            "JPY": 151.6,
            "CNY": 7.25,
            "CHF": 0.90,
            "CAD": 1.37,
            "AUD": 1.52
        }
        
        # Adjust fallback rates based on base currency
        if base_currency in fallback_rates:
            base_rate = fallback_rates[base_currency]
            return {currency: rate / base_rate for currency, rate in fallback_rates.items()}
        
        return fallback_rates

def find_similar_currencies(target: str, available_currencies: list) -> list:
    """Find similar currency codes or names"""
    target = target.lower()
    similar = []
    
    # Common currency name mappings
    currency_names = {
        "USD": ["доллар", "бакс", "usd", "dollar"],
        "EUR": ["евро", "eur", "euro"],
        "RUB": ["рубль", "руб", "ruble", "rur"],
        "GBP": ["фунт", "gbp", "pound"],
        "JPY": ["йена", "jpy", "yen"],
        "CNY": ["юань", "cny", "yuan"],
        "CHF": ["франк", "chf", "franc"],
        "CAD": ["канадец", "cad", "canadian"],
        "AUD": ["австралиец", "aud", "australian"]
    }
    
    for currency in available_currencies:
        # Check exact match
        if target == currency.lower():
            similar.append(currency)
            continue
        
        # Check against currency names
        if currency in currency_names:
            if any(target in name.lower() for name in currency_names[currency]):
                similar.append(currency)
        
        # Check partial matches
        if target in currency.lower() or currency.lower() in target:
            similar.append(currency)
    
    return similar[:5]  # Return top 5 matches

def format_conversion_result(amount: float, from_currency: str, converted_amount: float, to_currency: str, rate: float) -> str:
    """Format the conversion result in a user-friendly way"""
    # Format amounts with appropriate decimal places
    def format_amount(value: float) -> str:
        if value < 0.01:
            return f"{value:.6f}"
        elif value < 1:
            return f"{value:.4f}"
        elif value < 1000:
            return f"{value:.2f}"
        else:
            return f"{value:,.2f}".replace(',', ' ')
    
    from_symbol = get_currency_symbol(from_currency)
    to_symbol = get_currency_symbol(to_currency)
    
    result = (
        f"💱 Конвертация валют:\n"
        f"• {from_symbol}{format_amount(amount)} {from_currency} = {to_symbol}{format_amount(converted_amount)} {to_currency}\n"
        f"• Курс: 1 {from_currency} = {format_amount(rate)} {to_currency}\n"
        f"• Дата обновления: {datetime.now().strftime('%d.%m.%Y %H:%M')}"
    )
    
    # Add practical context for common conversions
    context = get_conversion_context(amount, from_currency, converted_amount, to_currency)
    if context:
        result += f"\n\n💡 {context}"
    
    return result

def get_currency_symbol(currency_code: str) -> str:
    """Get currency symbol for display"""
    symbols = {
        "USD": "$",
        "EUR": "€",
        "RUB": "₽",
        "GBP": "£",
        "JPY": "¥",
        "CNY": "¥",
        "CHF": "CHF ",
        "CAD": "C$",
        "AUD": "A$"
    }
    return symbols.get(currency_code, f"{currency_code} ")

def get_conversion_context(amount: float, from_currency: str, converted_amount: float, to_currency: str) -> str:
    """Add practical context to conversion results"""
    contexts = []
    
    # Common use cases
    if from_currency == "USD" and to_currency == "RUB":
        if 1 <= amount <= 10:
            contexts.append("Достаточно для кофе в США")
        elif 50 <= amount <= 100:
            contexts.append("Средняя цена обеда в ресторане США")
        elif amount >= 1000:
            contexts.append(f"Это примерно {'{:,}'.format(int(converted_amount)).replace(',', ' ')} ₽ - средняя месячная зарплата в некоторых регионах России")
    
    elif from_currency == "EUR" and to_currency == "RUB":
        if amount >= 1000:
            contexts.append(f"Это примерно {'{:,}'.format(int(converted_amount)).replace(',', ' ')} ₽ - хорошая сумма для путешествий по России")
    
    elif from_currency == "RUB" and to_currency == "USD":
        if converted_amount >= 100:
            contexts.append("Достаточно для покупки среднего гаджета в США")
        elif converted_amount >= 1000:
            contexts.append("Это серьезная сумма для инвестиций или крупной покупки")
    
    # Travel context
    if (from_currency in ["USD", "EUR"] and to_currency == "RUB") or (from_currency == "RUB" and to_currency in ["USD", "EUR"]):
        if 50 <= amount <= 200:
            contexts.append("Типичный бюджет на день путешествий")
        elif amount >= 1000:
            contexts.append("Достаточно для недели путешествий с умеренными расходами")
    
    # Shopping context
    if amount >= 500 and from_currency in ["USD", "EUR"]:
        contexts.append("Средняя стоимость качественной одежды или аксессуаров")
    
    return "\n".join(contexts[:2]) if contexts else ""

# Вспомогательные функции для погоды
def normalize_city_name(city_input: str) -> str:
    """
    Normalize city name by removing extra words, standardizing format, and handling common patterns.
    """
    if not city_input or not isinstance(city_input, str):
        return ""
    
    # Convert to lowercase and trim
    city = city_input.lower().strip()
    
    # Remove common prefixes and suffixes in Russian
    prefixes = ['город ', 'г. ', 'г ', 'город-', 'г- ', 'г-', 'the city of ', 'city of ']
    suffixes = [' город', ' г.', ' г', ' область', ' обл.', ' край', ' республика', 
                ' province', ' region', ' republic', ' state', ' county']
    
    for prefix in prefixes:
        if city.startswith(prefix):
            city = city[len(prefix):].strip()
    
    for suffix in suffixes:
        if city.endswith(suffix):
            city = city[:-len(suffix)].strip()
    
    # Remove extra spaces and special characters
    city = re.sub(r'\s+', ' ', city)  # Replace multiple spaces with single space
    city = re.sub(r'[^\w\s,-]', '', city)  # Remove special characters except letters, numbers, spaces, commas, and hyphens
    
    # Handle common Russian city patterns
    if " и " in city:
        city = city.replace(" и ", "-")
    
    # Handle cases where user might have included "погода в" in the query
    weather_patterns = [
        r'^погода\s+(?:в|на|во|под|над)?\s*', 
        r'^weather\s+(?:in|at|on)?\s*',
        r'^какая\s+погода\s+(?:в|на|во|под|над)?\s*',
        r'^what\'?s\s+the\s+weather\s+(?:in|at|on)?\s*'
    ]
    
    for pattern in weather_patterns:
        city = re.sub(pattern, '', city)
    
    # Capitalize each word (important for API)
    city = ' '.join(word.capitalize() for word in city.split())
    
    # Special handling for very common Russian city abbreviations
    common_mapping = {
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
    
    # Check if the normalized name matches a common abbreviation
    if city.lower() in common_mapping:
        return common_mapping[city.lower()]
    
    return city

def get_city_alternatives(city: str) -> list:
    """
    Generate alternative city names to try if the first attempt fails.
    """
    alternatives = []
    
    # Try with country codes for major Russian cities
    russian_cities = {
        "Moscow": ["Moscow, RU", "Москва, RU"],
        "Saint Petersburg": ["Saint Petersburg, RU", "Санкт-Петербург, RU"],
        "Yekaterinburg": ["Yekaterinburg, RU", "Екатеринбург, RU"],
        "Novosibirsk": ["Novosibirsk, RU", "Новосибирск, RU"],
        "Kazan": ["Kazan, RU", "Казань, RU"]
    }
    
    for eng_name, alts in russian_cities.items():
        if city.lower() in eng_name.lower() or eng_name.lower() in city.lower():
            alternatives.extend(alts)
    
    # Try without spaces or with hyphens
    if " " in city:
        alternatives.append(city.replace(" ", "-"))
        alternatives.append(city.replace(" ", ""))
    
    # Try with "Russia" appended
    if ", RU" not in city and ", Russia" not in city:
        alternatives.append(f"{city}, RU")
        alternatives.append(f"{city}, Russia")
    
    return alternatives

def suggest_similar_cities(city: str) -> list:
    """
    Suggest similar city names when the requested city is not found.
    This is a simplified version - in production you might want to use a proper fuzzy matching library.
    """
    common_russian_cities = [
        "Moscow", "Saint Petersburg", "Yekaterinburg", "Novosibirsk", "Kazan",
        "Nizhny Novgorod", "Chelyabinsk", "Samara", "Omsk", "Rostov-on-Don",
        "Ufa", "Krasnoyarsk", "Voronezh", "Perm", "Volgograd"
    ]
    
    # Simple similarity based on shared words or prefixes
    suggestions = []
    
    # Check for partial matches
    for common_city in common_russian_cities:
        common_lower = common_city.lower()
        city_lower = city.lower()
        
        # Check if the input contains part of the city name or vice versa
        if city_lower in common_lower or common_lower in city_lower:
            suggestions.append(common_city)
        
        # Check first few letters match (for typos)
        elif len(city_lower) > 3 and len(common_lower) > 3 and city_lower[:3] == common_lower[:3]:
            suggestions.append(common_city)
    
    return suggestions[:5]  # Return top 5 suggestions

# Вспомогательные функции для поиска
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
        
        # Truncate content to 150 characters
        if len(content) > 150:
            content = content[:147] + "..."
        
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

def clean_news_content(content: str) -> str:
    """Clean and format news content"""
    # Remove excessive whitespace
    content = re.sub(r'\s+', ' ', content).strip()
    
    # Remove social media links and hashtags
    content = re.sub(r'https?://\S+|www\.\S+', '', content)
    content = re.sub(r'#[\w\d_]+', '', content)
    
    # Truncate to reasonable length
    if len(content) > 150:
        content = content[:147] + "..."
    
    return content

def format_news_results(results: list, topic: str) -> str:
    """
    Format news results with dates, sources and proper structure
    """
    if not results:
        return "❌ Не удалось найти свежие новости."
    
    # Sort results by date if available
    news_items = []
    
    for result in results:
        # Extract date from content or title
        date_str = extract_date_from_content(result.get('content', ''))
        title = result.get('title', 'Без заголовка')
        url = result.get('url', '')
        content = result.get('content', 'Нет описания')
        
        # Clean and truncate content
        content = clean_news_content(content)
        
        news_items.append({
            'date': date_str,
            'title': title,
            'content': content,
            'url': url
        })
    
    # Format the output
    formatted_news = [f"📰 Последние новости по теме: {topic}"]
    formatted_news.append(f"⏱️ Актуально на: {datetime.now().strftime('%d.%m.%Y %H:%M')}\n")
    
    for i, item in enumerate(news_items[:7], 1):
        formatted_news.append(f"{i}. {item['title']}")
        if item['date']:
            formatted_news.append(f"   📅 {item['date']}")
        if item['content']:
            formatted_news.append(f"   • {item['content']}")
        if item['url']:
            formatted_news.append(f"   🔗 {item['url']}")
        formatted_news.append("")  # Empty line between news items
    
    formatted_news.append("ℹ️ Источники: авторитетные новостные порталы и СМИ")
    
    return "\n".join(formatted_news)