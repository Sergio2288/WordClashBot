# utils/game_logic.py
import asyncio
from aiogram import Bot
from store import games
import config
import database

async def start_round(bot: Bot, chat_id: int):
    """Начинает раунд: объявляет чья очередь и запускает таймер."""
    game = games.get(chat_id)
    if not game or game['status'] != 'running':
        return
    # Проверка количества живых игроков
    alive_players = [p for p in game['players'] if p['alive']]
    

    if len(alive_players) < 2:
        # Сбор статистики
        stats = "📊 <b>Финальный счет:</b>\n"
        sorted_players = sorted(game['players'], key=lambda x: x.get('score', 0), reverse=True)
        
        winner_id = alive_players[0]['id'] if len(alive_players) == 1 else None
        
        for p in sorted_players:
            is_winner = (p['id'] == winner_id)
            icon = "🏆" if is_winner else "▪️"
            score = p.get('score', 0)
            stats += f"{icon} {p['name']}: {score}\n"
            
            await database.update_user_stat(p['id'], p['username'], score, is_winner)

        if winner_id:
            winner_name = alive_players[0]['name']
            await bot.send_message(chat_id, f"🎉 <b>ПОБЕДА!</b>\nОстался только {winner_name}!\n\n{stats}", parse_mode="HTML")
        else:
            await bot.send_message(chat_id, f"🏁 Игроков не осталось.\n\n{stats}", parse_mode="HTML")
        
        if chat_id in games:
            del games[chat_id]
        return

    # Определяем текущего игрока
    # Ищем следующего живого игрока, начиная с current_player_index
    original_index = game['current_player_index']
    players = game['players']
    count = len(players)
    
    # Простая защита от зацикливания, хотя alive_players check выше это решает
    current_p = players[original_index % count]
    while not current_p['alive']:
        game['current_player_index'] = (game['current_player_index'] + 1) % count
        current_p = players[game['current_player_index']]

    # Сообщаем о ходе
    last_let_info = f" (Буква: <b>{game['last_letter'].upper()}</b>)" if game['last_letter'] else ""
    await bot.send_message(
        chat_id, 
        f"⏳ @{current_p['username']}, твой ход! У тебя {config.TURN_TIMEOUT} секунд.{last_let_info}",
        parse_mode="HTML"
    )

    # Запускаем таймер на проигрыш
    game['timer_task'] = asyncio.create_task(turn_timer(bot, chat_id, current_p['id']))


async def turn_timer(bot: Bot, chat_id: int, player_id: int):
    """Таймер ожидания хода. Если время вышло — игрок выбывает."""
    try:
        await asyncio.sleep(config.TURN_TIMEOUT)
        
        # Если мы здесь, значит таймер не был отменен -> время вышло
        game = games.get(chat_id)
        if not game: 
            return

        # Помечаем игрока как выбывшего
        for p in game['players']:
            if p['id'] == player_id:
                p['alive'] = False
                await bot.send_message(chat_id, f"💀 Время вышло! {p['name']} выбывает из игры.")
                break
        
        # Переходим к следующему игроку
        game['current_player_index'] = (game['current_player_index'] + 1) % len(game['players'])
        await start_round(bot, chat_id)

    except asyncio.CancelledError:
        # Таймер был отменен, так как игрок сделал ход
        pass

def get_next_letter(word: str) -> str:
    """Определяет последнюю букву слова для следующего хода (учитывая ь, ъ, ы)."""
    forbidden = ['ь', 'ъ', 'ы', 'й'] # Можно настроить строгость, обычно й играется, но ь/ъ нет
    # Упростим: Й играется, Ь/Ъ/Ы - берем предыдущую
    word = word.lower()
    for char in reversed(word):
        if char not in ['ь', 'ъ', 'ы']:
            return char
    return word[-1] # Fallback