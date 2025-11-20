# handlers/management.py
import asyncio
from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder

from store import games
from utils.game_logic import start_round
import config
import database  # Не забудьте этот импорт для команды /top

router = Router()
@router.message(Command("help"))
async def cmd_help(message: types.Message):
    help_text = (
        "📚 <b>Правила игры «Слова»</b>\n\n"
        "<b>🚀 Как играть:</b>\n"
        "1. Напишите /startgame для создания комнаты.\n"
        "2. Жмите кнопку <b>«Присоединиться»</b>.\n"
        "3. Бот напишет, чья очередь и на какую букву нужно слово.\n\n"
        "<b>📜 Правила слов:</b>\n"
        "• Только <b>существительные</b> в единственном числе (кто? что?).\n"
        "• Без повторов.\n"
        "• <b>Ь, Ъ, Ы</b> — пропускаем, берем предыдущую букву.\n\n"
        "<b>⚙️ Команды:</b>\n"
        "/surrender — Сдаться (если слов больше нет).\n"
        "/status — Узнать чей ход и очки.\n"
        "/top — Топ лучших игроков сервера.\n"
        "/stopgame — Остановить игру.\n\n"
        "<i>💡 Совет: За слова длиннее 5 букв дают бонусные очки!</i>"
    )
    await message.answer(help_text, parse_mode="HTML")
    
@router.message(Command("startgame"))
async def cmd_startgame(message: types.Message):
    chat_id = message.chat.id
    
    # Проверка на повторный запуск
    if chat_id in games:
        await message.answer("Игра уже запущена или идет набор игроков! Используйте /begin для старта или дождитесь окончания.")
        return

    # Инициализация сессии
    games[chat_id] = {
        "status": "registration",
        "players": [],
        "current_player_index": 0,
        "used_words": set(),
        "last_letter": None,
        "timer_task": None,
        "start_task": None
    }

    # Клавиатура
    builder = InlineKeyboardBuilder()
    builder.button(text="Присоединиться", callback_data="join_game")
    
    await message.answer(
        "📢 <b>Объявлен набор в игру «Слова»!</b>\n\n"
        "Нажмите кнопку ниже, чтобы участвовать.\n"
        "Игра начнется автоматически через 60 сек. после первого входа или по команде /begin.",
        reply_markup=builder.as_markup(),
        parse_mode="HTML"
    )

@router.callback_query(F.data == "join_game")
async def cb_join(callback: types.CallbackQuery, bot):
    chat_id = callback.message.chat.id
    user = callback.from_user
    game = games.get(chat_id)

    if not game or game['status'] != 'registration':
        await callback.answer("Регистрация закрыта или игра не найдена.", show_alert=True)
        return

    # Проверка, есть ли игрок уже в списке
    for p in game['players']:
        if p['id'] == user.id:
            await callback.answer("Вы уже в игре!", show_alert=True)
            return

    # Добавление игрока
    game['players'].append({
        "id": user.id,
        "name": user.full_name,
        "username": user.username or "Anon",
        "alive": True,
        "score": 0 # Инициализация очков
    })
    
    await callback.message.answer(f"✅ {user.full_name} присоединился! (Всего: {len(game['players'])})")
    await callback.answer()

    # Если это первый игрок - запускаем таймер автостарта
    if len(game['players']) == 1:
        game['start_task'] = asyncio.create_task(auto_start_timer(bot, chat_id))

async def auto_start_timer(bot, chat_id):
    """Ждет указанное время и запускает игру."""
    await asyncio.sleep(config.JOIN_TIMEOUT)
    await start_game_logic(bot, chat_id)

@router.message(Command("begin"))
async def cmd_begin(message: types.Message, bot):
    await start_game_logic(bot, message.chat.id)

