# AI Fitness Bot

Personal training plan generator built with Telegram Bot API and Yandex GPT. Creates customized workout programs based on user parameters and preferences.

Built as a demonstration project to explore AI integration in fitness tech and multi-tenant bot architecture.

## Features

**User Flow:**
- Registration with physical parameters (age, weight, height, fitness goal)
- AI-generated workout plans tailored to individual needs
- Multiple training types: cardio, strength, full-body, stretching
- Location-aware exercises (gym, home, outdoor)
- Adjustable duration and intensity

**Multi-tenant Support:**
- Separate clients (fitness clubs, personal trainers)
- Branded experience with custom logos and messages
- Unique referral links and QR codes per client
- Request tracking and usage statistics

**Admin Dashboard:**
- Client management interface
- Token usage monitoring (Yandex GPT API costs)
- Rate limiting configuration
- Request analytics per client

## Stack

- **Framework:** aiogram 3.18 (async Telegram Bot API)
- **Database:** PostgreSQL with asyncpg
- **AI:** Yandex Cloud Foundation Models (GPT)
- **Infrastructure:** Docker Compose
- **Authentication:** JWT for Yandex Cloud API

## Architecture Decisions

**Why PostgreSQL?** Need for relational data (users, clients, usage stats) and ACID compliance for billing-related operations.

**Why asyncpg over SQLAlchemy?** Direct async queries without ORM overhead. For this scale, simplicity and performance matter more than abstraction.

**FSM with MemoryStorage:** Quick prototyping choice. Production would use Redis for persistence across restarts.

**Multi-tenant model:** Single bot instance serves multiple clients through `client_id` foreign key. Each client gets isolated branding and analytics.

## Setup

Requirements:
- Docker & Docker Compose
- Telegram Bot Token ([@BotFather](https://t.me/BotFather))
- Yandex Cloud service account with GPT API access

Create `.env`:

```env
# Telegram
API_TOKEN=your_bot_token

# Yandex Cloud
YANDEX_FOLDER_ID=your_folder_id
SERVICE_ACCOUNT_ID=service_account_id
KEY_ID=key_id
PRIVATE_KEY="-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----"

# PostgreSQL
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=fitness_bot
POSTGRES_USER=fitness_user
POSTGRES_PASSWORD=secure_password

# Admin
ADMIN_PASSWORD=admin_password

# Webhook (optional)
USE_WEBHOOK=False
WEBHOOK_HOST=https://yourdomain.com
WEBHOOK_PATH=/webhook
```

Run:
```bash
docker-compose up -d
```

## Project Structure

```
app/
├── handlers/
│   ├── admin.py        # Admin panel & client management
│   ├── common.py       # /start, /info, /contact commands
│   ├── training.py     # Workout generation flow
│   └── user.py         # User registration FSM
├── services/
│   ├── database.py     # PostgreSQL operations
│   └── yandex_gpt.py   # GPT API integration
└── utils/
    ├── keyboards.py    # Inline keyboard builders
    └── states.py       # FSM state definitions
```

## Database Schema

**users** - User profiles with physical parameters  
**clients** - Fitness clubs/trainers (multi-tenancy)  
**token_usage** - GPT API consumption tracking  
**rate_limits** - Request throttling configuration  
**user_requests** - Daily request counters per user

## Commands

- `/start` - Initialize bot
- `/begin` - Register or update profile
- `/get_training` - Generate workout plan
- `/contact` - Client contact info
- `/info` - View current profile
- `/admin` - Admin panel (password protected)

## Cost Analysis

Yandex GPT pricing (as of implementation):
- `yandexgpt-lite`: ~$0.002 per 1K tokens
- `yandexgpt`: ~$0.007 per 1K tokens

Average workout plan: 400-600 tokens (~$0.003-0.004 per request)

## Known Limitations

This is a portfolio/demonstration project with intentional scope limits:

- MemoryStorage for FSM (not production-ready)
- No payment integration
- Basic error handling for common paths
- Missing workout history tracking
- No notification system
- Limited input validation

## What I'd Build Next

If continuing development:

1. **Redis-backed FSM** - State persistence across restarts
2. **Workout History** - Track user progress over time
3. **Payment Gateway** - Stripe/PayPal for subscription model
4. **Enhanced Analytics** - Client dashboard with charts
5. **Web Admin Panel** - React frontend for client management
6. **Unit Tests** - pytest coverage for handlers and services
7. **CI/CD Pipeline** - GitHub Actions for deployment

## Technical Highlights

- Async/await throughout (aiogram, asyncpg, aiohttp)
- FSM pattern for multi-step user flows
- Callback query handlers with inline keyboards
- JWT authentication for Yandex Cloud API
- Context managers for database connections
- HTML formatting with markdown-safe escaping
- Structured logging for debugging

## Why This Project?

Wanted to explore:
- AI integration in consumer apps
- Multi-tenant SaaS architecture patterns
- Telegram Bot API beyond simple command handlers
- Cost tracking for LLM APIs (important for business viability)
- Async Python in practice

## License

Personal project for portfolio purposes.

---

**Status:** Functional MVP demonstrating core concepts. Not production-hardened.