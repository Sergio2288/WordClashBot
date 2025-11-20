# utils/dictionary.py
import inspect
import pymorphy2

# ==========================================
# ФИКС ДЛЯ PYTHON 3.11+ (РАСШИРЕННЫЙ)
# Библиотека pymorphy2 не обновлялась и использует удаленную функцию inspect.getargspec.
# Мы создаем её эмуляцию, которая возвращает ровно 4 значения, как того ждет библиотека.
# ==========================================

if not hasattr(inspect, 'getargspec'):
    def _getargspec(func):
        spec = inspect.getfullargspec(func)
        # getargspec возвращал: (args, varargs, keywords, defaults)
        # getfullargspec возвращает 7 параметров. Мы берем только нужные и мапим varkw -> keywords.
        return spec.args, spec.varargs, spec.varkw, spec.defaults
    
    inspect.getargspec = _getargspec

# Инициализация анализатора
morph = pymorphy2.MorphAnalyzer()

def is_valid_word(word: str) -> bool:
    """
    Проверяет:
    1. Есть ли слово в словаре.
    2. Существительное ли это (NOUN).
    3. В именительном ли падеже (nomn).
    """
    parsed = morph.parse(word)
    
    for p in parsed:
        # is_known - проверка, знает ли словарь это слово
        # 'NOUN' - существительное
        # 'nomn' - именительный падеж (кто? что?)
        if p.is_known and 'NOUN' in p.tag and 'nomn' in p.tag:
            return True
    return False