async def start_game_logic(bot, chat_id):
    """Общая логика перевода игры из регистрации в процесс."""
    game = games.get(chat_id)
    if not game or game['status'] != 'registration':
        return

    # Отменяем таймер автостарта, если он был
    if game['start_task']:
        game['start_task'].cancel()

    if len(game['players']) < 2:
        await bot.send_message(chat_id, "❌ Недостаточно игроков для начала (нужно минимум 2). Игра отменена.")
        if chat_id in games:
            del games[chat_id]
        return

    game['status'] = 'running'
    await bot.send_message(chat_id, "🚀 <b>Игра начинается!</b>\nПорядок определен.", parse_mode="HTML")
    
    # Запуск первого раунда
    await start_round(bot, chat_id)

@router.message(Command("stopgame"))
async def cmd_stopgame(message: types.Message):
    """Принудительная остановка игры."""
    chat_id = message.chat.id
    game = games.get(chat_id)
    
    if not game:
        await message.answer("Нет активной игры.")
        return

    # Останавливаем таймеры
    if game.get('timer_task'): game['timer_task'].cancel()
    if game.get('start_task'): game['start_task'].cancel()
    
    # Формируем финальную статистику перед удалением
    stats_msg = "📊 <b>Результаты (игра прервана):</b>\n"
    sorted_players = sorted(game['players'], key=lambda x: x.get('score', 0), reverse=True)
    for p in sorted_players:
        stats_msg += f"{p['name']}: {p.get('score', 0)} очков\n"

    del games[chat_id]
    await message.answer(f"🛑 Игра принудительно остановлена админом.\n\n{stats_msg}", parse_mode="HTML")

@router.message(Command("status"))
async def cmd_status(message: types.Message):
    """Показывает текущее состояние игры."""
    game = games.get(message.chat.id)
    if not game or game['status'] != 'running':
        await message.answer("Игра сейчас не идет.")
        return

    players_list = ""
    for idx, p in enumerate(game['players']):
        status_icon = "🟢" if p['alive'] else "💀"
        current_marker = " 👈 Ходит сейчас" if idx == game['current_player_index'] else ""
        score = p.get('score', 0)
        players_list += f"{status_icon} {p['name']} ({score}){current_marker}\n"

    last_letter = game['last_letter'].upper() if game['last_letter'] else "Любая"
    
    await message.answer(
        f"📋 <b>Статус игры</b>\n\n"
        f"🔤 Ждем слово на букву: <b>{last_letter}</b>\n"
        f"👥 Игроки:\n{players_list}",
        parse_mode="HTML"
    )

@router.message(Command("surrender"))
async def cmd_surrender(message: types.Message, bot):
    chat_id = message.chat.id
    game = games.get(chat_id)
    
    if not game or game['status'] != 'running':
        return

    # Проверяем, что пишет именно тот, чей сейчас ход
    current_player = game['players'][game['current_player_index']]
    if message.from_user.id != current_player['id']:
        await message.reply("Сейчас не твой ход, ты не можешь сдаться за другого!")
        return

    # Останавливаем таймер
    if game['timer_task']:
        game['timer_task'].cancel()

    await message.answer(f"🏳️ {current_player['name']} сдался и покидает игру.")
    
    # Помечаем как выбывшего
    current_player['alive'] = False
    
    # Передаем ход (индекс сдвигается, логика start_round сама найдет следующего живого)
    game['current_player_index'] = (game['current_player_index'] + 1) % len(game['players'])
    
    await start_round(bot, chat_id)

@router.message(Command("top"))
async def cmd_top(message: types.Message):
    """Показывает глобальный рейтинг игроков."""
    top_list = await database.get_top_players()
    
    if not top_list:
        await message.answer("Топ пока пуст. Сыграйте пару игр!")
        return
        
    text = "🏆 <b>Глобальный рейтинг (Топ-10):</b>\n\n"
    for i, (name, score, wins) in enumerate(top_list, 1):
        text += f"{i}. <b>{name}</b>: {score} очков ({wins} побед)\n"
        
    await message.answer(text, parse_mode="HTML")