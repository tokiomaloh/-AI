import sys
import socketio
from aiohttp import web
from openai import AsyncOpenAI 
import aiosqlite

sys.stdout.reconfigure(encoding='utf-8')

sio = socketio.AsyncServer(cors_allowed_origins='*', async_mode='aiohttp')
app = web.Application()
sio.attach(app)

DB_NAME = "chat_history.db"

client = AsyncOpenAI(
    api_key="ваш ключ", 
    base_url="https://api.groq.com/openai/v1"
) 
PREFIXES = ['бот', 'chatgpt', 'ии', 'ai', '/ai', 'groq']
user_contexts = {}

async def index(request):
    return web.FileResponse('socket_chat.html')
app.router.add_get('/', index)

async def init_db(app):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('''CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT, text TEXT, type TEXT)''')
        await db.commit()

async def save_msg(user, text, type):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT INTO messages (user, text, type) VALUES (?, ?, ?)", (user, text, type))
        await db.commit()

@sio.event
async def connect(sid, environ):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM messages ORDER BY id DESC LIMIT 50") as cursor:
            rows = await cursor.fetchall()
    for row in reversed(rows):
        await sio.emit('chat_message', {'text': row['text'], 'user': row['user'], 'type': row['type']}, room=sid)

@sio.event
async def chat_message(sid, data):
    text = data.get('text', '').strip()
    
    if text == '/clear':
        async with aiosqlite.connect(DB_NAME) as db:
            await db.execute("DELETE FROM messages")
            await db.execute("DELETE FROM sqlite_sequence WHERE name='messages'") 
            await db.commit()
        
        await sio.emit('force_clear_screen')
        return 

    user = data.get('user', 'User')
    
    await save_msg(user, text, 'human')
    await sio.emit('chat_message', {'text': text, 'user': user, 'type': 'human'})

    is_bot = any(text.lower().startswith(p) for p in PREFIXES)
    if is_bot:
        messages = [{"role": "system", "content": "Отвечай кратко на русском."}]
        messages.append({"role": "user", "content": text})
        
        try:
            resp = await client.chat.completions.create(model="llama-3.3-70b-versatile", messages=messages)
            ai_text = resp.choices[0].message.content
            
            await save_msg('Llama 3', ai_text, 'ai')
            await sio.emit('chat_message', {'text': ai_text, 'user': 'Llama 3', 'type': 'ai'})
        except:
            pass

app.on_startup.append(init_db)

if __name__ == '__main__':
    web.run_app(app, port=8000)